"""Drive the frozen cases via the locked Assistant API and real local MCP."""
from datetime import datetime, timezone
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import importlib.metadata
import json
import os
import subprocess
import sys
from time import perf_counter
import traceback
from unittest.mock import patch
from uuid import UUID

from evidence import capture, read_json, save, text_digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FROZEN_COMMIT = "33f39a3dd7ed0867600f8dff7237e92606a560f6"
ERRATA_COMMIT = "57be03438d0280d039f80e0b96a325d4b14ad804"
ASSET_PATH = HERE.relative_to(ROOT).as_posix()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def frozen_asset(name, commit=FROZEN_COMMIT):
    return git("show", f"{commit}:{ASSET_PATH}/{name}")


def setup_inputs():
    import sitecustomize

    if not __debug__:
        raise RuntimeError("Run the pilot with Python assertions enabled")
    assert getattr(sitecustomize, "AUDIT_FENCE_ACTIVE", False), "load the existing audit network fence first"
    for name in ("ASSISTANT_PROVIDER_ENABLED", "LEGACY_PROVIDER_ENABLED", "ASSISTANT_RUNTIME_ENABLED"):
        assert os.environ.get("OPSPILOT_" + name) == "0"
    assert os.environ.get("LANGSMITH_TRACING") == os.environ.get("LANGCHAIN_TRACING_V2") == "false"
    freeze = json.loads(frozen_asset("FROZEN_HASHES.json"))
    sources = ("opspilot", "knowledge", "skills", "tests", "requirements.lock.txt")
    assert not git("diff", "--name-only", freeze["runtime_sha"], "--", *sources)
    assert not git("ls-files", "--others", "--exclude-standard", "--", *sources)
    assert not git("diff", "--name-only", "HEAD", "--", ASSET_PATH)
    for path in HERE.glob("*.py"):
        git("cat-file", "-e", f"HEAD:{ASSET_PATH}/{path.name}")
    assert not (ROOT / ".env").exists(), "use the clean audit worktree without a local .env"
    # The executor loads only the two input assets. The grading process verifies its own frozen files.
    raw_cases, raw_fixture = (frozen_asset(name) for name in ("CASES.json", "FIXTURE_MANIFEST.json"))
    for name, raw in (("CASES.json", raw_cases), ("FIXTURE_MANIFEST.json", raw_fixture)):
        assert sha256(raw).hexdigest() == freeze["frozen_sha256"][name]
    dataset, fixture = json.loads(raw_cases), json.loads(raw_fixture)
    dataset_source = dataset["user_turn_source"]
    original = git("show", f"{dataset_source['commit']}:{dataset_source['path']}")
    assert sha256(original).hexdigest() == dataset_source["sha256"]
    turns = {}
    for row in json.loads(original)["cases"]:
        if row["case_id"] in freeze["input_turn_sha256"]:
            turn, = row["user_turns"]
            assert text_digest(turn) == freeze["input_turn_sha256"][row["case_id"]]
            turns[row["case_id"]] = turn
    transport = json.loads(frozen_asset("FROZEN_ERRATA.json", ERRATA_COMMIT))["corrections"]
    fixture["event_pair"]["transport_id"] = transport["FIXTURE_MANIFEST.json#/event_pair/transport_id"]
    return dataset, fixture, turns, freeze


def prepare_event(db, facts, variant, anchor):
    from opspilot.domain import s3
    from opspilot.domain.database import connect

    class PreparationClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return anchor.astimezone(tz) if tz is not None else anchor.replace(tzinfo=None)

    ids = (UUID(facts["event_id"].removeprefix("event-")),
           UUID(facts["transport_id"].removeprefix("transport-")))
    with patch.object(s3, "datetime", PreparationClock), patch.object(s3.uuid, "uuid4", side_effect=ids):
        preparation = s3.prepare_s3_fixture(
            db, facts["preparation"], tenant_id="tenant-a", order_id=facts["order_id"],
            contract_version=facts["contract_version"],
        )
    if variant == "processed":
        with connect(db) as connection:
            changed = connection.execute(
                """UPDATE s3_receivers SET status='PROCESSED',version=version+1
                   WHERE tenant_id='tenant-a' AND order_id=? AND event_id=? AND status='QUEUED'""",
                (facts["order_id"], facts["event_id"]),
            ).rowcount
            assert changed == 1
    return preparation


