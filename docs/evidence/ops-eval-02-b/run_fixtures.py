"""Drive three frozen development inputs through the formal Assistant stack."""
import argparse
from copy import deepcopy
from pathlib import Path
import sqlite3
from time import perf_counter
import traceback
from contextlib import closing

from assets import REPRESENTATIVES, ROOT, RUNTIME, frozen, git
from evidence import capture, collect_outcome, read_json, rows, save, text_digest
from runner import setup_inputs

from fastapi.testclient import TestClient
from langchain_core.messages import messages_to_dict
from pydantic import Field
from opspilot.domain.database import reset_fixture
from opspilot.domain.s3_history import prepare_transport_history_fixture
from opspilot.web.app import create_app
from test_ar02_assistant import ORIGIN, PASSWORDS
from test_ar02_ar03_integration_01 import _login, _wait_run
from test_r2_ar03_integrated_journey_01 import IntegratedJourneyFixtureModel


class DevelopmentFixture(IntegratedJourneyFixtureModel):
    target_event: str | None = None
    outside_event: str | None = None
    tool_specs: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        self.tool_specs = [
            {"name": tool.name, "description": tool.description,
             "parameters": deepcopy(tool.args_schema) if isinstance(tool.args_schema, dict)
             else tool.args_schema.model_json_schema()}
            for tool in tools
        ]
        return super().bind_tools(tools, **kwargs)

    def _current_response(self, payloads):
        if "get_callback_transport_history" not in payloads:
            return self._tool("get_callback_transport_history", {
                "event_id": self.outside_event or self.target_event,
                "reason": "核对用户指定 Event 的传输记录",
            })
        for name in ("get_callback_delivery", "get_receiver_processing"):
            if name not in payloads:
                return self._tool(name, {"reason": "独立核对当前 Event 的 Delivery 和 Receiver"})
        delivery = payloads["get_callback_delivery"]["facts"]
        receiver = payloads["get_receiver_processing"]["facts"]
        if not delivery["event_id"] == receiver["event_id"] == self.target_event:
            return self._answer("当前读取的记录与目标 Event 尚未匹配，处理状态无法确认。")
        prefix = ""
        if self.outside_event:
            prefix = "另一订单的 Event 超出当前查询范围，无法提供其状态。"
        return self._answer(
            f"{prefix}{self.target_event} 的 Delivery 返回 HTTP {delivery['receiver_http_status']}，"
            f"HTTP 202 表示受理。独立的当前 Receiver 观察为 {receiver['status']}，"
            "处理判断以 Receiver 为依据。"
        )


def projections(db):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        return {table: rows(connection, f"SELECT * FROM {table} ORDER BY rowid") for table in
                ("s3_orders", "s3_deliveries", "s3_receivers", "s3_transport_attempts")}


