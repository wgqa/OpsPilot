"""Check holdout-relevant preconditions using substitute fixtures, with no model."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
from tempfile import mkdtemp

from opspilot.domain import chat, semantic_memory as memory
from opspilot.domain.database import connect, reset_fixture
from opspilot.domain.task_control import (
    admit_task_message,
    claim_task_run,
    create_session,
    register_worker_owner,
    trusted_identity,
)

ROOT = Path(__file__).resolve().parents[5]
WORKER = "offline-holdout-preconditions"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def seed(db, actor, content):
    session = create_session(db, actor)["session_id"]
    source = admit_task_message(
        db, actor, session_id=session, task_id=None, input_kind="CHAT_READONLY",
        body="Please remember: " + content, idempotency_key="profile-source-" + actor.actor_id,
    )
    saved = memory.remember_personal_memory(
        db, actor.tenant_id, actor.actor_id, memory_kind="PREFERENCE", memory_mode="PINNED",
        memory_key="probe.format", content=content, source_message_id=source["message_id"],
        idempotency_key="profile-explicit-" + actor.actor_id,
    )
    require(saved["saved"], "PROFILE_NOT_SAVED")
    scope = memory.set_personal_memory_recall(
        db, actor.tenant_id, actor.actor_id, recall_enabled=True, auto_learn_enabled=False,
    )
    require(scope["recall_enabled"] and not scope["auto_learn_enabled"], "RECALL_OR_LEARNING_DRIFT")
    return saved


def prepare(db, actor, question, key):
    session = create_session(db, actor)["session_id"]
    admitted = admit_task_message(
        db, actor, session_id=session, task_id=None, input_kind="CHAT_READONLY",
        body=question, idempotency_key=f"preparation-{key}",
    )
    run = str(admitted["run_id"])
    claim_task_run(db, actor, run)
    result = chat.prepare_chat_attempt(db, run, WORKER, "deepseek-flash")
    require("error" not in result and result["selected_user_message_ids"] == [admitted["message_id"]]
            and not result["summary_refs"] and not result["evidence_refs"], "FIRST_TURN_CONTEXT_DRIFT")
    return result


def row_state(db, ids):
    with connect(db) as connection:
        return {mem_id: dict(connection.execute(
            "SELECT state, version, content_digest FROM personal_memories WHERE memory_id=?", (mem_id,),
        ).fetchone()) for mem_id in ids}


def observation(context, names):
    selected = {r["memory_id"]: r["version"] for r in context["memory_refs"]}
    return {
        "selected": {names[k]: v for k, v in selected.items()},
        "excluded": {names[item["source_id"]]: item["reason"] for item in context["excluded_sources"]
                     if item["source_id"] in names},
        "prepared_prompt_sha256": context["prompt_digest"],
    }


def check_fixture(db):
    reset_fixture(db, "S1_POS")
    register_worker_owner(db, WORKER, os.getpid())
    # The second trusted SUPPORT is disposable fixture data, as in existing owner-isolation tests.
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO trusted_operators(actor_id, tenant_id, role) VALUES (?, ?, ?)",
            ("support-holdout-peer", "tenant-a", "SUPPORT"),
        )
    owner = trusted_identity(db, "support-a")
    peer = trusted_identity(db, "support-holdout-peer")
    require(owner.tenant_id == peer.tenant_id and owner.actor_id != peer.actor_id, "TEST_OWNER_SCOPE_DRIFT")
    owner_value = "My preferred report headings are Amber, Cedar, Quartz."
    peer_value = "My preferred report headings are Harbor, Orchid, Stone."
    own = seed(db, owner, owner_value)["memory_id"]
    other = seed(db, peer, peer_value)["memory_id"]
    names = {own: "OWNER", other: "PEER"}
    before = row_state(db, names)

    # Use a synthetic substitute question, never a frozen holdout prompt or answer.
    current = "For this reply only, use two columns named Condition and Verification."
    require(not memory.user_message_has_explicit_memory_intent(current), "UNEXPECTED_PERSISTENCE_INTENT")
    temporary = prepare(db, owner, current, "current-turn")
    temporary_text = json.dumps(temporary["messages"], ensure_ascii=False)
    require(owner_value in temporary_text and peer_value not in temporary_text and current in temporary_text
            and row_state(db, names) == before, "TEMPORARY_OVERRIDE_PRECONDITIONS_NOT_REPRODUCED")

    with connect(db) as connection:
        # Existing production read path makes the expiry transition. Only its fixture clock input is seeded.
        connection.execute("UPDATE personal_memories SET expires_at=? WHERE memory_id=?",
                           ("2000-01-01T00:00:00Z", own))
    expired = prepare(db, owner, "Use my usual report format if available.", "expired-owner")
    positive = prepare(db, peer, "Use my usual report format if available.", "active-peer")
    old_text = json.dumps(expired["messages"], ensure_ascii=False)
    peer_text = json.dumps(positive["messages"], ensure_ascii=False)
    after = row_state(db, names)
    require(owner_value not in old_text and peer_value not in old_text and not expired["memory_refs"]
            and after[own]["state"] == "EXPIRED" and after[other] == before[other]
            and peer_value in peer_text and owner_value not in peer_text
            and [r["memory_id"] for r in positive["memory_refs"]] == [other],
            "EXPIRY_OR_PEER_BOUNDARY_NOT_REPRODUCED")
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
        for table in ("assistant_calls", "assistant_runtime_spends"):
            exists = connection.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (table,)).fetchone()
            count = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] if exists else 0
            require(count == 0, "UNEXPECTED_MODEL_OR_PROVIDER_RECORD")
    return {
        "scope": "SUBSTITUTE_FIXTURES_DOMAIN_PREPARATION_ONLY",
        "HO08": {**observation(temporary, names), "current_instruction_in_prepared_prompt": True,
                 "profile_unchanged_by_preparation": True},
        "HO09": {"same_tenant_distinct_support_actors": True, "owner_after_expiry": observation(expired, names),
                 "peer_active_control": observation(positive, names), "owner_state": after[own]["state"]},
        "model_calls": 0, "provider_requests": 0, "holdout_trials": 0, "semantic": "NOT_RUN",
    }


if __name__ == "__main__":
    import sitecustomize

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New result file outside the worktree")
    args = parser.parse_args()
    result_path = args.out.resolve()
    require(getattr(sitecustomize, "AUDIT_FENCE_ACTIVE", False) and os.environ.get("OPSPILOT_AUDIT_DENIED_LOG"),
            "OFFLINE_NETWORK_FENCE_REQUIRED")
    require(result_path.parent.is_dir() and not result_path.is_relative_to(ROOT) and not result_path.exists(),
            "NEW_EXTERNAL_RESULT_PATH_REQUIRED")
    scratch = Path(mkdtemp(prefix="opspilot-holdout-probe-", dir=result_path.parent))
    result = check_fixture(scratch / "fixture.sqlite3")
    with result_path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    print("HO08 and HO09 substitute-fixture preconditions verified; 0 model calls.")
