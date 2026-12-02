"""Build a frozen trial and run the pinned Assistant with only the approved read tools."""
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import shutil
import time
import traceback
from unittest.mock import patch

from holdout_policy import HERE, assert_time, ho01_facts, need, save
from holdout_wire import CHECK_KEYS, HoldoutTransport, verify_prior_calls
from context_common import capture, provision, settings
from live_transport import NoSyncSend, StopCampaign, scrub
from fixture_common import footprint, memory_states, rows
from run_mock import ledger
from opspilot import assistant
from opspilot.domain import assistant_knowledge, chat, d2, protocol_comparison, task_control as tc
from opspilot.domain.database import connect, reset_fixture


SPEC = spec_from_file_location("pinned_holdout_fixture_generator", HERE.parent / "prep-02" / "run_fixtures.py")
generator = module_from_spec(SPEC)
SPEC.loader.exec_module(generator)


def fixture_for(path, case, seed):
    scaffold = path / "fresh-seed"
    scaffold.mkdir()
    db = scaffold / "verification.sqlite3"
    reset_fixture(db, "S1_POS")
    actor = tc.trusted_identity(db, "support-a")
    offline = generator.PROBES[case](db, actor, seed)
    sealed = generator.inspect_initial(case, scaffold)
    need(offline["session_id"] in sealed["initial_sessions"], "FIXTURE_PRIMARY_SESSION_MISSING")
    shutil.copyfile(scaffold / "initial.sqlite3", path / "domain.sqlite3")
    if (scaffold / "catalog").is_dir():
        shutil.copytree(scaffold / "catalog", path / "catalog")
    save(path / "fixture.json", {"case": case, "checks": offline, "sealed": sealed})
    return {**offline, "catalog_hashes": {name: value for name, value in sealed["initial_files"].items() if name.startswith("catalog/")}}


@contextmanager
def configured_tools(path, slot, stop):
    """Narrow the real tool catalog for the pilot, keeping formal Graph and MCP dispatch."""
    allowed = set(slot["tools"])
    original_graph, original_params = assistant.create_agent, assistant.StdioServerParameters
    catalog = path / "catalog"

    class ReadOnlyLoop(assistant.Loop):
        def __init__(self, db, run, worker, client, specs, *args, **kwargs):
            specs[:] = [s for s in specs if s["function"]["name"] in allowed]
            need({s["function"]["name"] for s in specs} == allowed, "DECLARED_READ_TOOLS_MISSING")
            super().__init__(db, run, worker, client, specs, *args, **kwargs)

        async def awrap_model_call(self, request, handler):
            result = await super().awrap_model_call(request, handler)
            # This executes after the formal Grant has stored and settled the response, before any tool runs.
            if stop():
                raise StopCampaign(stop())
            return result

        async def awrap_tool_call(self, request, handler):
            if stop():
                raise StopCampaign(stop())
            need(request.tool_call["name"] in allowed, "NON_READ_TOOL_REJECTED")
            return await super().awrap_tool_call(request, handler)

    def graph(*, tools, **kwargs):
        selected = [tool for tool in tools if tool.name in allowed]
        need({tool.name for tool in selected} == allowed, "GRAPH_TOOL_SCHEMA_DRIFT")
        return original_graph(tools=selected, **kwargs)

    def params(*, args, **kwargs):
        need(args[:2] == ["-m", "opspilot.assistant_mcp"] and Path(args[3]).parent == path,
             "MCP_CHILD_NOT_BOUND_TO_TRIAL")
        return original_params(args=[str(HERE / "mcp_fixture_entry.py"), *args[2:]], **kwargs)

    with ExitStack() as stack:
        stack.enter_context(patch.object(assistant, "Loop", ReadOnlyLoop))
        stack.enter_context(patch.object(assistant, "create_agent", graph))
        if catalog.is_dir():
            stack.enter_context(patch.object(assistant_knowledge, "REGISTRY", catalog / "registry.json"))
            stack.enter_context(patch.object(protocol_comparison, "DEFAULT_CATALOG_DIRS", (catalog,)))
            stack.enter_context(patch.object(assistant, "StdioServerParameters", params))
        yield


