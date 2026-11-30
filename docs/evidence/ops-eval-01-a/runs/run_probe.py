"""Capture source-independent SQLite counts around existing pytest probes."""
import json
import os
from pathlib import Path
import sqlite3
import sys

import pytest
import sitecustomize


TRACKED = (
    "task_bindings", "task_runs", "chat_run_answers", "d2_evidence", "d2_tool_observations",
    "assistant_runtime_spends", "s3_diagnoses", "d3_plans", "d3_approvals",
    "d3_action_intents", "d3_action_ledgers", "s3_handoff_receipts",
    "s3_deliveries", "s3_receivers", "principal_scope_grants",
)


def snapshot(db):
    if not db:
        return None
    with sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True) as c:
        names = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        return {
            "user_version": c.execute("PRAGMA user_version").fetchone()[0],
            "counts": {name: c.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                       for name in TRACKED if name in names},
            "run_status": [list(row) for row in c.execute(
                "SELECT kind, status, COUNT(*) FROM task_runs GROUP BY kind, status"
            )],
        }


class Capture:
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        db = item.funcargs.get("demo_db")
        if db is not None:
            assert Path(db).resolve().is_relative_to(
                Path(os.environ["OPSPILOT_AUDIT_TEST_BASE"]).resolve()
            ), "only the disposable test database may be opened"
        before = snapshot(db)
        outcome = yield
        record = {
            "node_id": item.nodeid,
            "passed": outcome.excinfo is None,
            "before_test_setup_inside_test": before,
            "after": snapshot(db),
        }
        with open(os.environ["OPSPILOT_AUDIT_OUTCOME"], "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    assert sitecustomize.AUDIT_FENCE_ACTIVE
    raise SystemExit(pytest.main(sys.argv[1:], plugins=[Capture()]))
