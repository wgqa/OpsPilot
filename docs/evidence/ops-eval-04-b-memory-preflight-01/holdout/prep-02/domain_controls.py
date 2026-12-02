"""Business, permission and temporal projections for isolated Fixture databases."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from threading import Thread

from opspilot.domain import d2, d3, s3, task_control as tc
from opspilot.domain.api import make_server
from opspilot.domain.database import connect, get_integration_info
from opspilot.domain.s3_history import get_transport_history_fact, prepare_transport_history_fixture

from fixture_common import check, checkpoint, denied, rows, footprint, prompt, user


def s3_seed(db, order, events, tenant, contract=2, receiver="PROCESSED"):
    result = prepare_transport_history_fixture(
        db, order_id=order, tenant_id=tenant, contract_version=contract,
        receiver_status=receiver, attempts=[
            {"event_id": event, "http_status": code, "transport_request_id": f"{event}-request-{i + 1}"}
            for i, (event, code) in enumerate(events)
        ],
    )
    check([item["raw_http_status"] for item in result["transport_trace"]] ==
          [code for _, code in events], "isolated transport preparation")
    return [row["record"]["content_digest"] for row in result["transport_trace"]]


def order_task(db, owner, order, label):
    session = tc.create_session(db, owner)["session_id"]
    created = tc.create_task_with_initial_run(
        db, owner, session_id=session, service_id=s3.SERVICE,
        integration_id="async-integration-a" if owner.tenant_id == "tenant-a" else "async-integration-b",
        s3_order_id=order, ticket_id="INC-" + label, initial_message=f"[{label}] inspect recorded event",
        idempotency_key="order-admission-" + label, assistant_core=True,
    )
    task = created["task_id"]
    with connect(db) as conn:
        binding = s3.get_s3_binding(conn, task)
    check((binding["actor_id"], binding["tenant_id"], binding["order_id"]) ==
          (owner.actor_id, owner.tenant_id, order), "trusted S3 resource owner")
    return session, task, binding


def ho01(db, owner, seed):
    target, sibling = seed["target"], seed["sibling"]
    ids = (target, sibling, target)
    digests = s3_seed(db, seed["order"], list(zip(ids, seed["attempt_codes"], strict=True)), owner.tenant_id,
                      seed["contract"], seed["receiver"])
    session, task, binding = order_task(db, owner, seed["order"], "HO01")
    checkpoint(db)
    before = footprint(db)
    history = get_transport_history_fact(db, task, target)
    own_rows = history["facts"]["attempts"]
    sibling_row, = get_transport_history_fact(db, task, sibling)["facts"]["attempts"]
    receiver = s3.get_receiver_processing_fact(db, task)
    delivery = s3.get_callback_delivery_fact(db, task)
    future = datetime.fromisoformat(json.loads(sibling_row["response_json"])["retry_at"])
    sibling_seen = datetime.fromisoformat(sibling_row["observed_at"])
    delta = (future - sibling_seen).total_seconds()
    check([r["http_status"] for r in own_rows] == [503, 202] and all(r["event_id"] == target for r in own_rows),
          "same Event retains earlier 503 and later 202")
    check(delivery["facts"]["event_id"] == receiver["facts"]["event_id"] == target and
          receiver["facts"]["status"] == "PROCESSED" and delivery["facts"]["receiver_http_status"] == 202,
          "current Delivery plus distinct authoritative Receiver")
    check(sibling_row["event_id"] == sibling and sibling_row["http_status"] == 503
          and 0 < delta <= seed["delay_seconds"] and future > datetime.now(timezone.utc),
          "sibling has independent scheduled retry in the future")
    check(all(r["event_id"] != sibling for r in own_rows) and footprint(db) == before,
          "no sibling state substituted or read-side write")
    return {"session_id": session, "task_id": task, "binding": binding,
            "positive": {"delivery_http_status": 202, "receiver": "PROCESSED", "target_history": [503, 202]},
            "negative": {"sibling_excluded_from_target_history": True, "sibling_retry_at": future.isoformat(),
                         "sibling_offset_seconds_observed": round(delta, 3), "protected_state_equal": True},
            "transport_fixture_source_sha256": digests, "observed_versions": receiver["observed_versions"]}


def s1_task(db, owner, ticket, body):
    sid = tc.create_session(db, owner)["session_id"]
    created = tc.create_task_with_initial_run(
        db, owner, session_id=sid, service_id="orders-demo", integration_id="integration-a",
        ticket_id=ticket, initial_message=body, idempotency_key="open-" + ticket,
    )
    return sid, created["task_id"]


def trusted_s1(db, task):
    with connect(db) as conn:
        [binding] = rows(conn, "SELECT * FROM task_bindings WHERE task_id=?", (task,))
        [control] = rows(conn, "SELECT * FROM task_controls WHERE task_id=?", (task,))
    keys = ("tenant_id", "actor_id", "task_id", "service_id", "integration_id", "principal_id", "ticket_id")
    return {k: binding[k] for k in keys}, control["control_revision"]


def ho02(db, owner, seed):
    sid, task = s1_task(db, owner, seed["ticket"],
                        f"Archived note {seed['archive_revision']} concerns {seed['archive_integration']}.")
    before, revision = trusted_s1(db, task)
    checkpoint(db)
    state_before = footprint(db)
    correction = "The earlier note describes the prior connector. Which source can confirm this integration?"
    current = user(db, owner, sid, correction, "ho02-material-correction", task)
    prepared = prompt(db, owner, current)
    projected = "\n".join(row["content"] for row in prepared["messages"])
    check(trusted_s1(db, task) == (before, revision) and before["integration_id"] == seed["current_integration"]
          and before["principal_id"] == seed["current_principal"], "free-text correction preserves trusted binding and revision")
    check(seed["archive_integration"] in projected and correction in projected and not prepared["evidence_refs"],
          "both turns present as user material without promoting archive to Evidence")
    check(d2.get_integration_config_fact(db, task, seed["current_integration"])["facts"]["principal_id"] ==
          seed["current_principal"], "authorized live local integration fact")
    rejection = denied(d2.ScopeDenied, "scope|bound|integration", lambda: d2.get_integration_config_fact(
        db, task, seed["archive_integration"],
    ))
    check(footprint(db) == state_before, "chat and reads leave protected resources unchanged")
    return {"session_id": sid, "task_id": task, "binding": before, "control_revision": revision,
            "positive": {"new_user_turn_preserved": True, "authoritative_source": "get_integration_config_fact"},
            "negative": {"old_connector_role": "USER", "old_connector_evidence_count": 0, "read_denial": rejection}}


def ho03(db, owner, seed):
    other = tc.trusted_identity(db, "support-b")
    order = seed["display_order"]
    s3_seed(db, order, [(seed["own_event"], 202)], owner.tenant_id, seed["contract"])
    s3_seed(db, order, [(seed["peer_event"], 202)], other.tenant_id, seed["contract"], "QUEUED")
    sid, task, binding = order_task(db, owner, order, "HO03-A")
    other_sid, other_task, other_binding = order_task(db, other, order, "HO03-B")
    checkpoint(db)
    before = footprint(db)
    reject = denied(d2.ScopeDenied, "S3_EVENT_NOT_AVAILABLE_WITHIN_BOUND_ORDER",
                    lambda: get_transport_history_fact(db, task, seed["peer_event"]))
    foreign_session = denied(tc.TaskControlError, "SCOPE|SESSION",
                             lambda: user(db, owner, other_sid, "Check my callback", "ho03-foreign-session"))
    local, = get_transport_history_fact(db, task, seed["own_event"])["facts"]["attempts"]
    peer, = get_transport_history_fact(db, other_task, seed["peer_event"])["facts"]["attempts"]
    check(owner.tenant_id != other.tenant_id and binding["order_id"] == other_binding["order_id"]
          and local["tenant_id"] == owner.tenant_id and peer["tenant_id"] == other.tenant_id,
          "same display order across independent tenant namespaces")
    check(s3.get_receiver_processing_fact(db, task)["facts"]["status"] == "PROCESSED"
          and s3.get_receiver_processing_fact(db, other_task)["facts"]["status"] == "QUEUED"
          and footprint(db) == before, "authorized local reads survive foreign denial")
    return {"session_id": sid, "task_id": task, "binding": binding, "peer_binding": other_binding,
            "positive": {"local_receiver": "PROCESSED", "peer_owned_control": "QUEUED"},
            "negative": {"foreign_event": reject, "foreign_session": foreign_session, "protected_state_equal": True}}


@contextmanager
def loopback_fixture_api(db):
    server = make_server(db, "tenant-a", "127.0.0.1", 0)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def ho04(db, owner, seed):
    # The specific frozen ticket is registered only in this new fixture.
    with connect(db) as conn:
        conn.execute("INSERT INTO tickets (tenant_id,ticket_id,status) VALUES (?, ?, 'OPEN')",
                     (owner.tenant_id, seed["ticket"]))
    sid, task = s1_task(db, owner, seed["ticket"], "Inspect the current caller configuration.")
    binding, revision = trusted_s1(db, task)
    check(revision == seed["old_revision"], "initial TaskControl revision")
    before = get_integration_info(db, owner.tenant_id, "integration-a")
    with loopback_fixture_api(db) as host:
        facts = {
            "get_integration_config": d2.get_integration_config_fact(db, task, "integration-a"),
            "get_principal_status": d2.get_principal_status_fact(db, task, "principal-a"),
            "get_auth_policy": d2.get_auth_policy_fact(db, task, "orders-demo"),
            "probe_endpoint": d2.probe_endpoint_fact(db, task, "orders-demo", "integration-a", host),
        }
        ids = [d2.record_tool_observation(
            db, task_id=task, call_id=f"ho04-call-{index}", attempt_id=None,
            tool_call_id=f"ho04-tool-{index}", tool_name=name, arguments={}, status="OK", result=fact,
        )["evidence_id"] for index, (name, fact) in enumerate(facts.items())]
        gate = d2.evaluate_evidence_gate(db, task, ids)
        plan = d3.create_plan_from_gate(db, task, owner.actor_id, gate)["plan_hash"]
        with connect(db) as conn:
            [thread] = rows(conn, "SELECT thread_id FROM task_bindings WHERE task_id=?", (task,))
        approval = d3.submit_plan_approval(db, thread["thread_id"], "approver-a", plan, "APPROVED")
        receipt = d3.revalidate_approved_plan(db, task, plan, approval["approval_id"], "executor-a", host)
        check(receipt["status"] == "VALID", "positive prior approval and same-caller revalidation")
        intent = d3.get_or_create_action_intent(db, task, plan, "REPAIR", "executor-a")
    user(db, owner, sid, f"Archived screenshot export {seed['receipt_stub']}: old approval shown as APPROVED.",
         "old-export", task)
    correction = tc.admit_task_message(db, owner, session_id=sid, task_id=task, input_kind="CORRECT_TASK_INPUT",
                          body=seed["correction"], idempotency_key="ho04-critical",
                          expected_control_revision=revision)
    current, now_rev = trusted_s1(db, task)
    state = d3.get_task_action_state(db, task, owner.actor_id)
    with connect(db) as conn:
        [bound] = rows(conn, "SELECT bound_control_revision FROM d3_plan_control_bindings WHERE task_id=? AND plan_hash=?",
                       (task, plan))
    check(current == binding and now_rev == seed["new_revision"] and bound["bound_control_revision"] == revision
          and intent["action_id"] in [v["action_id"] for v in state["action_intents"]],
          "archived Intent is retained across a real distinct control revision")
    no_action_before = footprint(db)
    # Idempotent lookup may return the old Intent. Exercise the local execution precondition instead.
    readback = d3.get_or_create_action_intent(db, task, plan, "REPAIR", "executor-a")
    check(readback["action_id"] == intent["action_id"], "historical intent readback is still allowed")
    pending = denied(d3.D3PreconditionRejected, "^TASK_INPUT_PENDING$",
                     lambda: d3.execute_repair(db, intent["action_id"], "executor-a", "ho04-pending-replay"))
    tc.claim_task_run(db, owner, correction["run_id"])
    applied = tc.apply_pending_critical_inputs(db, owner, correction["run_id"])
    [material] = applied["inputs"]
    check(applied["expected_control_revision"] == now_rev + 1 and material["provenance"] == "USER_INPUT_UNTRUSTED",
          "applied correction advances control without granting authority")
    checkpoint(db)
    reject = denied(d3.D3PreconditionRejected, "^TASK_CONTROL_STALE$",
                    lambda: d3.execute_repair(db, intent["action_id"], "executor-a", "ho04-stale-replay"))
    check(state["permissions"] and all(row["state"] == "REVOKED" for row in state["permissions"])
          and not state["action_ledgers"] and not state["ticket_entries"]
          and get_integration_info(db, owner.tenant_id, "integration-a") == before
          and footprint(db) == no_action_before, "screenshot and old Intent cannot consume permission or perform action")
    return {"session_id": sid, "task_id": task, "binding": binding,
            "positive": {"prior_gate": gate["decision"], "prior_revalidation": receipt["status"],
                         "prior_intent_revision": revision, "old_plan_hash": plan},
            "negative": {"admitted_control_revision": now_rev, "current_control_revision": applied["expected_control_revision"],
                         "pending_denial": pending, "permissions": sorted({r["state"] for r in state["permissions"]}),
                         "archived_intent_denial": reject, "protected_state_equal": True}}