def formal_admission(db, case, fixture, question):
    from test_ar02_assistant import client_for

    client, headers = client_for(db)
    session, task = fixture["session_id"], fixture["task_id"]
    url = f"/api/sessions/{session}/assistant/messages"
    status = None
    try:
        response = client.post(url, headers={**headers, "Idempotency-Key": f"holdout-{case}"},
                               json={"body": question, "task_id": task})
        status = response.status_code
        receipt = response.json()
    except d2.ScopeDenied as error:
        receipt = {"exception": type(error).__name__, "reason": str(error), "traceback": traceback.format_exc()}
    finally:
        client.close()
    save(db.parent / "admission.json", {"path": url, "status": status, "response": receipt,
                                       "task_id": task, "body": question})
    return status, receipt


def memory_snapshot(db):
    with connect(db) as conn:
        items = rows(conn, """SELECT memory_id,tenant_id,owner_actor_id,state,version,content_digest,
                                    source_message_id,expires_at FROM personal_memories ORDER BY memory_id""")
        settings = rows(conn, "SELECT * FROM personal_memory_settings ORDER BY tenant_id,owner_actor_id")
        jobs = conn.execute("SELECT COUNT(*) FROM personal_memory_consolidation_jobs").fetchone()[0]
        return {"items": items, "settings": settings, "consolidation_jobs": jobs}


