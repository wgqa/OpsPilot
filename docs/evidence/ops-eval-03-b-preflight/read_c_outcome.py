"""Read the original C Run and answer through the API with its worker disabled."""
import argparse
from pathlib import Path

from inputs import ROOT
from evidence import capture, read_json, save
from run_mock import ledger


def main():
    from fastapi.testclient import TestClient
    from opspilot.web.app import create_app
    from test_ar02_assistant import ORIGIN, PASSWORDS
    from test_ar02_ar03_integration_01 import _login

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    trial = args.trial.resolve()
    if trial.is_relative_to(ROOT):
        parser.error("read the original isolated local trial outside the repository")
    attempt = read_json(trial / "attempt.json")
    if (attempt["case_id"] != "C-HISTORY-EVENT" or not attempt.get("resumed_before_first_model_dispatch")
            or not attempt["stop_reason"].startswith("UnboundLocalError")
            or (trial / "assistant_api.json").exists()):
        parser.error("expected the one original C capture interrupted during API collection")
    db = trial / "domain.sqlite3"
    run_id, session_id = attempt["run_id"], attempt["session_id"]
    before = capture(trial, session_id, attempt["order_id"])
    ledger_before = ledger(db)

    def no_model(*args, **kwargs):
        raise AssertionError("A readback must never instantiate a model")

    with TestClient(create_app(db_path=db, checkpoint_db_path=trial / "checkpoint.sqlite3",
                               start_worker=False, credentials=PASSWORDS, expected_origin=ORIGIN,
                               assistant_model_factory=no_model)) as client:
        headers = _login(client)
        run = client.get(f"/api/runs/{run_id}", headers=headers)
        messages = client.get(f"/api/sessions/{session_id}/messages", headers=headers)
        run.raise_for_status()
        messages.raise_for_status()
    after = capture(trial, session_id, attempt["order_id"])
    before.pop("captured_at")
    after.pop("captured_at")
    assert before == after and ledger_before == ledger(db) == read_json(trial / "ledger.json")
    assert run.json()["status"] == "SUCCEEDED" and run.json()["run_id"] == run_id
    save(trial / "assistant_api.json", {"terminal": run.json(), "visible_messages": messages.json(),
                                       "mode": "READBACK_WORKER_DISABLED", "additional_model_requests": 0})
    print(f"C readback {run_id} SUCCEEDED; unchanged calls, Domain, and ledger")


if __name__ == "__main__":
    main()
