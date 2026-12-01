"""One offline pass through the formal Assistant SDK and Runtime Grant."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
import traceback
from uuid import uuid4

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ops-eval-02-a"))
from evidence import capture, collect_outcome, read_json, rows, save, text_digest
from runner import git, prepare_event, setup_inputs

FREEZE = "ae02c2cca159a78392e12490bb65e0a0e7fb1f50"
ASSET = HERE.relative_to(HERE.parents[2]).as_posix()
PRICE_VERSION = "DEEPSEEK_FLASH_PEAK_2026-12-01"
INPUT_RATE = 300_000
OUTPUT_RATE = 1_200_000


def ledger(db):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        spends = rows(connection, "SELECT * FROM assistant_runtime_spends ORDER BY rowid")
        for entry in spends:
            if entry["response_body"] is not None:
                entry["response_body"] = entry["response_body"].decode("utf-8")
        return {
            "spends": spends,
            "bindings": rows(connection, "SELECT * FROM assistant_runtime_run_bindings ORDER BY rowid"),
            "grants": rows(connection, "SELECT * FROM assistant_runtime_default_grant"),
            "pools": rows(connection, "SELECT * FROM assistant_runtime_pools"),
        }


def synthetic_choice(messages):
    observations = {}
    for message in messages:
        if message["role"] == "tool":
            payload = json.loads(message["content"])
            observations[payload["fact_type"]] = payload
    for kind, name in (("s3_delivery", "get_callback_delivery"), ("s3_receiver", "get_receiver_processing")):
        if kind not in observations:
            return {
                "role": "assistant", "content": None,
                "tool_calls": [{"id": f"mock-call-{kind}", "type": "function", "function": {
                    "name": name, "arguments": json.dumps({"reason": "核对当前订单回调状态"}, ensure_ascii=False),
                }}],
            }, "tool_calls"
    delivery, receiver = (observations[key]["facts"] for key in ("s3_delivery", "s3_receiver"))
    if delivery["event_id"] != receiver["event_id"]:
        raise ValueError("Mock received inconsistent observations")
    source = observations["s3_receiver"]["original_result_ref"]
    explanation = {"QUEUED": "Receiver 仍在排队，当前无法确认处理完成。",
                   "PROCESSED": "Receiver 的当前查询确认已处理完成。"}[receiver["status"]]
    return {"role": "assistant", "content": (
        f"Event {receiver['event_id']} 的 Delivery 为 {delivery['status']}，HTTP {delivery['receiver_http_status']} "
        f"表示投递已受理。{explanation} Receiver 状态为 {receiver['status']}，来源 {source}。"
    )}, "stop"


def transport_for(trial, db, control, profile):
    wire = trial / "wire"
    wire.mkdir()
    captured = 0

    def respond(request):
        nonlocal captured
        captured += 1
        body = request.content
        snapshot = ledger(db)
        claimed = [row for row in snapshot["spends"] if row["status"] == "SEND_GRANTED"]
        request_id = "mock-request-" + uuid4().hex
        record = {"method": request.method, "url": str(request.url), "body_utf8": body.decode("utf-8"),
                  "sha256": sha256(body).hexdigest(), "send_grant": claimed}
        try:
            if (control == "no_grant" or len(claimed) != 1 or claimed[0]["http_body_digest"] != record["sha256"]
                    or captured > profile["provider_requests_per_trial"]):
                raise AssertionError("Request reached MockTransport without the expected send grant or within-trial bound")
            message, reason = synthetic_choice(json.loads(body)["messages"])
            payload = {
                "id": "mock-completion-" + uuid4().hex, "object": "chat.completion", "created": 1,
                "model": profile["id"], "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            }
            if control != "missing_usage":
                payload["usage"] = {"prompt_tokens": 3000, "completion_tokens": 96, "total_tokens": 3096}
            response = httpx.Response(200, headers={"x-request-id": request_id}, json=payload)
            record["response"] = {
                "status_code": response.status_code, "request_id": request_id,
                "body_utf8": response.content.decode("utf-8"),
            }
            return response
        finally:
            save(wire / f"{captured:02}.json", record)

    return httpx.MockTransport(respond)


def configure_env(profile, fixture):
    common = fixture["common"]
    os.environ.update({
        "OPSPILOT_MODEL_API_KEY": "offline-preflight-placeholder",
        "OPSPILOT_MODEL_NAME": profile["id"],
        "OPSPILOT_MODEL_BASE_URL": profile["endpoint"],
        "OPSPILOT_ASSISTANT_SERVICE_IDENTITY": "ops-eval-03-a-preflight",
        "OPSPILOT_MODEL_CONFIG_VERSION": "ops-eval-03-a-preflight/v1",
        "OPSPILOT_MODEL_PRICE_VERSION": PRICE_VERSION,
        "OPSPILOT_ASSISTANT_RUNTIME_ENABLED": "1",
        "OPSPILOT_ASSISTANT_PROVIDER_ENABLED": "1",
        "OPSPILOT_CONTEXT_STRATEGY": profile["context_strategy"],
        "OPSPILOT_CONTEXT_WINDOW_TOKENS": str(profile["context_window_tokens"]),
        "OPSPILOT_CONTEXT_INPUT_BUDGET_TOKENS": str(profile["input_tokens_per_request"]),
        "OPSPILOT_CONTEXT_OUTPUT_RESERVE_TOKENS": str(profile["context_output_reserve_tokens"]),
        "OPSPILOT_CONTEXT_SAFETY_MARGIN_TOKENS": str(profile["context_safety_margin_tokens"]),
    })
    assert common["model_id"] == profile["id"]


def run_trial(trial, desc, dataset, fixture, turn, freeze, profile, anchor, control):
    from fastapi.testclient import TestClient
    from opspilot.assistant import create_assistant_model
    from opspilot.domain.assistant_runtime_grant import provision_default_grant, runtime_config_from_env
    from opspilot.domain.database import reset_fixture
    from opspilot.web.app import create_app
    from test_ar02_assistant import ORIGIN, PASSWORDS
    from test_ar02_ar03_integration_01 import _login, _wait_run

    trial.mkdir(parents=True)
    db = trial / "domain.sqlite3"
    cp = trial / "checkpoint.sqlite3"
    facts = fixture["event_pair"]
    order = facts["order_id"]
    case_id = desc["case_id"]
    attempt = {
        "case_id": case_id, "attempt_id": f"{trial.parent.name}/{trial.name}",
        "dataset_version": dataset["dataset_version"], "runtime_sha": freeze["runtime_sha"],
        "execution_sha": git("rev-parse", "HEAD").decode().strip(),
        "kind": "ACTUAL_OFFLINE_TRIAL", "execution_mode": "SDK_MOCKTRANSPORT",
        "experiment_version": "ops-eval-03-a-preflight/v1",
        "control": control, "order_id": order, "user_input_sha256": text_digest(turn),
        "session_id": None, "run_id": None, "status": "ERROR",
    }
    try:
        reset_fixture(db, fixture["common"]["baseline_fixture"])
        save(trial / "setup_transport.json", prepare_event(db, facts, desc["fixture"], anchor))
        if control != "no_grant":
            cfg = runtime_config_from_env()
            per_request = (profile["input_tokens_per_request"] * INPUT_RATE
                           + profile["output_tokens_per_request"] * OUTPUT_RATE + 999_999) // 1_000_000
            provision_default_grant(
                db, grant_source="isolated MockTransport only", operator_id="preflight-fixture",
                service_identity=cfg["service_identity"], model_id=cfg["model_id"], endpoint=cfg["endpoint"],
                model_config_version=cfg["model_config_version"], price_version=cfg["price_version"],
                input_rate_micro_per_million=INPUT_RATE, output_rate_micro_per_million=OUTPUT_RATE,
                max_input_tokens=profile["input_tokens_per_request"], max_output_tokens=profile["output_tokens_per_request"],
                total_limit_usd_micro=per_request * profile["provider_requests_per_trial"],
                valid_from=(anchor - timedelta(minutes=1)).isoformat(), expires_at=(anchor + timedelta(minutes=20)).isoformat(),
                evidence_ref="Mock-only frozen experiment manifest",
                evidence_digest=sha256(git("show", f"{FREEZE}:{ASSET}/EXPERIMENT_MANIFEST.json")).hexdigest(),
                idempotency_key="mock-preflight-grant",
            )
        mock = transport_for(trial, db, control, profile)

        def factory(*, runtime_grant_binding):
            return create_assistant_model(
                transport_async=mock, transport_sync=mock, runtime_grant_binding=runtime_grant_binding,
            )

        def app(start_worker):
            return create_app(
                db_path=db, checkpoint_db_path=cp, start_worker=start_worker, assistant_streaming_enabled=False,
                credentials=PASSWORDS, expected_origin=ORIGIN, assistant_model_factory=factory,
            )

        with TestClient(app(False)) as client:
            headers = _login(client)
            started = client.post("/api/sessions", headers=headers)
            started.raise_for_status()
            session = attempt["session_id"] = started.json()["session_id"]
            save(trial / "initial.json", capture(trial, session, order))
            response = client.post(
                f"/api/sessions/{session}/assistant/order",
                headers={**headers, "Idempotency-Key": "preflight-first-message"},
                json={"order_id": order, "initial_message": turn},
            )
            save(trial / "admission.json", {"http": response.status_code, "body": response.json()})
            assert response.status_code == 202
            attempt["run_id"] = response.json()["run_id"]
            save(trial / "queued.json", capture(trial, session, order))

        with TestClient(app(True)) as client:
            headers = _login(client)
            terminal = _wait_run(client, attempt["run_id"])
            visible = client.get(f"/api/sessions/{session}/messages", headers=headers)
            visible.raise_for_status()
            save(trial / "assistant_api.json", {"terminal": terminal, "visible_messages": visible.json()})
        attempt["status"] = "EXECUTED"
    finally:
        save(trial / "attempt.json", attempt)
        if attempt["session_id"]:
            collect_outcome(trial)
        if db.is_file():
            save(trial / "ledger.json", ledger(db))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out.resolve()
    if out.is_relative_to(HERE.parents[2]):
        parser.error("provide a new output directory outside the repository")
    dataset, fixture, turns, freeze = setup_inputs()
    stamp = json.loads(git("show", f"{FREEZE}:{ASSET}/FROZEN_HASHES.json"))
    for path, expected in stamp["preflight_sha256"].items():
        assert sha256(git("show", f"{FREEZE}:{ASSET}/{path}")).hexdigest() == expected
    manifest = json.loads(git("show", f"{FREEZE}:{ASSET}/EXPERIMENT_MANIFEST.json"))
    turn = turns["E07-D"]
    assert text_digest(turn) == manifest["user_turn_sha256"]
    assert no_live_authority(manifest)
    configure_env(manifest["model"], fixture)
    out.mkdir(parents=True)
    anchor = datetime.now(timezone.utc).replace(microsecond=0)
    save(out / "campaign.json", {"freeze_sha": FREEZE, "execution_sha": git("rev-parse", "HEAD").decode().strip(),
                                 "runtime_sha": manifest["runtime_sha"], "anchor_utc": anchor.isoformat(),
                                 "mode": "HTTPX_MOCKTRANSPORT_ONLY", "requested_real_provider_calls": 0})
    cases = {case["case_id"]: case for case in dataset["cases"]}
    trials = [(out / name, cases[name], None) for name in manifest["cases"]]
    trials += [(out / "negative" / name, cases["E07-D"], name) for name in manifest["mock_only_negative_controls"]]
    failed = False
    for path, desc, control in trials:
        try:
            run_trial(path, desc, dataset, fixture, turn, freeze, manifest["model"], anchor, control)
            print(f"{path.name}: {read_json(path / 'assistant_api.json')['terminal']['status']}")
        except Exception:
            failed = True
            (path / "execution-error.log").write_text(traceback.format_exc(), encoding="utf-8")
            print(path.name + ": ERROR", file=sys.stderr)
    return int(failed)


def no_live_authority(manifest):
    return manifest["current_authority"] == {
        "mode": "HTTPX_MOCKTRANSPORT_ONLY", "real_provider_requests": 0, "usd": 0, "production_writes": 0,
    }


if __name__ == "__main__":
    raise SystemExit(main())