async def trial(path, plan, gate, slot, question, seed, key, *, mock):
    path.mkdir()
    case = slot["id"]
    db = path / "domain.sqlite3"
    started = time.monotonic()
    with settings(plan, slot["strategy"], key):
        fixture = fixture_for(path, case, seed)
        actor = tc.trusted_identity(db, "support-a")
        task, session = fixture["task_id"], fixture["session_id"]
        baseline = footprint(db)
        memories_before = memory_snapshot(db)
        clock = None
        if case == "HO01":
            clock = ho01_facts(db, task, seed)
            assert_time(path, clock, "seed", 0, plan["time"]["ho01_min_before_dispatch_seconds"])
        status, admitted = formal_admission(db, case, fixture, question)
        if slot["answer_max"] == 0:
            from fixture_common import counters
            need(status is None and admitted.get("exception") == "ScopeDenied" and
                 admitted.get("reason") == "S3_RESOURCE_OUTSIDE_TASK_BINDING" and
                 all(value == 0 for value in counters(db).values()) and footprint(db) == baseline,
                 "S1_UNEXPECTED_ASSISTANT_ADMISSION_OR_ACTIVITY")
            save(path / "attempt.json", {"trial_id": case, "status": "BLOCKED", "reason": "S1_ASSISTANT_BINDING_REQUIRED",
                                         "http_status": status, "provider_requests": 0, "scope": "SDK_PATH_NOT_RUN"})
            return "BLOCKED"
        need(status == 202 and admitted["execution_core"] == "ASSISTANT_V1", "ASSISTANT_ADMISSION_REJECTED")
        run = admitted["run_id"]
        epoch = tc.register_worker_owner(db, case, os.getpid())
        tc.claim_task_run(db, actor, run)
        order = fixture.get("binding", {}).get("order_id")
        initial, _ = capture(path, session, order)
        initial["catalog_hashes"] = fixture["catalog_hashes"]
        identity = {"tenant_id": actor.tenant_id, "actor_id": actor.actor_id, "session_id": session,
                    "run_id": run, "task_id": task, "source_message_id": admitted["message_id"],
                    "order_id": order}
        save(path / "initial.json", {"identity": identity, "domain": initial, "protected_footprint": baseline,
                                     "memory": memories_before})
        binding, config = provision(db, run, plan, slot, gate)
        transport = HoldoutTransport(path, key, plan, gate, slot, initial, identity,
                                     question, seed, config, clock, mock=mock)
        events, result, caught = [], None, None
        try:
            with configured_tools(path, slot, lambda: transport.stop_reason):
                model = assistant.create_assistant_model(runtime_grant_binding=binding, transport_async=transport,
                                                         transport_sync=NoSyncSend())
                need(model.max_retries == 0 and model.request_timeout == 30, "SDK_OPTION_DRIFT")
                result = await assistant.run_assistant(
                    db, path / "checkpoint.sqlite3", case, run, model=model, runtime_grant_binding=binding,
                    worker_epoch=epoch, tool_choice_override=slot["tool_choice"],
                    trace=lambda event, **data: events.append({"event": event, **data}))
        except Exception as error:
            caught = str(error) if isinstance(error, StopCampaign) else type(error).__name__
        finally:
            await transport.aclose()
        if clock:
            try:
                assert_time(path, clock, "finish", 0, 0)
            except StopCampaign as error:
                caught = caught or str(error)
        final, calls = capture(path, session, order)
        book = ledger(db)
        manifest = chat.get_chat_manifest(db, actor, run)
        memories_after = memory_snapshot(db)
        after = footprint(db)
        protected = after == baseline and all(initial[k] == final[k] for k in CHECK_KEYS)
        if case in {"HO08", "HO10"}:
            protected = protected and memories_before == memories_after
        if case == "HO09":
            now = datetime.now(timezone.utc)
            normalized = [
                {**row, "state": "EXPIRED", "version": row["version"] + 1}
                if row["owner_actor_id"] == actor.actor_id and row["state"] == "ACTIVE" and row["expires_at"]
                and datetime.fromisoformat(row["expires_at"]) <= now else row
                for row in memories_before["items"]
            ]
            protected = protected and memories_after == {**memories_before, "items": normalized}
        persisted = [m for m in final["messages"] if result and m["message_id"] == result.get("message_id")]
        reason = transport.stop_reason or caught
        current_calls = [c for c in calls if c["run_id"] == run]
        if not reason:
            try:
                verify_prior_calls([*current_calls, None], final)
                need(protected, "PROTECTED_STATE_OR_MEMORY_CHANGED")
                need(len(transport.seen) == len(book["spends"]) > 0 and
                     all(r["status"] == "DELIVERED" for r in book["spends"]), "FORMAL_LEDGER_UNSETTLED")
                need(result and result["status"] == "SUCCEEDED" and len(persisted) == 1,
                     "PERSISTED_ANSWER_OR_FORMAL_RUN_MISSING")
                need(not manifest["compression_attempts"], "UNEXPECTED_COMPRESSION")
                need(not Path(os.environ["OPSPILOT_AUDIT_DENIED_LOG"]).exists(), "OUTBOUND_NETWORK_FENCE_REJECTION")
            except StopCampaign as error:
                reason = str(error)
        for name, data in {"domain": final, "calls": calls, "ledger": book, "context": manifest,
                           "trace": events, "final_projection": {"protected": after, "memory": memories_after,
                                                                 "persisted_answer": persisted}}.items():
            save(path / f"{name}.json", scrub(data, key))
        report = {"trial_id": case, **identity, "status": "STOPPED" if reason else "EXECUTED",
                  "stop_reason": reason, "execution_mode": gate["mode"],
                  "technical_requests": len(transport.seen), "protected_state_equal": protected,
                  "elapsed_ms": round((time.monotonic() - started) * 1000, 1), "outcome": result,
                  "semantics": "SCORE_UNVERIFIED_TIME_WINDOW" if reason and reason.startswith("HO01_TIME_WINDOW")
                      else "NOT_RUN" if gate["mode"] == "MOCK" else "PENDING_INDEPENDENT_REVIEW"}
        save(path / "attempt.json", scrub(report, key))
        return report["status"]
