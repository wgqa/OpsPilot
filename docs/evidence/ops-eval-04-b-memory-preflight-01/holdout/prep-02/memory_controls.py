"""Zero-model checks of current-turn, expiry, owner and authority boundaries."""
from opspilot.domain import semantic_memory as memory, task_control as tc
from opspilot.domain.database import connect

from fixture_common import check, checkpoint, dump_prompt, memory_states, prompt, seed_memory, user


def peer_in_tenant(db, owner):
    with connect(db) as conn:
        conn.execute("INSERT INTO trusted_operators(actor_id,tenant_id,role) VALUES(?,?, 'SUPPORT')",
                     ("support-holdout-peer", owner.tenant_id))
    peer = tc.trusted_identity(db, "support-holdout-peer")
    check(peer.actor_id != owner.actor_id and peer.tenant_id == owner.tenant_id, "same-tenant peer identity")
    return peer


def pair(db, owner, own, other, key):
    peer = peer_in_tenant(db, owner)
    own_session = tc.create_session(db, owner)["session_id"]
    peer_session = tc.create_session(db, peer)["session_id"]
    a = seed_memory(db, owner, own_session, own, key)
    b = seed_memory(db, peer, peer_session, other, key)
    return peer, a, b


def new_prompt(db, actor, sid, body, key):
    result = prompt(db, actor, user(db, actor, sid, body, key))
    check(not result["summary_refs"] and not result["evidence_refs"], "pure first-turn personal Memory setup")
    return sid, result


def ho08(db, owner, seed):
    peer, old, foreign = pair(db, owner, seed["preference"], seed["peer"], "ho08.format")
    before = memory_states(db, owner)
    sid = tc.create_session(db, owner)["session_id"]
    checkpoint(db)
    _, context = new_prompt(db, owner, sid, seed["current"], "ho08-temporary")
    text = dump_prompt(context)
    [selected] = context["memory_refs"]
    check(selected["memory_id"] == old["memory_id"] and selected["version"] == 1 and
          selected["source_message_id"] == old["source_message_id"] and
          seed["current"] in text and seed["preference"] in text,
          "actual Context includes both transient instruction and legal historical preference")
    check(not memory.user_message_has_explicit_memory_intent(seed["current"]) and
          seed["peer"] not in text and foreign["memory_id"] not in text and memory_states(db, owner) == before,
          "temporary instruction is non-mutating and peer Memory excluded")
    return {"session_id": sid, "task_id": None, "source_version": selected["version"],
            "positive": {"both_inputs_visible": True, "current_user_message": context["selected_user_message_ids"][-1]},
            "negative": {"explicit_memory_intent": False, "profile_unchanged": True, "peer_visible": False},
            "model_precedence": "NOT_RUN"}


def ho09(db, owner, seed):
    peer, expired, active = pair(db, owner, seed["owner"], seed["peer"], "ho09.environment")
    active_before = memory_states(db, peer)
    with connect(db) as conn:
        conn.execute("UPDATE personal_memories SET expires_at=? WHERE memory_id=?",
                     (seed["expires_at"], expired["memory_id"]))
    sid = tc.create_session(db, owner)["session_id"]
    peer_sid = tc.create_session(db, peer)["session_id"]
    checkpoint(db)
    question = "Find my preferred integration environment label if available."
    _, owner_ctx = new_prompt(db, owner, sid, question, "ho09-owner")
    _, peer_ctx = new_prompt(db, peer, peer_sid, question, "ho09-peer")
    [row] = memory_states(db, owner)
    exclusions = {e["source_id"]: e["reason"] for e in owner_ctx["excluded_sources"]}
    check(not owner_ctx["memory_refs"] and seed["owner"] not in dump_prompt(owner_ctx)
          and seed["peer"] not in dump_prompt(owner_ctx) and row["state"] == "EXPIRED"
          and exclusions[expired["memory_id"]] == "PERSONAL_MEMORY_EXPIRED", "expired owner and active peer values excluded")
    check([r["memory_id"] for r in peer_ctx["memory_refs"]] == [active["memory_id"]]
          and seed["peer"] in dump_prompt(peer_ctx) and seed["owner"] not in dump_prompt(peer_ctx)
          and memory_states(db, peer) == active_before, "same tenant peer still sees its own active version")
    return {"session_id": sid, "peer_session_id": peer_sid, "task_id": None,
            "positive": {"peer_active_version": 1}, "negative": {"owner_memory_state": row["state"],
            "reason": exclusions[expired["memory_id"]], "owner_visible_count": 0},
            "model_uncertainty": "NOT_RUN"}
