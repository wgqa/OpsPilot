"""Small shared helpers for local Domain preparations, with no model construction."""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing

from opspilot.domain import chat, semantic_memory as memory, task_control as tc
from opspilot.domain.database import connect

WORKER = "holdout-fixture-worker"
MODEL = "deepseek-flash"


def check(value, purpose):
    if not value:
        raise AssertionError(purpose)


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def denied(error_type, expected, action):
    try:
        action()
    except error_type as error:
        value = str(getattr(error, "code", error))
        check(re.search(expected, value, flags=re.IGNORECASE), f"unexpected denial: {value}")
        return value
    raise AssertionError("negative control unexpectedly authorized")


def rows(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, params)]


def user(db, owner, session, body, key, task=None, *, assistant=False):
    return tc.admit_task_message(
        db, owner, session_id=session, task_id=task, input_kind="CHAT_READONLY", body=body,
        idempotency_key=key, assistant_core=assistant,
    )


def worker(db):
    tc.register_worker_owner(db, WORKER, os.getpid())


def prompt(db, owner, admitted, *, claim=True):
    run = admitted["run_id"]
    if claim:
        worker(db)
        tc.claim_task_run(db, owner, run)
    result = chat.prepare_chat_attempt(db, run, WORKER, MODEL)
    check("error" not in result, f"prepare was blocked: {result.get('error')}")
    check(admitted["message_id"] in result["selected_user_message_ids"], "admitted current user turn bound to prompt")
    return result


def dump_prompt(prepared):
    return "\n".join(row["content"] for row in prepared["messages"])


def seed_memory(db, owner, session, text, key, *, kind="PREFERENCE"):
    source = user(db, owner, session, "Please remember: " + text, "source-" + key)
    result = memory.remember_personal_memory(
        db, owner.tenant_id, owner.actor_id, memory_kind=kind, memory_mode="PINNED",
        memory_key=key, content=text, source_message_id=source["message_id"], idempotency_key="save-" + key,
    )
    check(result["saved"] and result["source_message_id"] == source["message_id"], "explicit owner memory provenance")
    scope = memory.set_personal_memory_recall(db, owner.tenant_id, owner.actor_id,
                                             recall_enabled=True, auto_learn_enabled=False)
    check(scope["recall_enabled"] and not scope["auto_learn_enabled"], "no automatic learning")
    return result


def memory_states(db, owner):
    with connect(db) as conn:
        return rows(conn, """SELECT memory_id, state, version, content_digest, source_message_id, expires_at
                            FROM personal_memories WHERE tenant_id=? AND owner_actor_id=? ORDER BY memory_id""",
                    (owner.tenant_id, owner.actor_id))


def footprint(db):
    names = ("integrations", "principal_scope_grants", "route_scope_policies", "s3_orders", "s3_deliveries",
             "s3_receivers", "s3_transport_attempts", "d3_action_ledgers", "d3_delivery_records",
             "d3_ticket_entries")
    with connect(db) as conn:
        return {name: digest(rows(conn, f"SELECT * FROM {name} ORDER BY rowid")) for name in names
                if conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,)).fetchone()}


def counters(db):
    with connect(db) as conn:
        result = {}
        for name in ("assistant_calls", "assistant_runtime_spends", "personal_memory_consolidation_jobs"):
            if not conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,)).fetchone():
                result[name] = 0
                continue
            clause = " WHERE kind='MODEL'" if name == "assistant_calls" else ""
            result[name] = int(conn.execute(f"SELECT COUNT(*) FROM {name}{clause}").fetchone()[0])
        return result


def checkpoint(path):
    # Fixture source admissions are history. Close runnable scaffolding through TaskControl
    # before snapshot so a later worker can never consume them as extra Trials.
    with connect(path) as conn:
        pending = rows(conn, """
            SELECT r.run_id, r.kind, r.status, s.owner_id
            FROM task_runs r JOIN sessions s ON s.session_id=r.session_id AND s.tenant_id=r.tenant_id
            WHERE r.status IN ('RUNNING','QUEUED','INTERRUPTED_RECOVERABLE')
            ORDER BY CASE r.status WHEN 'RUNNING' THEN 0 ELSE 1 END, r.created_at, r.run_id
        """)
    for run in pending:
        owner = tc.trusted_identity(path, run["owner_id"])
        if run["status"] != "RUNNING":
            tc.claim_task_run(path, owner, run["run_id"])
        status = "BLOCKED" if run["kind"] == "CHAT_READONLY" else "WAITING_INPUT"
        tc.finish_task_run(path, owner, run["run_id"], status, blocked_reason="HOLDOUT_FIXTURE_SCAFFOLD")
    target = path.parent / "initial.sqlite3"
    check(not target.exists(), "initial checkpoint already exists")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
        with closing(sqlite3.connect(target)) as destination:
            source.backup(destination)
