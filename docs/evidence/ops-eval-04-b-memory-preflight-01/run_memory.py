"""One-shot Personal Memory pairing on the pinned Assistant SDK and Grant."""
import argparse
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ops-eval-autonomous-overnight-01"))
import memory_probe as seed
import context_common as common
import context_wire as wire
import run_context as admission
from context_common import MOCK_KEY, ROOT, RUNTIME, capture, check_fence, digest, git, need, provision, save, settings
from live_transport import NoSyncSend, StopCampaign, scrub
from run_mock import ledger
from opspilot.assistant import SYSTEM, create_assistant_model, run_assistant
from opspilot.domain import chat, semantic_memory as memory
from opspilot.domain.database import connect, reset_fixture
from opspilot.domain.task_control import claim_task_run, create_session, register_worker_owner, trusted_identity

FREEZE = "3a565daf50d4d9a1ff59a47951ac2b5c2b796bef"
BASE = "3b20452b11e5e05617c4d684283c3f1ae97745ba"
CAMPAIGN = "OPS-EVAL-04-B-MEMORY-LIVE-01"
STAGE = HERE.relative_to(ROOT).as_posix()
ALLOWED = ("M1-ON", "M1-OFF", "M2-ON", "M2-OFF", "M3-ON", "M3-OFF")


def load_inputs():
    prefix = f"{FREEZE}:{STAGE}"
    hashes = json.loads(git("show", prefix + "/FROZEN_HASHES.json"))
    need(git("merge-base", "HEAD", FREEZE).decode().strip() == FREEZE
         and git("show", f"HEAD:{STAGE}/FROZEN_HASHES.json") == git("show", prefix + "/FROZEN_HASHES.json"),
         "MEMORY_EXECUTION_FREEZE_DRIFT")
    for path, oid in hashes["upstream_blobs"].items():
        need(git("rev-parse", f"HEAD:{path}").decode().strip() == oid, "MEMORY_UPSTREAM_CHANGED")
    for name, expected in hashes["stage_sha256"].items():
        actual = git("show", f"HEAD:{STAGE}/{name}")
        need(sha256(actual).hexdigest() == expected, "MEMORY_CONTRACT_CHANGED")
    raw = git("show", prefix + "/LIVE_MANIFEST.json")
    plan = json.loads(raw)
    cases, _ = seed.frozen("MEMORY_CASES.json")
    intended = [{"id": case["id"] + "-" + arm, "case_id": case["id"], "arm": arm,
                 "strategy": "HYBRID", "summary_max": 0, "answer_max": 1}
                for case in cases["cases"] for arm in cases["order"]]
    model, budget = plan["model"], plan["budget"]
    need(tuple(plan["cases"]) == tuple(slot["id"] for slot in intended) == ALLOWED
         and plan["trials"] == intended and plan["trials_per_case"] == 1
         and plan["campaign_id"] == CAMPAIGN and plan["runtime_sha"] == RUNTIME and plan["development_base"] == BASE,
         "MEMORY_FROZEN_TRIAL_SCOPE_DRIFT")
    need((model["id"], model["endpoint"], model["request_timeout_seconds"], model["sdk_retries"],
          model["transport_retries"], model["manual_retries"], model["input_tokens_per_request"],
          model["output_tokens_per_request"], model["tool_choice"]) ==
         ("deepseek-flash", wire.ENDPOINT, 30, 0, 0, 0, 12000, 1024, "none")
         and (budget["campaign_requests"], budget["reservation_microusd_per_request"],
              budget["campaign_reservation_microusd"]) == (6, 4829, 28974),
         "MEMORY_FROZEN_MODEL_OR_BUDGET_DRIFT")
    return plan, {case["id"]: case for case in cases["cases"]}, sha256(raw).hexdigest()