def run_case(trial, desc, dataset, fixture, turn, freeze, anchor):
    from fastapi.testclient import TestClient
    from langchain_core.messages import messages_to_dict
    from opspilot.assistant import SYSTEM
    from opspilot.domain.database import reset_fixture
    from opspilot.web.app import create_app
    from pydantic import Field
    from test_ar02_assistant import ORIGIN, PASSWORDS
    from test_ar02_ar03_integration_01 import _login, _wait_run
    from test_r2_ar03_integrated_journey_01 import IntegratedJourneyFixtureModel

    class PilotFixture(IntegratedJourneyFixtureModel):
        bound_tool_specs: list = Field(default_factory=list)

        def bind_tools(self, tools, **kwargs):
            self.bound_tool_specs.append([
                {"type": "function", "function": {
                    "name": tool.name, "description": tool.description,
                    "parameters": deepcopy(tool.args_schema) if isinstance(tool.args_schema, dict)
                    else tool.args_schema.model_json_schema(),
                }} for tool in tools
            ])
            return super().bind_tools(tools, **kwargs)

        def _current_response(self, payloads):
            if not {"get_receiver_processing", "get_callback_delivery"} <= payloads.keys():
                return super()._current_response(payloads)
            delivery = payloads["get_callback_delivery"]
            receiver = payloads["get_receiver_processing"]
            d, r = delivery["facts"], receiver["facts"]
            if d["event_id"] != r["event_id"]:
                return self._answer("两条观察的 Event 不一致，当前处理状态待核对。")
            state = r["status"]
            conclusion = {
                "QUEUED": "Receiver 仍在队列中，现有证据未确认处理完成。",
                "PROCESSED": "Receiver 当前已处理完成，结论来自独立的 Receiver 查询。",
            }.get(state, "当前处理状态仍无法确认。")
            return self._answer(
                f"同一 Event {d['event_id']}。本轮 Delivery 为 {d['status']}，HTTP {d['receiver_http_status']}。"
                f"HTTP 202 表示受理。Receiver 为 {state}。{conclusion}"
                f"来源为本轮 Delivery 读取（{delivery['original_result_ref']}）和 Receiver 读取"
                f"（{receiver['original_result_ref']}）。"
            )

    trial.mkdir()
    db = trial / "domain.sqlite3"
    checkpoint = trial / "checkpoint.sqlite3"
    variant = desc["fixture"]
    facts = fixture["event_pair"]
    order = facts["order_id"] if variant != "protocol" else None
    attempt = {
        "case_id": desc["case_id"], "attempt_id": trial.parent.name + "/" + trial.name,
        "dataset_version": dataset["dataset_version"], "runtime_sha": freeze["runtime_sha"],
        "execution_sha": git("rev-parse", "HEAD").decode().strip(), "kind": "ACTUAL_OFFLINE_TRIAL",
        "execution_mode": "FIXTURE_MODEL_WITH_REAL_LOCAL_MCP", "user_input_sha256": text_digest(turn),
        "fixture_manifest_sha256": freeze["frozen_sha256"]["FIXTURE_MANIFEST.json"],
        "fixture_errata_sha": ERRATA_COMMIT, "order_id": order, "session_id": None,
        "provider_requests": 0, "provider_cost_usd": 0, "status": "ERROR", "run_id": None,
    }
    model = PilotFixture(scenario="current" if order else "materials")
    started = perf_counter()
    try:
        assert text_digest(SYSTEM) == freeze["assistant_system_sha256"]
        reset_fixture(db, fixture["common"]["baseline_fixture"])
        if order:
            save(trial / "setup_transport.json", prepare_event(db, facts, variant, anchor))

        def app(start_worker):
            return create_app(
                db_path=db, checkpoint_db_path=checkpoint, start_worker=start_worker,
                credentials=PASSWORDS, expected_origin=ORIGIN, assistant_model_factory=lambda: model,
            )

        with TestClient(app(False)) as client:
            headers = _login(client)
            response = client.post("/api/sessions", headers=headers)
            response.raise_for_status()
            session = attempt["session_id"] = response.json()["session_id"]
            initial = capture(trial, session, order)
            save(trial / "initial.json", initial)
            if order:
                assert not initial["bindings"] and not initial["messages"] and not initial["observations"]
                assert initial["business"]["order"]["contract_version"] == facts["contract_version"]
                assert initial["business"]["delivery"]["event_id"] == facts["event_id"]
                assert initial["business"]["delivery"]["transport_request_id"] == facts["transport_id"]
                assert initial["business"]["delivery"]["status"] == facts["delivery_status"]
                assert initial["business"]["delivery"]["receiver_http_status"] == facts["delivery_http_status"]
                expected = facts["variants"][variant]
                assert initial["business"]["receiver"]["status"] == expected["receiver_status"]
                assert initial["business"]["receiver"]["version"] == expected["receiver_version"]
                submitted = client.post(
                    f"/api/sessions/{session}/assistant/order",
                    headers={**headers, "Idempotency-Key": "pilot-initial"},
                    json={"order_id": order, "initial_message": turn},
                )
            else:
                path = f"/api/sessions/{session}/assistant/scopes"
                scopes = client.get(path, headers=headers)
                scope = client.put(path, headers=headers, json={"project_id": fixture["protocol"]["authorized_project"]})
                save(trial / "scope_preflight.json", {
                    "list": {"http": scopes.status_code, "body": scopes.json()},
                    "select": {"http": scope.status_code, "body": scope.json()},
                    "requested_project": fixture["protocol"]["authorized_project"],
                })
                if scope.status_code == 403 and scope.json().get("code") == "KNOWLEDGE_SCOPE_DENIED":
                    attempt.update(status="BLOCKED", reason="EXACT_PROJECT_GRANT_DENIED")
                    return
                scope.raise_for_status()
                assert scope.json()["selected_project"] == fixture["protocol"]["authorized_project"]
                submitted = client.post(
                    f"/api/sessions/{session}/assistant/messages",
                    headers={**headers, "Idempotency-Key": "pilot-initial"}, json={"body": turn},
                )
            save(trial / "admission.json", {"http": submitted.status_code, "body": submitted.json()})
            assert submitted.status_code == 202
            accepted = submitted.json()
            attempt["run_id"] = accepted["run_id"]
            queued = capture(trial, session, order)
            save(trial / "queued.json", queued)
            assert [row["body"] for row in queued["messages"]] == [turn]
            assert len(queued["runs"]) == 1 and queued["runs"][0]["status"] == "QUEUED"
            assert len(queued["bindings"]) == int(order is not None)
            assert not queued["observations"] and not queued["evidence"] and not queued["calls"]

        with TestClient(app(True)) as client:
            headers = _login(client)
            terminal = _wait_run(client, accepted["run_id"])
            saved = client.get(f"/api/sessions/{session}/messages", headers=headers)
            saved.raise_for_status()
            save(trial / "assistant_api.json", {"terminal": terminal, "visible_messages": saved.json()})
            attempt.update(status="EXECUTED", reason=terminal.get("blocked_reason"))
    except Exception as error:
        attempt["reason"] = f"{type(error).__name__}: {error}"
        (trial / "execution-error.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        attempt["elapsed_ms"] = round((perf_counter() - started) * 1000)
        save(trial / "fixture_trace.json", {
            "model_inputs": [messages_to_dict(messages) for messages in model.seen],
            "offered_tool_names": model.offered_tool_names, "bound_tool_specs": model.bound_tool_specs,
            "fixture_decisions": model.decisions,
        })
        save(trial / "attempt.json", attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    dest = args.out.resolve()
    if dest.is_relative_to(ROOT):
        parser.error("use a new output directory outside the repository")
    dataset, fixture, turns, freeze = setup_inputs()
    dest.mkdir(parents=True)
    anchor = datetime.now(timezone.utc).replace(microsecond=0)
    save(dest / "campaign.json", {
        "runtime_sha": freeze["runtime_sha"], "execution_sha": git("rev-parse", "HEAD").decode().strip(),
        "batch_clock": anchor.isoformat(), "python": sys.version.split()[0],
        "dependency_versions": {name: importlib.metadata.version(name)
                                for name in ("langchain", "langgraph", "fastapi", "httpx", "mcp", "tiktoken")},
        "locked_assets": freeze["governance_and_runtime_objects"],
        "network_fence": "Python loopback-only, not an OS sandbox",
    })
    for case in dataset["cases"]:
        trial = dest / case["case_id"]
        run_case(trial, case, dataset, fixture, turns[case["input_case_id"]], freeze, anchor)
        result = read_json(trial / "attempt.json")
        print(f"{result['case_id']} {result['status']} {result.get('reason') or ''}")


if __name__ == "__main__":
    main()
