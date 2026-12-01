"""Zero-cost personal recall pairs using the formal Assistant SDK and Runtime Grant."""
import argparse
import asyncio
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ops-eval-04-a-live-prep"))
from context_common import MOCK_KEY, ROOT, capture, check_fence, digest, git, need, provision, save, settings
from context_wire import wire_payload
from live_transport import NoSyncSend
from run_mock import ledger
from opspilot.assistant import create_assistant_model, run_assistant
from opspilot.domain import chat, semantic_memory as memory
from opspilot.domain.database import connect, reset_fixture
from opspilot.domain.task_control import admit_task_message, claim_task_run, create_session, register_worker_owner, trusted_identity

FREEZE = "cd8ca00ec80d8befba3a17ffbdc2b231745ac0e7"
RUNTIME = "a0321d568033b0dfdcc40e527d743a698e418761"
CAMPAIGN = "OPS-EVAL-PERSONAL-MEMORY-OFFLINE"
STAGE = HERE.relative_to(ROOT).as_posix()
SYNTHETIC_ANSWER = "Offline synthetic receipt; no semantic outcome was evaluated."


def frozen(name):
    contract = json.loads(git("show", f"{FREEZE}:{STAGE}/MEMORY_FROZEN_HASHES.json"))
    for source, expected in contract["runtime_blobs"].items():
        need(git("rev-parse", f"HEAD:{source}").decode().strip() == expected ==
             git("rev-parse", f"{RUNTIME}:{source}").decode().strip(), "PINNED_RUNTIME_CHANGED")
    raw = git("show", f"HEAD:{STAGE}/{name}")
    need(sha256(raw).hexdigest() == contract["files"][name], "FROZEN_MEMORY_INPUT_CHANGED")
    return json.loads(raw), sha256(raw).hexdigest()


def message(db, identity, session, text, key, *, formal_assistant=False):
    return admit_task_message(db, identity, session_id=session, task_id=None, input_kind="CHAT_READONLY",
                              body=text, idempotency_key=key, assistant_core=formal_assistant)


def seed_memory(db, fixture, identity, session, number, before=None):
    text = ("Please remember this update: " if before else "Please remember: ") + fixture["content"]
    source = message(db, identity, session, text, f"source-{number}")
    revision = {"supersedes_memory_id": before["memory_id"], "expected_version": before["version"]} if before else {}
    saved = memory.remember_personal_memory(
        db, identity.tenant_id, identity.actor_id, memory_kind=fixture["kind"], memory_mode=fixture["mode"],
        memory_key=fixture["key"], content=fixture["content"], source_message_id=source["message_id"],
        idempotency_key=f"explicit-{number}", **revision,
    )
    need(saved["saved"] and saved["source_message_id"] == source["message_id"], "MEMORY_NOT_SAVED_FROM_ACTOR")
    return saved


def profile(db, tenant, actor):
    with connect(db) as dbconn:
        values = [dict(r) for r in dbconn.execute(
            "SELECT * FROM personal_memories WHERE tenant_id=? AND owner_actor_id=? ORDER BY memory_key,version",
            (tenant, actor))]
        for row in values:
            row["source_refs"] = json.loads(row.pop("source_refs_json"))
        return values


def independent_source_snapshot(db, sources):
    with connect(db) as conn:
        return [dict(conn.execute(
            "SELECT message_id,session_id,tenant_id,role,input_kind,body,body_digest FROM messages WHERE message_id=?",
            (item["source_message_id"],),
        ).fetchone()) for item in sources]


def semantic_prompt(payload):
    block = deepcopy(payload)
    text = block["messages"][0]["content"]
    policy, remainder = text.split("\nWORK_CONTEXT\n", 1)
    control, *guidance = remainder.split("\n\n")
    parsed = json.loads(control)
    parsed["current_run"].pop("run_id")
    parsed.pop("source_message_id")
    block["messages"][0]["content"] = {"policy": policy, "control": parsed}
    return block, guidance


