"""One context-only Q1 journey across the three strategies through the formal SDK."""
import argparse
import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

import httpx
from pytest import MonkeyPatch

from assets import ROOT, RUNTIME, frozen, git, history_for, write_json

sys.path.insert(0, str(ROOT / "docs/evidence/abc-live-env-unblock-01"))
from run_abc_eval import _setup_harness

sys.path.insert(0, str(ROOT / "docs/evidence/ops-eval-03-a-preflight"))
from run_mock import ledger
from wire_grader import sdk_tool_specs

from langchain_core.messages import messages_from_dict
from langchain_openai.chat_models.base import _convert_message_to_dict
from opspilot.assistant import create_assistant_model, run_assistant
from opspilot.domain import chat
from opspilot.domain.assistant_runtime_grant import bind_run, provision_default_grant, runtime_config_from_env
from opspilot.domain.database import connect

ENDPOINT = "https://api.deepseek.com"
FIXTURE_KEY = "ctx-ablation-not-a-real-credential"


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def synthetic_summary(material):
    prior = material["previous_summary"] or {}
    props = {name: list(prior.get(name, [])) for name in (
        "constraints", "user_assertions", "corrections", "rejected_hypotheses", "unresolved_items", "timeline",
    )}
    goal = prior.get("initial_goal")
    for row in material["new_messages"]:
        first = row["body"].split("\n", 1)[0]
        if row["role"] != "user" or first.startswith("Background inventory log"):
            continue
        item = {"text": first, "source_sequences": [row["sequence"]]}
        if row["sequence"] == 1:
            goal = item
        else:
            props["user_assertions"].append(item)
    return {"initial_goal": goal or {"text": "", "source_sequences": []}, **props}


def precompute(db, run_id):
    with connect(db) as connection:
        run = connection.execute("SELECT * FROM task_runs WHERE run_id=?", (run_id,)).fetchone()
        count = connection.execute("SELECT COUNT(*) FROM context_compression_attempts WHERE run_id=?", (run_id,)).fetchone()[0]
        assert count == 0
        one = chat._prepare_context(connection, run, "deepseek-flash", db)
        two = chat._prepare_context(connection, run, "deepseek-flash", db)
        assert digest(one) == digest(two)
    return {"deterministic_same_strategy_prepared_digest": digest(one),
            "needs_compression_without_tool_reserve": one["needs_compression"],
            "configured": one["context_budget"], "full_estimate": one.get("full_context_estimate")}


def no_sync(_request):
    raise AssertionError("unexpected synchronous SDK dispatch")