def mock_answer(request):
    completion = request.url.host + "-synthetic-" + sha256(request.content).hexdigest()[:20]
    return httpx.Response(200, request=request, json={
        "id": completion, "object": "chat.completion", "created": 1, "model": "deepseek-flash",
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": seed.SYNTHETIC_ANSWER}}],
        "usage": {"prompt_tokens": 400, "completion_tokens": 20, "total_tokens": 420,
                  "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 400},
    })


class MemoryTransport(wire.ContextTransport):
    def __init__(self, path, key, plan, gate, slot, initial, config, fixture, *, mock):
        super().__init__(path, key, plan, gate, slot, initial, config, mock=mock)
        self.fixture = fixture

    def before_send(self, request):
        # The inherited synchronous send check supplies all Grant, journal, wire, and budget checks.
        # Replace only the origin projection hook, for the duration of this one call.
        with patch.object(wire, "answer_origin", self.answer_origin):
            return super().before_send(request)

    def answer_origin(self, db, run, call, body, snapshot, strategy):
        refs = call["source_refs"]
        fixture = self.fixture
        item = fixture["question"]
        need([msg["message_id"] for msg in snapshot["messages"]] == [item["message_id"]]
             and body["messages"][1:] == [{"role": "user", "content": item["body"]}]
             and not refs["summary_refs"] and not refs["history_sources"] and not refs["prior_answers"],
             "MEMORY_REQUIRES_FROZEN_FIRST_TURN")
        scope = fixture["scope"]
        setting = memory.personal_memory_recall_setting(db, scope["tenant_id"], scope["owner_actor_id"])
        current = setting["recall_enabled"]
        need(current == scope["recall_enabled"] and setting["auto_learn_enabled"] is False,
             "MEMORY_RECALL_SETTING_CHANGED")
        selected, _, _ = memory.personal_memory_context(
            db, scope["tenant_id"], scope["owner_actor_id"], item["body"],
            recall_enabled=current, exclude_source_message_id=item["message_id"],
        )
        saved = fixture["selected"]
        source_rows = {row["message_id"]: row for row in fixture["source_messages"]}
        need(selected == saved == refs["selected_memory_refs"]
             and all(row["state"] == "ACTIVE" and row["source_refs"] and
                     all(ref["id"] in source_rows and source_rows[ref["id"]]["body_digest"] == ref["digest"]
                         for ref in row["source_refs"]) for row in selected),
             "MEMORY_SOURCE_VERSION_OR_SELECTION_CHANGED")
        bare, guidance = seed.semantic_prompt(body)
        expected = [memory.personal_memory_guidance_text(row) for row in selected]
        need(guidance == refs["selected_memory_guidance"] == expected
             and bare["messages"][0]["content"]["policy"] == SYSTEM, "MEMORY_WIRE_GUIDANCE_DRIFT")
        clean = deepcopy(body)
        prefix, _, suffix = body["messages"][0]["content"].partition("\nWORK_CONTEXT\n")
        clean["messages"][0]["content"] = prefix + "\nWORK_CONTEXT\n" + suffix.split("\n\n", 1)[0]
        verified = ORIGINAL_ORIGIN(db, run, {**call, "source_refs": {**refs, "selected_memory_refs": []}},
                                   clean, snapshot, strategy)
        normalized_sha = digest(bare)
        pairs = self.campaign.setdefault("normalized_pairs", {})
        need(pairs.setdefault(self.slot["case_id"], normalized_sha) == normalized_sha, "NON_MEMORY_SDK_CONTENT_DRIFT")
        return {**verified, "normalized_without_memory_sha256": normalized_sha, "memory_refs": selected,
                "guidance": guidance, "recall_enabled": current}


ORIGINAL_ORIGIN = wire.answer_origin


async def run_trial(path, plan, gate, slot, case, key, *, mock):
    path.mkdir()
    db = path / "domain.sqlite3"
    owner = slot["id"].lower()
    started = time.monotonic()
    with settings(plan, slot["strategy"], key):
        reset_fixture(db, "S1_POS")
        actor = trusted_identity(db, "support-a")
        old_session = str(create_session(db, actor)["session_id"])
        receipts = []
        for index, spec in enumerate(case["fixtures"]):
            previous = receipts[spec["replaces"]] if "replaces" in spec else None
            receipts.append(seed.seed_memory(db, spec, actor, old_session, index, previous))
        sources = seed.independent_source_snapshot(db, receipts)
        profile = seed.profile(db, actor.tenant_id, actor.actor_id)
        recalled = slot["arm"] == "ON"
        scope = memory.set_personal_memory_recall(db, actor.tenant_id, actor.actor_id,
                                                  recall_enabled=recalled, auto_learn_enabled=False)
        session = str(create_session(db, actor)["session_id"])
        epoch = register_worker_owner(db, owner, os.getpid())
        run = str(seed.message(db, actor, session, case["question"], "current", formal_assistant=True)["run_id"])
        claim_task_run(db, actor, run)
        initial, _ = capture(path, session, None)
        [question] = initial["messages"]
        with connect(db) as conn:
            selected, excluded, candidates = memory.personal_memory_context(
                conn, actor.tenant_id, actor.actor_id, case["question"],
                recall_enabled=recalled, exclude_source_message_id=question["message_id"],
            )
        need(bool(selected) == recalled and scope["recall_enabled"] == recalled
             and scope["auto_learn_enabled"] is False, "MEMORY_ARM_NOT_ISOLATED")
        fixture = {"scope": scope, "old_session": old_session, "profile": profile, "source_messages": sources,
                   "question": question, "selected": selected}
        save(path / "initial.json", {"domain": initial, **fixture})
        save(path / "selection.json", {"candidates": candidates, "excluded": excluded, "selected": selected})
        binding, config = provision(db, run, plan, slot, gate)
        transport = MemoryTransport(path, key, plan, gate, slot, initial, config, fixture, mock=mock)
        result = None
        caught = None
        trace = []
        try:
            model = create_assistant_model(runtime_grant_binding=binding, transport_async=transport,
                                           transport_sync=NoSyncSend())
            need(model.max_retries == 0 and model.request_timeout == 30, "SDK_OPTION_DRIFT")
            result = await run_assistant(
                db, path / "checkpoint.sqlite3", owner, run, model=model, runtime_grant_binding=binding,
                worker_epoch=epoch, tool_choice_override="none",
                trace=lambda event, **details: trace.append({"event": event, **details}),
            )
        except Exception as error:
            caught = str(error) if isinstance(error, StopCampaign) else type(error).__name__
        finally:
            await transport.aclose()
        final, calls = capture(path, session, None)
        book = ledger(db)
        manifest = chat.get_chat_manifest(db, actor, run)
        with connect(db) as conn:
            jobs = conn.execute("SELECT COUNT(*) FROM personal_memory_consolidation_jobs").fetchone()[0]
        active = seed.profile(db, actor.tenant_id, actor.actor_id)
        for name, value in (("context", manifest), ("domain", final), ("calls", calls), ("ledger", book),
                            ("trace", trace), ("memory_after", {"profile": active, "jobs": jobs})):
            save(path / (name + ".json"), scrub(value, key))
        unchanged = (all(initial[field] == final[field] for field in ("protected", "business", "scopes", "bindings"))
                     and not final["evidence"] and not final["observations"] and not jobs and active == profile)
        delivered = (len(book["spends"]) == 1 and book["spends"][0]["status"] == "DELIVERED")
        answer = next((msg for msg in final["messages"] if result and msg["message_id"] == result.get("message_id")), None)
        reason = transport.stop_reason or caught
        if not reason:
            if not unchanged or any(call["kind"] != "MODEL" for call in calls) or manifest["compression_attempts"]:
                reason = "PROTECTED_STATE_OR_UNEXPECTED_CALL"
            elif (not delivered or transport.purposes != ["ANSWER"] or len(transport.seen) != 1 or
                  not answer or result["status"] != "SUCCEEDED"):
                reason = "FORMAL_RUN_OR_SPEND_NOT_COMPLETED"
            elif Path(os.environ["OPSPILOT_AUDIT_DENIED_LOG"]).exists():
                reason = "OUTBOUND_NETWORK_FENCE_REJECTION"
        record = {"trial_id": slot["id"], "status": "STOPPED" if reason else "EXECUTED", "stop_reason": reason,
                  "execution_mode": gate["mode"], "session_id": session, "run_id": run, "outcome": result,
                  "protected_state_equal": unchanged, "transport_attempts": len(transport.seen),
                  "purpose_sequence": transport.purposes, "elapsed_ms": round((time.monotonic() - started) * 1000, 1)}
        save(path / "attempt.json", scrub(record, key))
        return reason


def execute_slots(out, plan, cases, gate, key, *, mock=None):
    offline = gate["mode"] == "MOCK"
    need((offline and isinstance(mock, httpx.MockTransport) and key == MOCK_KEY) or
         (gate["mode"] == "SDK_PROVIDER" and gate["claim_created"] is True and mock is None and key != MOCK_KEY),
         "MEMORY_EXECUTION_MODE_OR_CLAIM_MISMATCH")
    need(tuple(slot["id"] for slot in plan["trials"]) == ALLOWED, "MEMORY_SLOT_ORDER_DRIFT")
    stop = None
    for slot in plan["trials"]:
        path = out / slot["id"]
        if stop:
            path.mkdir()
            save(path / "attempt.json", {"trial_id": slot["id"], "status": "NOT_RUN", "reason": stop})
            continue
        try:
            stop = asyncio.run(run_trial(path, plan, gate, slot, cases[slot["case_id"]], key, mock=mock))
        except Exception as error:
            stop = scrub(str(error), key) if isinstance(error, StopCampaign) else type(error).__name__
            path.mkdir(exist_ok=True)
            save(path / "capture_error.json", {"trial_id": slot["id"], "reason": stop})
            if not (path / "attempt.json").exists():
                save(path / "attempt.json", {"trial_id": slot["id"], "status": "INCOMPLETE", "reason": stop})
        print(slot["id"], "STOPPED" if stop else "EXECUTED", flush=True)
    save(out / "campaign_outcome.json", {"execution_mode": gate["mode"], "attempts": gate["initiated"],
                                        "actual_provider_requests": 0 if offline else gate["initiated"],
                                        "stop_reason": stop, "real_semantics": "NOT_RUN" if offline else "PENDING"})
    return int(stop is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute-sha")
    for name in ("authorization-record", "readiness-record", "local-precheck", "credential-config"):
        parser.add_argument("--" + name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-local", action="store_true")
    mode.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    check_fence()
    out = args.out.resolve()
    shared_git = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve()
    external = [p.resolve() for p in (args.authorization_record, args.readiness_record, args.local_precheck,
                                      args.credential_config) if p]
    need(not out.exists() and not any(path.is_relative_to(root) for path in [out, *external]
                                     for root in (ROOT, shared_git.parent)), "USE_NEW_EXTERNAL_OUTPUT_AND_EXTERNAL_APPROVALS")
    need(not git("status", "--porcelain", "--untracked-files=all")
         and not git("diff", "--name-only", BASE, "HEAD", "--", ".", ":(exclude)" + STAGE),
         "CLEAN_WORKTREE_AND_LOCKED_RUNTIME_REQUIRED")
    approved_mode = args.prepare_local or args.execute_sha
    need(not (args.prepare_local and args.execute_sha) and not (args.mock and args.execute_sha)
         and (approved_mode or not external), "MEMORY_MODE_ARGUMENT_CONFLICT")
    plan, cases, manifest_sha = load_inputs()
    now = datetime.now(timezone.utc)
    head = git("rev-parse", "HEAD").decode().strip()
    with patch.object(admission, "CAMPAIGN", CAMPAIGN), patch.object(common, "CAMPAIGN", CAMPAIGN):
        identity = admission.launch_identity(head, plan, manifest_sha)
        if not approved_mode and not args.mock:
            out.mkdir(parents=True)
            save(out / "candidate.json", {"identity": identity, "official_price_check_draft": admission.pricing_expectation(plan, now),
                                          "status": "READY_FOR_EXACT_SHA_ADMISSION", "actual_provider_requests": 0})
            return 0
        if args.mock:
            gate = {**identity, "mode": "MOCK", "initiated": 0, "expires_at": (now + timedelta(minutes=10)).isoformat()}
            out.mkdir(parents=True)
            save(out / "campaign.json", gate)
            return execute_slots(out, plan, cases, gate, MOCK_KEY, mock=httpx.MockTransport(mock_answer))
        need(git("rev-parse", "--abbrev-ref", "HEAD").decode().strip() == "HEAD",
             "DETACHED_EXECUTION_WORKTREE_REQUIRED")
        need(not (shared_git / (CAMPAIGN + ".claim.json")).exists(), "CAMPAIGN_ALREADY_CLAIMED")
        bound, expiry, local, key = admission.external_admission(identity, plan, args, now)
        if args.prepare_local:
            out.mkdir(parents=True)
            save(out / "local_precheck.json", local)
            print("LOCAL_CREDENTIAL_PREFLIGHT_OK (no network or sends)")
            return 0
        gate = {**bound, "mode": "SDK_PROVIDER", "initiated": 0, "expires_at": expiry.isoformat(),
                "claimed_at": now.isoformat(), "readiness_sha256": sha256(args.readiness_record.read_bytes()).hexdigest()}
        admission.claim_once(shared_git, gate)
        gate["claim_created"] = True
        out.mkdir(parents=True)
        save(out / "campaign.json", gate)
        return execute_slots(out, plan, cases, gate, key)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(str(error) if isinstance(error, StopCampaign) else type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