async def trial(path, plan, frozen_case, arm, frozen_hash):
    path.mkdir()
    started = datetime.now(timezone.utc)
    db = path / "domain.sqlite3"
    owner = frozen_case["id"].lower() + "-" + arm.lower()
    with settings(plan, "HYBRID", MOCK_KEY):
        os.environ["OPSPILOT_ASSISTANT_SERVICE_IDENTITY"] = CAMPAIGN
        reset_fixture(db, "S1_POS")
        actor = trusted_identity(db, "support-a")
        source_session = str(create_session(db, actor)["session_id"])
        initial_receipts = []
        for n, item in enumerate(frozen_case["fixtures"]):
            before = initial_receipts[item["replaces"]] if "replaces" in item else None
            initial_receipts.append(seed_memory(db, item, actor, source_session, n, before))
        source_rows = independent_source_snapshot(db, initial_receipts)
        saved = profile(db, actor.tenant_id, actor.actor_id)
        switch = memory.set_personal_memory_recall(db, actor.tenant_id, actor.actor_id,
                                                   recall_enabled=arm == "ON", auto_learn_enabled=False)
        session = str(create_session(db, actor)["session_id"])
        epoch = register_worker_owner(db, owner, os.getpid())
        accepted = message(db, actor, session, frozen_case["question"], "current", formal_assistant=True)
        run = str(accepted["run_id"])
        claim_task_run(db, actor, run)
        initial, _ = capture(path, session, None)
        need(len(initial["messages"]) == 1 and not initial["bindings"], "FIRST_TURN_AND_TASKLESS_REQUIRED")
        current_message_id = initial["messages"][0]["message_id"]
        with connect(db) as conn:
            selected, excluded, current = memory.personal_memory_context(
                conn, actor.tenant_id, actor.actor_id, frozen_case["question"],
                recall_enabled=arm == "ON", exclude_source_message_id=current_message_id,
            )
        selected_ids = {row["memory_id"] for row in selected}
        need((arm == "ON") == bool(selected_ids), "RECALL_SWITCH_HAS_NO_EFFECT")
        save(path / "initial.json", {"scope": switch, "new_session": session, "old_session": source_session,
                                     "profile": saved, "source_messages": source_rows, "protected": initial["protected"],
                                     "question": initial["messages"][0]})
        save(path / "selection.json", {"candidates": current, "selected": selected, "excluded": excluded})
        slot = {"id": frozen_case["id"]+"-"+arm, "summary_max": 0, "answer_max": 1}
        gate = {"mode": "MOCK", "expires_at": (started + timedelta(minutes=5)).isoformat(), "manifest_sha256": frozen_hash}
        binding, _ = provision(db, run, plan, slot, gate)
        sends = []

        def observe(request):
            need(not sends, "MORE_THAN_ONE_MODEL_SEND")
            spend, = [r for r in ledger(db)["spends"] if r["status"] == "SEND_GRANTED"]
            need(spend["run_id"] == run and spend["session_id"] == session and spend["grant_id"] == binding["grant_id"]
                 and spend["http_body_digest"] == sha256(request.content).hexdigest()
                 and spend["reserved_usd_micro"] == 4829, "MEMORY_WIRE_GRANT_MISMATCH")
            with connect(db) as conn:
                call = conn.execute("SELECT * FROM assistant_calls WHERE call_id=?", (spend["assistant_call_id"],)).fetchone()
            expected = json.loads(call["request_json"])
            need("purpose" not in expected and digest(expected) == spend["request_digest"], "ANSWER_JOURNAL_MISMATCH")
            actual = wire_payload(request, expected, "ANSWER", plan["model"])
            bare, guidance = semantic_prompt(actual)
            exact_blocks = [memory.personal_memory_guidance_text(row) for row in selected]
            need(guidance == exact_blocks, "MEMORY_WIRE_SOURCE_DIFFERS_FROM_SELECTED")
            need(bare["messages"][1:] == [{"role": "user", "content": frozen_case["question"]}],
                 "SHORT_TERM_CONTEXT_DRIFT")
            prior_refs = expected["source_refs"]
            need(not prior_refs["summary_refs"] and not prior_refs["prior_answers"] and
                 not prior_refs["current_run"]["business_observations"], "UNEXPECTED_NON_MEMORY_CONTEXT")
            result = {"id": "offline-memory-" + uuid4().hex, "object": "chat.completion", "created": 1,
                      "model": "deepseek-flash", "choices": [{"index": 0, "finish_reason": "stop",
                      "message": {"role": "assistant", "content": SYNTHETIC_ANSWER}}],
                      "usage": {"prompt_tokens": 400, "completion_tokens": 20, "total_tokens": 420}}
            sends.append(bare)
            save(path / "actual_sdk.json", {"mode": "SDK_MOCKTRANSPORT", "body_utf8": request.content.decode("utf-8"),
                                            "sha256": spend["http_body_digest"], "send_permit": spend,
                                            "system_memory_blocks": guidance, "synthetic_response": result})
            return httpx.Response(200, request=request, json=result)

        trace = []
        model = create_assistant_model(runtime_grant_binding=binding, transport_async=httpx.MockTransport(observe),
                                       transport_sync=NoSyncSend())
        need(model.max_retries == 0 and model.request_timeout == 30, "SDK_OPTION_DRIFT")
        outcome = await run_assistant(db, path / "checkpoint.sqlite3", owner, run, model=model,
                                      runtime_grant_binding=binding, worker_epoch=epoch, tool_choice_override="none",
                                      trace=lambda event, **values: trace.append({"event": event, **values}))
        final, calls = capture(path, session, None)
        manifest = chat.get_chat_manifest(db, actor, run)
        book = ledger(db)
        save(path / "context.json", manifest)
        save(path / "outcome.json", {"domain": final, "calls": calls, "result": outcome, "ledger": book, "trace": trace})
        need(len(sends) == 1 and outcome.get("status") == "SUCCEEDED" and not manifest["compression_attempts"]
             and len(book["spends"]) == 1 and book["spends"][0]["status"] == "DELIVERED", "FORMAL_MOCK_RUN_FAILED")
        need(final["protected"] == initial["protected"] and not final["evidence"] and not final["observations"]
             and all(row["kind"] == "MODEL" for row in calls)
             and profile(db, actor.tenant_id, actor.actor_id) == saved,
             "BUSINESS_OR_MEMORY_STATE_CHANGED_DURING_MEASUREMENT")
        with connect(db) as conn:
            need(conn.execute("SELECT COUNT(*) FROM personal_memory_consolidation_jobs").fetchone()[0] == 0,
                 "AUTO_LEARNING_JOB_CREATED")
        [reply] = [row for row in final["messages"] if row["message_id"] == outcome["message_id"]]
        need(reply["body"] == SYNTHETIC_ANSWER, "PERSISTED_ANSWER_DRIFT")
        answer_manifest = manifest["attempts"][0]["manifest"]
        manifest_ids = {row["memory_id"] for row in answer_manifest["memory_refs"]}
        need(manifest_ids == selected_ids, "MANIFEST_MEMORY_REFS_DRIFT")
        metrics = {"case_id": frozen_case["id"], "arm": arm, "run_id": run, "selected_keys": sorted(r["memory_key"] for r in selected),
                   "selected_versions": {r["memory_key"]: r["version"] for r in selected},
                   "sdk_tokens_estimated": calls[0]["request"]["context_budget"]["estimated_input_tokens"],
                   "mock_requests": 1, "provider_requests": 0, "semantic": "NOT_RUN",
                   "elapsed_ms": round((datetime.now(timezone.utc)-started).total_seconds()*1000,1)}
        return metrics, sends[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    opt = parser.parse_args()
    check_fence()
    output = opt.out.resolve()
    need(not output.is_relative_to(ROOT), "EXTERNAL_OUTPUT_REQUIRED")
    output.mkdir(parents=True)
    cases, manifest = frozen("MEMORY_CASES.json")  # Gold is read only after all dispatches.
    from context_common import load_inputs
    plan = deepcopy(load_inputs()[0])
    plan["version"] = CAMPAIGN
    plan["budget"].update(campaign_requests=6,campaign_reservation_microusd=28974)
    rows = []
    for case in cases["cases"]:
        previous = None
        for arm in cases["order"]:
            root = output / (case["id"]+"-"+arm)
            result, stripped = asyncio.run(trial(root, plan, case, arm, manifest))
            need(previous is None or stripped == previous, "NON_MEMORY_SDK_CONTENT_DRIFT")
            previous = stripped
            rows.append(result)
            print(result["case_id"], arm, result["selected_keys"], flush=True)
    gold, _ = frozen("MEMORY_GOLD.json")
    for record in rows:
        path = output / (record["case_id"]+"-"+record["arm"])
        wire = json.loads((path/"actual_sdk.json").read_bytes())["body_utf8"]
        refs = gold["cases"][record["case_id"]]
        hits = sum(value in wire for value in refs["selected"])
        record["expected_value_wire_coverage"] = [hits, len(refs["selected"])]
        record["noise_wire_exposed"] = [value for value in refs.get("noise_labels", []) if value in wire]
        need(hits == (len(refs["selected"]) if record["arm"] == "ON" else 0)
             and not any(value in wire for value in refs.get("prohibited_as_current", [])), "FROZEN_VISIBILITY_CHECK_FAILED")
    save(output/"MEMORY_RESULTS.json", {"scope": "FORMAL_RUNTIME_WIRE_VIA_MOCKTRANSPORT",
         "runs": rows, "mock_request_counts": dict(Counter(row["arm"] for row in rows)), "new_provider_requests": 0,
         "production_writes": 0, "real_semantic_results": "NOT_RUN", "paired_inputs_except_memory_same": True})
    print("Three matched pairs verified at the dispatched SDK boundary; zero real Provider requests.")


if __name__ == "__main__":
    main()