async def trial(root, cases, case, strategy, history, profile):
    root.mkdir()
    db, checkpoint = root / "domain.sqlite3", root / "checkpoint.sqlite3"
    owner = "ctx-study-" + strategy.lower()
    trace, dispatches = [], []
    with MonkeyPatch.context() as env:
        env_map = {
            "OPSPILOT_MODEL_API_KEY": FIXTURE_KEY, "OPSPILOT_MODEL_NAME": profile["id"], "OPSPILOT_MODEL_BASE_URL": ENDPOINT,
            "OPSPILOT_MODEL_CONFIG_VERSION": "ctx-ablation-v1", "OPSPILOT_MODEL_PRICE_VERSION": "ctx-peak-2026-12-01",
            "OPSPILOT_ASSISTANT_SERVICE_IDENTITY": "CTX_OFFLINE_STUDY", "OPSPILOT_ASSISTANT_PROVIDER_ENABLED": "1",
            "OPSPILOT_ASSISTANT_RUNTIME_ENABLED": "1", "OPSPILOT_CONTEXT_STRATEGY": strategy,
            "OPSPILOT_CONTEXT_WINDOW_TOKENS": str(profile["context_window"]),
            "OPSPILOT_CONTEXT_INPUT_BUDGET_TOKENS": str(profile["input_limit"]),
            "OPSPILOT_CONTEXT_OUTPUT_RESERVE_TOKENS": str(profile["output_reserve"]),
            "OPSPILOT_CONTEXT_SAFETY_MARGIN_TOKENS": str(profile["safety_margin"]),
        }
        for key, value in env_map.items():
            env.setenv(key, value)
        env.delenv("OPSPILOT_ASSISTANT_EXPERIMENT_ID", raising=False)
        session, run_id, epoch, identity = _setup_harness()._seed_domain(db, owner, history, case["question"])
        env.setenv("OPSPILOT_CONTEXT_STRATEGY", strategy)
        config = runtime_config_from_env()
        pre = precompute(db, run_id)
        now = datetime.now(timezone.utc)
        cap = 1 if strategy == "RECENT_WINDOW" else 3
        grant = provision_default_grant(
            db, grant_source="OPS-EVAL-04-A SDK Mock only", operator_id="offline-context-operator", **config,
            input_rate_micro_per_million=300000, output_rate_micro_per_million=1200000,
            max_input_tokens=12000, max_output_tokens=1024, total_limit_usd_micro=cap * 4829,
            valid_from=(now - timedelta(minutes=1)).isoformat(), expires_at=(now + timedelta(minutes=20)).isoformat(),
            evidence_ref="Frozen Q1 context-only offline fixture", evidence_digest=digest(cases), idempotency_key="offline-grant",
        )
        binding = bind_run(db, run_id, config)

        def respond(request):
            raw = request.content
            body = json.loads(raw)
            [permit] = [row for row in ledger(db)["spends"] if row["status"] == "SEND_GRANTED"]
            call_id = permit["assistant_call_id"]
            with connect(db) as connection:
                row = connection.execute("SELECT request_json FROM assistant_calls WHERE call_id=? AND run_id=?",
                                         (call_id, run_id)).fetchone()
            prepared = json.loads(row["request_json"])
            kind = "SUMMARY" if prepared.get("purpose") == "CONTEXT_COMPRESSION" else "ANSWER"
            assert len(dispatches) < cap
            assert request.method == "POST" and str(request.url) == ENDPOINT + "/chat/completions"
            assert (body["model"], body["max_tokens"], body["temperature"], body["stream"], body["thinking"]) == (
                "deepseek-flash", 1024, 0, False, {"type": "disabled"})
            assert sha256(raw).hexdigest() == permit["http_body_digest"]
            assert permit["run_id"] == run_id and permit["session_id"] == session and permit["grant_id"] == grant["grant_id"]
            assert permit["reserved_usd_micro"] == 4829 and permit["requested_max_output_tokens"] == 1024
            if kind == "SUMMARY":
                assert strategy != "RECENT_WINDOW" and "tools" not in body and "tool_choice" not in body
                assert body["messages"] == prepared["messages"] and prepared["max_output_tokens"] == 1024
                material = json.loads(body["messages"][1]["content"].split("\n", 1)[1])
                content = json.dumps(synthetic_summary(material), ensure_ascii=False)
            else:
                assert body["tool_choice"] == "none" and body["tools"] == sdk_tool_specs(prepared["tools"])
                assert body["messages"] == [_convert_message_to_dict(m) for m in messages_from_dict(prepared["messages"])]
                assert [m["content"] for m in body["messages"] if m["role"] == "user"].count(case["question"]) == 1
                content = "SYNTHETIC_MOCK_FINAL_ANSWER_WITHOUT_SEMANTIC_GRADE"
            wire = {"kind": kind, "exact_request_sha256": permit["http_body_digest"], "messages": body["messages"],
                    "tools": body.get("tools", []), "tool_choice": body.get("tool_choice"), "allowance": permit,
                    "synthetic_response": content}
            dispatches.append(wire)
            data = {"id": "mock-ctx-" + uuid4().hex, "model": profile["id"], "object": "chat.completion",
                    "created": 1, "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 1400, "completion_tokens": 160, "total_tokens": 1560}}
            return httpx.Response(200, headers={"x-request-id": data["id"]}, json=data)

        mock = httpx.MockTransport(respond)
        model = create_assistant_model(runtime_grant_binding=binding, transport_async=mock,
                                       transport_sync=httpx.MockTransport(no_sync))
        assert model.max_retries == 0 and model.request_timeout == 30
        outcome = await run_assistant(
            db, checkpoint, owner, run_id, model=model, runtime_grant_binding=binding, worker_epoch=epoch,
            tool_choice_override="none", trace=lambda event, **fields: trace.append({"event": event, **fields}),
        )
        book = ledger(db)
        manifest = chat.get_chat_manifest(db, identity, run_id)
        with connect(db) as conn:
            records = [dict(row) for row in conn.execute(
                "SELECT sequence,role,body,body_digest FROM messages WHERE session_id=? ORDER BY sequence", (session,))]
        assert [(r["sequence"], r["role"], r["body"]) for r in records[:29]] == [
            (r["sequence"], r["role"], r["body"]) for r in history]
        assert records[29]["body"] == case["question"]
        write_json(root / "evidence.json", {"strategy": strategy, "run_id": run_id, "session_id": session,
                   "history_sha256": digest(history), "preparation": pre, "outcome": outcome, "manifest": manifest,
                   "ledger": book, "dispatches": dispatches, "domain_messages": records, "trace": trace})
        return {"strategy": strategy, "run_id": run_id, "session_id": session, "grant_id": grant["grant_id"],
                "status": outcome.get("status"), "error": outcome.get("error"), "dispatch_kinds": [d["kind"] for d in dispatches],
                "prompt_contains": [d["kind"] == "ANSWER" and "HISTORICAL SESSION SUMMARY" in str(d["messages"]) for d in dispatches],
                "ledgers": [entry["status"] for entry in book["spends"]],
                "summary_ids": [a["summary_id"] for a in manifest["compression_attempts"] if a["summary_id"]],
                "budget_input": manifest["context_budget"]["input_budget_tokens"],
                "same_history": digest(history), "mock_settled_usd_micro": sum(x["settled_usd_micro"] or 0 for x in book["spends"]),
                "preparation": pre}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    target = cli.parse_args().out.resolve()
    import sitecustomize

    assert getattr(sitecustomize, "AUDIT_FENCE_ACTIVE", False) and not target.is_relative_to(ROOT)
    assert not git("diff", "--name-only", RUNTIME, "--", "opspilot", "knowledge", "skills", "tests", "requirements.lock.txt")
    assert not (ROOT / ".env").exists()
    cases = frozen("CASES.json")
    one, = (row for row in cases["cases"] if row["id"] == "Q1")
    history = history_for(cases, one)
    assert digest(history_for(cases, one)) == digest(history)
    target.mkdir(parents=True)
    results = []
    for strategy in cases["strategies"]:
        try:
            result = asyncio.run(trial(target / strategy, cases, one, strategy, history, cases["model"]))
        except Exception as error:
            import traceback

            (target / f"{strategy}-exception.log").write_text(traceback.format_exc(), encoding="utf-8")
            result = {"strategy": strategy, "status": "ERROR", "error": f"{type(error).__name__}: {error}"}
        print(result["strategy"], result["status"], result.get("dispatch_kinds"), result.get("error"))
        results.append(result)
    valid = all(row["status"] == "SUCCEEDED" and set(row["ledgers"]) == {"DELIVERED"} for row in results)
    if valid:
        assert len({row["same_history"] for row in results}) == 1 and len({row["grant_id"] for row in results}) == 3
        assert results[0]["dispatch_kinds"] == ["ANSWER"]
        assert all("SUMMARY" in row["dispatch_kinds"] and any(row["prompt_contains"]) for row in results[1:])
        summary_ids = [s for row in results for s in row["summary_ids"]]
        assert len(summary_ids) == len(set(summary_ids))
    write_json(target / "EXECUTION_READINESS.json", {"kind": "Q1_OFFLINE_SDK_MOCK", "status": "EVIDENCE_OBSERVED" if valid else "BLOCKED",
               "runtime_sha": RUNTIME, "live_assessment": "NOT_RUN", "new_provider_requests": 0,
               "provider_usd": 0, "production_writes": 0, "mock_cases": results,
               "unrun_frozen_trials": ["Q2 × all strategies", "Q3 × all strategies"], "live_execution_authorized": False})
    return int(not valid)


if __name__ == "__main__":
    raise SystemExit(main())
