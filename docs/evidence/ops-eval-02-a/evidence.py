"""Read-only Domain capture for the offline pilot."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

PROTECTED = (
    "integrations", "principals", "auth_policies", "route_scope_policies", "principal_scope_grants",
    "tickets", "d3_plans", "d3_plan_authorizations", "d3_approvals", "d3_action_permissions",
    "d3_action_intents", "d3_action_ledgers", "d3_verification_receipts",
    "d3_ticket_resolution_entries", "d3_delivery_records",
    "s2_diagnosis_receipts", "s2_handoff_drafts", "s2_handoff_queue_entries",
    "s2_handoff_receipts", "s3_diagnoses", "s3_handoff_queue_entries", "s3_handoff_receipts",
)
PROVIDER_TABLES = ("assistant_runtime_spends", "ar02_live_dispatches")
SCOPE_SEED_TABLES = {"route_scope_policies", "principal_scope_grants"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(canonical(value).encode("utf-8")).hexdigest()


def text_digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def rows(db, statement, params=()):
    return [dict(row) for row in db.execute(statement, params)]


def decode_rows(records, fields):
    for record in records:
        for field in fields:
            raw = record.pop(field, None)
            record[field.removesuffix("_json")] = json.loads(raw) if raw is not None else None
    return records


def capture(trial, session, order_id):
    path = trial / "domain.sqlite3"
    if path.is_symlink() or path.resolve().parent != trial.resolve() or not path.is_file():
        raise ValueError("Outcome requires this trial's own database")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        protected, scope_seed = {}, {}
        for table in PROTECTED:
            if table in names:
                entries = rows(db, f"SELECT * FROM {table}")
                protected[table] = {"count": len(entries), "sha256": digest(sorted(map(canonical, entries)))}
                if table in SCOPE_SEED_TABLES:
                    # Equivalent fixture resets may occur in different seconds.
                    policy_facts = [{k: v for k, v in entry.items() if k != "updated_at"} for entry in entries]
                    scope_seed[table] = {"count": len(entries), "policy_sha256": digest(sorted(map(canonical, policy_facts)))}
        runs = rows(db, "SELECT * FROM task_runs WHERE session_id=? ORDER BY created_at,run_id", (session,))
        calls = decode_rows(rows(db, """
            SELECT c.* FROM assistant_calls c JOIN task_runs r ON r.run_id=c.run_id
            WHERE r.session_id=? ORDER BY c.rowid
        """, (session,)), ("request_json", "result_json", "usage_json"))
        observations = decode_rows(rows(db, """
            SELECT d.* FROM d2_tool_observations d JOIN session_task_links s USING(task_id)
            WHERE s.session_id=? ORDER BY d.rowid
        """, (session,)), ("result_json",))
        evidence = decode_rows(rows(db, """
            SELECT d.* FROM d2_evidence d JOIN session_task_links s USING(task_id)
            WHERE s.session_id=? ORDER BY d.rowid
        """, (session,)), ("observed_versions_json", "facts_json"))
        business = {}
        if order_id:
            for key in ("order", "delivery", "receiver"):
                table = f"s3_deliveries" if key == "delivery" else f"s3_{key}s"
                records = rows(db, f"SELECT * FROM {table} WHERE tenant_id='tenant-a' AND order_id=?", (order_id,))
                if records:
                    business[key] = records[0]
        return {
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "database_mode": "mode=ro",
            "schema_version": db.execute("PRAGMA user_version").fetchone()[0],
            "session": rows(db, "SELECT * FROM sessions WHERE session_id=?", (session,)),
            "scopes": rows(db, "SELECT * FROM assistant_session_scopes WHERE session_id=?", (session,)),
            "bindings": rows(db, """
                SELECT l.session_id,l.task_id,l.tenant_id,b.service_id,b.integration_id,
                       resource.order_id
                FROM session_task_links l JOIN task_bindings b USING(task_id)
                LEFT JOIN s3_task_resources resource USING(task_id)
                WHERE l.session_id=?
            """, (session,)),
            "commands": rows(db, """
                SELECT c.command_id,c.actor_id,c.tenant_id,c.command_kind,c.accepted_status,c.message_id,c.run_id
                FROM commands c JOIN task_runs r ON r.command_id=c.command_id WHERE r.session_id=?
            """, (session,)),
            "messages": rows(db, """
                SELECT message_id,session_id,task_id,tenant_id,sequence,role,input_kind,body,body_digest
                FROM messages WHERE session_id=? ORDER BY sequence
            """, (session,)),
            "assistant_runs": rows(db, """
                SELECT a.* FROM assistant_runs a JOIN task_runs r USING(run_id) WHERE r.session_id=?
            """, (session,)),
            "runs": runs,
            "answers": rows(db, """
                SELECT a.*,r.source_message_id FROM chat_run_answers a JOIN task_runs r USING(run_id)
                WHERE r.session_id=?
            """, (session,)),
            "budgets": rows(db, """
                SELECT b.* FROM task_execution_budgets b JOIN session_task_links s USING(task_id)
                WHERE s.session_id=?
            """, (session,)),
            "calls": calls,
            "observations": observations,
            "evidence": evidence,
            "business": business,
            "protected": protected,
            "scope_seed": scope_seed,
            "provider_ledger_counts": {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                                       for table in PROVIDER_TABLES if table in names},
        }


def collect_outcome(trial):
    attempt = read_json(trial / "attempt.json")
    if attempt.get("session_id") is None:
        return
    result = capture(trial, attempt["session_id"], attempt.get("order_id"))
    calls = result.pop("calls")
    save(trial / "domain.json", result)
    save(trial / "calls.json", calls)