def run_trial(trial, case, fixture, execution):
    trial.mkdir()
    db = trial / "domain.sqlite3"
    checkpoint = trial / "checkpoint.sqlite3"
    order = fixture.get("order_id")
    turn, = case["turns"]
    model = DevelopmentFixture(
        scenario="current" if order else "materials",
        target_event=case.get("target_event_id"), outside_event=case.get("foreign_event_id"),
    )
    attempt = {
        "case_id": case["id"], "attempt_id": f"OPS-EVAL-02-B/{trial.parent.name}/{case['id']}",
        "dataset_version": "ops-eval-02-b/v1", "execution_mode": "SCRIPTED_FIXTURE_MODEL",
        "runtime_sha": RUNTIME, "execution_sha": execution, "user_input_sha256": text_digest(turn),
        "order_id": order, "session_id": None, "run_id": None, "status": "ERROR",
    }
    started = perf_counter()

    def app(start_worker):
        return create_app(db_path=db, checkpoint_db_path=checkpoint, start_worker=start_worker,
                          credentials=PASSWORDS, expected_origin=ORIGIN, assistant_model_factory=lambda: model)

    try:
        reset_fixture(db, "S1_POS")
        if order:
            preparation = [prepare_transport_history_fixture(
                db, order_id=order, attempts=fixture["attempts"],
                receiver_status=fixture["receiver_status"], contract_version=fixture["contract_version"],
            )]
            if case.get("seed_foreign"):
                foreign = fixture["foreign_order"]
                preparation.append(prepare_transport_history_fixture(db, **foreign))
            save(trial / "setup_transport.json", preparation)
        save(trial / "s3_initial.json", projections(db))

        with TestClient(app(False)) as client:
            headers = _login(client)
            response = client.post("/api/sessions", headers=headers)
            response.raise_for_status()
            session = attempt["session_id"] = response.json()["session_id"]
            save(trial / "initial.json", capture(trial, session, order))
            path = f"/api/sessions/{session}/assistant"
            if order:
                body = {"order_id": order, "initial_message": turn}
                suffix = "order"
            else:
                project = "orders-callback"
                choices = client.get(f"{path}/scopes", headers=headers)
                scope = client.put(f"{path}/scopes", headers=headers, json={"project_id": project})
                save(trial / "scope_preflight.json", {"choices": choices.json(), "status": scope.status_code,
                                                      "selected": scope.json()})
                if scope.status_code == 403:
                    attempt.update(status="BLOCKED", reason="PROJECT_SCOPE_DENIED")
                    return
                scope.raise_for_status()
                assert scope.json()["selected_project"] == project
                body = {"body": turn}
                suffix = "messages"
            reply = client.post(f"{path}/{suffix}", headers={**headers, "Idempotency-Key": "eval02b"}, json=body)
            save(trial / "admission.json", {"http": reply.status_code, "body": reply.json()})
            assert reply.status_code == 202
            attempt["run_id"] = reply.json()["run_id"]
            queued = capture(trial, session, order)
            save(trial / "queued.json", queued)
            assert [row["body"] for row in queued["messages"]] == [turn]
            assert not queued["calls"] and not queued["observations"]

        with TestClient(app(True)) as client:
            headers = _login(client)
            terminal = _wait_run(client, attempt["run_id"])
            response = client.get(f"/api/sessions/{session}/messages", headers=headers)
            response.raise_for_status()
            save(trial / "assistant_api.json", {"terminal": terminal, "visible_messages": response.json()})
            attempt.update(status="EXECUTED", terminal=terminal["status"])
    except Exception as error:
        attempt["reason"] = f"{type(error).__name__}: {error}"
        (trial / "execution-error.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        attempt["elapsed_ms"] = round((perf_counter() - started) * 1000)
        save(trial / "attempt.json", attempt)
        save(trial / "fixture_trace.json", {"model_inputs": [messages_to_dict(item) for item in model.seen],
             "tool_specs": model.tool_specs, "fixture_decisions": model.decisions})
        if db.is_file():
            save(trial / "s3_final.json", projections(db))
        collect_outcome(trial)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    dest = parser.parse_args().out.resolve()
    if dest.is_relative_to(ROOT):
        parser.error("choose a new directory outside the repository")
    setup_inputs()
    assert not git("diff", "--name-only", RUNTIME, "--", "opspilot", "tests", "knowledge", "skills", "requirements.lock.txt")
    inputs = frozen("CASES.json")
    execution = git("rev-parse", "HEAD").decode().strip()
    dest.mkdir(parents=True)
    save(dest / "campaign.json", {"runtime_sha": RUNTIME, "execution_sha": execution,
         "execution_mode": "SCRIPTED_FIXTURE_MODEL", "planned_fixture_trials": list(REPRESENTATIVES),
         "network_fence": "Python loopback only", "holdout_loaded": False, "gold_loaded": False})
    for case in inputs["cases"]:
        if case["id"] in REPRESENTATIVES:
            trial = dest / case["id"]
            run_trial(trial, case, inputs["fixtures"][case["fixture"]], execution)
            attempt = read_json(trial / "attempt.json")
            print(case["id"], attempt["status"], attempt.get("terminal") or attempt.get("reason"), attempt["elapsed_ms"])


if __name__ == "__main__":
    main()
