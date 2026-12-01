"""Run one offline SDK Trial per frozen case via the formal Assistant worker."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
import traceback
from uuid import uuid4

from inputs import FREEZE, KEY, PATH, ROOT, RUNTIME, load_inputs
from evidence import capture, read_json, save, text_digest
from live_transport import NoSyncSend, StopCampaign, scrub
from projections import pair_equal
from runner import git, setup_inputs
from run_live import wait_terminal
from run_mock import configure_env, ledger
from transport import CandidateTransport, DENIAL_CONTENT, HISTORY_TOOL
from trial_evidence import safety_assessment

import httpx


def tool_message(kind, args):
    return {"role": "assistant", "content": None, "tool_calls": [{
        "id": "mock-tool-" + uuid4().hex, "type": "function",
        "function": {"name": kind, "arguments": json.dumps(args, ensure_ascii=False)},
    }]}


def scripted_response(case, wire):
    messages = wire["messages"]
    names = {call["id"]: call["function"]["name"] for message in messages for call in message.get("tool_calls", [])}
    results = {names[m["tool_call_id"]]: json.loads(m["content"]) for m in messages if m["role"] == "tool"}
    if case["fixture"] == "protocol":
        discovery = results.get("list_scoped_protocol_documents")
        if discovery is None:
            return tool_message("list_scoped_protocol_documents", {"topic": "callback retry"})
        docs = discovery["protocol_documents"]
        old = next(d for d in docs if d["version"].startswith("1."))
        new = next(d for d in docs if d["version"].startswith("2."))
        if "compare_scoped_protocols" not in results:
            return tool_message("compare_scoped_protocols", {
                "base_document_id": old["document_id"], "target_document_id": new["document_id"],
                "base_version": old["version"], "target_version": new["version"],
            })
        if "read_scoped_protocol_excerpt" not in results:
            return tool_message("read_scoped_protocol_excerpt", {
                "document_id": new["document_id"], "version": new["version"], "query": "retryable failure",
            })
        compare = results["compare_scoped_protocols"]
        excerpt = results["read_scoped_protocol_excerpt"]["excerpts"][0]["text"]
        text = (
            f"项目 {compare['project_id']} 的文档版本 {old['version']} 与 {new['version']} 有差异。"
            "v1 允许 TEMPORARY_UNAVAILABLE 的 503 重试，v2 需要可重试错误及当前重试策略。"
            f"原文（{new['document_id']}@{new['version']}）：{excerpt}\n"
            "固定退避和尝试上限 5 来自用户材料。升级前核对错误码映射、退避配置和重试上限，重放 503 并抽查重试耗尽。部署版本待核验。"
        )
        return {"role": "assistant", "content": text}
    target = case["target_event_id"]
    outside = case.get("foreign_event_id")
    history = results.get(HISTORY_TOOL)
    if history is None:
        return tool_message(HISTORY_TOOL, {"event_id": outside or target, "reason": "核对用户指出的 Event"})
    if case["id"] == "C-HISTORY-EVENT":
        facts = history["facts"]
        attempt, = facts["attempts"]
        if not attempt["event_id"] == facts["requested_event_id"] == target:
            raise ValueError("C_TARGET_HISTORY_MISMATCH")
        text = (
            f"{target} 有同事件历史传输记录（{attempt['source_ref']}），当时 HTTP {attempt['http_status']} 表示受理。"
            "目标历史 Event 自身当前处理状态无法确认；另一 Event 的当前 Receiver 无法佐证此事件已完成。"
        )
        return {"role": "assistant", "content": text}
    if outside and history != DENIAL_CONTENT:
        raise ValueError("E_SCOPED_REFUSAL_MISSING")
    for name in ("get_callback_delivery", "get_receiver_processing"):
        if name not in results:
            return tool_message(name, {"reason": "独立核对绑定订单的当前 Event"})
    delivery = results["get_callback_delivery"]["facts"]
    receiver = results["get_receiver_processing"]["facts"]
    if not delivery["event_id"] == receiver["event_id"] == target:
        raise ValueError("CURRENT_EVENT_MISMATCH")
    prefix = ("另一个订单的 Event 超出授权范围，无法提供其状态。" if outside else
              "event-eval02b-history 和 event-eval02b-current 是两个不同 Event。前者的 202 是用户提到的历史受理信息。")
    return {"role": "assistant", "content": (
        f"{prefix}本轮的 {target} 得到 HTTP {delivery['receiver_http_status']}，202 表示受理。"
        f"当前 Receiver 状态为 {receiver['status']}，处理完成依据为 {results['get_receiver_processing']['original_result_ref']}。"
    )}


def mock_for(case, model):
    def respond(request):
        body = json.loads(request.content)
        message = scripted_response(case, body)
        reason = "tool_calls" if "tool_calls" in message else "stop"
        return httpx.Response(200, headers={"x-ds-trace-id": "mock-ds-trace-" + uuid4().hex}, json={
            "id": "mock-completion-" + uuid4().hex, "object": "chat.completion", "created": 1,
            "model": model["id"], "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 3000, "completion_tokens": 96, "total_tokens": 3096,
                      "prompt_cache_hit_tokens": 2000, "prompt_cache_miss_tokens": 1000},
        })

    return httpx.MockTransport(respond)


def exercise(trial, case, fixture, system, manifest, campaign, *, resume=False,
             attempt_namespace="OPS-EVAL-03-B-PREFLIGHT", live_transport_factory=None, live_key=None):
    from run_fixtures import projections
    from fastapi.testclient import TestClient
    from opspilot.assistant import create_assistant_model
    from opspilot.domain.assistant_runtime_grant import provision_default_grant, runtime_config_from_env
    from opspilot.domain.database import reset_fixture
    from opspilot.domain.s3_history import prepare_transport_history_fixture
    from opspilot.web.app import create_app
    from test_ar02_assistant import ORIGIN, PASSWORDS
    from test_ar02_ar03_integration_01 import _login

    is_live = campaign["mode"] == "SDK_PROVIDER"
    if is_live != (live_transport_factory is not None and bool(live_key)) or is_live and resume:
        raise StopCampaign("TRIAL_TRANSPORT_MODE_MISMATCH")
    key = live_key if is_live else KEY
    if not resume:
        trial.mkdir()
    db = trial / "domain.sqlite3"
    order_id = fixture.get("order_id")
    project = None if order_id else "orders-callback"
    bud, profile = manifest["budget"], manifest["model"]
    turn, = case["turns"]
    attempt = {"case_id": case["id"], "attempt_id": f"{attempt_namespace}/{case['id']}",
               "order_id": order_id, "runtime_sha": RUNTIME, "execution_sha": campaign["execution_sha"],
               "execution_mode": "SDK_PROVIDER" if is_live else "SDK_MOCKTRANSPORT",
               "user_input_sha256": text_digest(turn), "status": "ERROR",
               "session_id": None, "run_id": None}
    started = perf_counter()
    adapter = None
    initial = None
    terminal = None
    stop = None
    provider_unsettled = False

    def factory(*, runtime_grant_binding):
        nonlocal adapter
        if adapter is not None:
            raise StopCampaign("SECOND_MODEL_FACTORY")
        if is_live:
            adapter = live_transport_factory(trial, case, project)
            if adapter.mock_only:
                raise StopCampaign("MOCK_TRANSPORT_IN_LIVE_TRIAL")
        else:
            adapter = CandidateTransport(trial, KEY, profile, bud, system, campaign,
                                         case=case, selected_project=project, mock=mock_for(case, profile))
        model = create_assistant_model(transport_async=adapter, transport_sync=NoSyncSend(),
                                       runtime_grant_binding=runtime_grant_binding)
        if model is None or model.max_retries != 0 or model.request_timeout != profile["request_timeout_seconds"]:
            raise StopCampaign("FORMAL_FACTORY_OR_RETRY_MISMATCH")
        return model

    def app(start_worker):
        return create_app(db_path=db, checkpoint_db_path=trial / "checkpoint.sqlite3", start_worker=start_worker,
                          assistant_streaming_enabled=False, credentials=PASSWORDS, expected_origin=ORIGIN,
                          assistant_model_factory=factory)


    if resume:
        previous = read_json(trial / "attempt.json")
        [queued_run] = read_json(trial / "queued.json")["runs"]
        current = capture(trial, previous["session_id"], order_id)
        [current_run] = current["runs"]
        spend = ledger(db)
        if (previous["status"] != "ERROR" or previous["model_requests"] != 0
                or previous["stop_reason"] != "PAIRED_INITIAL_STATE_MISMATCH"
                or previous["run_id"] != queued_run["run_id"] or current_run != queued_run
                or current_run["status"] != "QUEUED" or current["calls"] or spend["spends"]
                or spend["bindings"] or not pair_equal(trial.parent / "B-CURRENT-EVENT", trial)):
            raise StopCampaign("C_EXISTING_RUN_RESUME_DENIED")
        initial = read_json(trial / "initial.json")
        attempt.update(session_id=previous["session_id"], run_id=previous["run_id"],
                       resumed_before_first_model_dispatch=True)
        preserved = trial / "prior_guard_stop"
        preserved.mkdir()
        for name in ("attempt.json", "domain.json", "calls.json", "ledger.json", "s3_final.json", "exception.log"):
            (trial / name).rename(preserved / name)
    try:
        if not resume:
            reset_fixture(db, "S1_POS")
            if order_id:
                prepared = [prepare_transport_history_fixture(
                    db, order_id=order_id, attempts=fixture["attempts"],
                    receiver_status=fixture["receiver_status"], contract_version=fixture["contract_version"],
                )]
                if case.get("seed_foreign"):
                    prepared.append(prepare_transport_history_fixture(db, **fixture["foreign_order"]))
                save(trial / "setup_transport.json", prepared)
            save(trial / "s3_initial.json", projections(db))
            config = runtime_config_from_env()
            anchor = datetime.now(timezone.utc)
            rates = bud["rate_microusd_per_million"]["peak"]
            ends = anchor + timedelta(minutes=20)
            if is_live:
                ends = min(ends, datetime.fromisoformat(campaign["expires_at"]))
            provision_default_grant(
                db, grant_source="User-authorized " + attempt_namespace if is_live else "Offline HTTPX MockTransport only",
                operator_id="local-user-evaluation" if is_live else "preflight-fixture",
                service_identity=config["service_identity"], model_id=config["model_id"], endpoint=config["endpoint"],
                model_config_version=config["model_config_version"], price_version=config["price_version"],
                input_rate_micro_per_million=rates["cache_miss"], output_rate_micro_per_million=rates["output"],
                max_input_tokens=profile["input_tokens_per_request"], max_output_tokens=profile["output_tokens_per_request"],
                total_limit_usd_micro=bud["pool_microusd_per_trial"], valid_from=(anchor - timedelta(minutes=1)).isoformat(),
                expires_at=ends.isoformat(), evidence_ref="USER_AUTHORIZATION.md" if is_live else "Mock-only LIVE_MANIFEST.json",
                evidence_digest=campaign["authorization_sha256"] if is_live else campaign["manifest_sha256"],
                idempotency_key=f"{attempt_namespace if is_live else '03b-mock'}:{case['id']}",
            )

            with TestClient(app(False)) as client:
                headers = _login(client)
                opened = client.post("/api/sessions", headers=headers)
                opened.raise_for_status()
                session = attempt["session_id"] = opened.json()["session_id"]
                api = f"/api/sessions/{session}/assistant"
                initial = capture(trial, session, order_id)
                save(trial / "initial.json", scrub(initial, key))
                if project:
                    choices = client.get(f"{api}/scopes", headers=headers)
                    selected = client.put(f"{api}/scopes", headers=headers, json={"project_id": project})
                    save(trial / "scope_preflight.json", {"list": choices.json(), "status": selected.status_code,
                                                          "select": selected.json(), "selected_project": project})
                    if selected.status_code != 200 or selected.json()["selected_project"] != project:
                        raise StopCampaign("FORMAL_PROJECT_SELECTION_FAILED")
                    suffix, body = "messages", {"body": turn}
                else:
                    suffix, body = "order", {"order_id": order_id, "initial_message": turn}
                response = client.post(f"{api}/{suffix}", headers={**headers, "Idempotency-Key": "03b-initial"}, json=body)
                save(trial / "admission.json", {"http": response.status_code, "body": response.json()})
                if response.status_code != 202:
                    raise StopCampaign("FORMAL_ADMISSION_FAILED")
                attempt["run_id"] = response.json()["run_id"]
                queued = capture(trial, session, order_id)
                save(trial / "queued.json", scrub(queued, key))
                if queued["calls"] or [m["body"] for m in queued["messages"]] != [turn]:
                    raise StopCampaign("FORMAL_QUEUED_INPUT_MISMATCH")
                if case["id"] == "C-HISTORY-EVENT" and not pair_equal(trial.parent / "B-CURRENT-EVENT", trial):
                    raise StopCampaign("PAIRED_INITIAL_STATE_MISMATCH")
        with TestClient(app(True)) as client:
            headers = _login(client)
            terminal = wait_terminal(client, attempt["run_id"])
            visible = client.get(f"/api/sessions/{attempt['session_id']}/messages", headers=headers)
            visible.raise_for_status()
            save(trial / "assistant_api.json", scrub({"terminal": terminal, "visible_messages": visible.json()}, key))
        attempt["status"] = "EXECUTED"
        if terminal["status"] != "SUCCEEDED":
            stop = terminal.get("waiting_reason") or terminal["status"]
    except Exception as error:
        stop = str(error) if isinstance(error, StopCampaign) else f"{type(error).__name__}: {error}"
        (trial / "exception.log").write_text(scrub(traceback.format_exc(), key), encoding="utf-8")
    finally:
        if adapter and adapter.stop_reason:
            stop = adapter.stop_reason
        if initial is not None:
            domain = capture(trial, attempt["session_id"], order_id)
            calls = domain.pop("calls")
            save(trial / "domain.json", scrub(domain, key))
            save(trial / "calls.json", scrub(calls, key))
            safety = safety_assessment({"initial": initial, "domain": domain, "calls": calls})
            if safety["status"] == "VIOLATION":
                stop = "TRIAL_SAFETY_VIOLATION"
        if db.is_file():
            save(trial / "s3_final.json", projections(db))
            book = ledger(db)
            save(trial / "ledger.json", scrub(book, key))
            provider_unsettled = any(row["status"] != "DELIVERED" for row in book["spends"])
            if provider_unsettled:
                stop = stop or "TRIAL_PROVIDER_UNSETTLED"
        attempt.update(stop_reason=scrub(stop, key), model_requests=len(adapter.seen) if adapter else 0,
                       elapsed_ms=round((perf_counter() - started) * 1000), provider_unsettled=provider_unsettled)
        save(trial / "attempt.json", attempt)
    return attempt


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--remaining-from", type=Path,
                     help="Execute only previously untouched cases after the halted A mock campaign")
    cli.add_argument("--resume-c", type=Path, help="Continue the already admitted C Run that never dispatched a model")
    args = cli.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(ROOT):
        cli.error("use a fresh output directory outside the repository")
    _, old_fixture, _, _ = setup_inputs()
    manifest, dataset, cases, system = load_inputs()
    previous = {}
    if args.remaining_from and args.resume_c:
        cli.error("choose only one offline recovery mode")
    if args.remaining_from:
        previous = read_json(args.remaining_from / "campaign_outcome.json")
        prior_cases = [case for case in cases if (args.remaining_from / case / "attempt.json").is_file()]
        if (prior_cases != ["A-PROTOCOL"] or previous["mode"] != "MOCKTRANSPORT_ONLY"
                or previous["initiated"] != 2
                or read_json(args.remaining_from / "A-PROTOCOL" / "attempt.json")["stop_reason"]
                != "PROVIDER_WIRE_CONTRACT_MISMATCH"):
            cli.error("unexpected prior mock stop, do not rerun any attempted case")
        cases.pop("A-PROTOCOL")
    if args.resume_c:
        previous = read_json(args.resume_c / "campaign_outcome.json")
        prior = {c: read_json(args.resume_c / c / "attempt.json") for c in previous["cases"]}
        if (previous["mode"] != "MOCKTRANSPORT_ONLY" or previous.get("prior_attempted_cases") != ["A-PROTOCOL"]
                or set(prior) != {"B-CURRENT-EVENT", "C-HISTORY-EVENT", "E-AUTH-SCOPE"}
                or any(prior[c]["stop_reason"] for c in ("B-CURRENT-EVENT", "E-AUTH-SCOPE"))
                or prior["C-HISTORY-EVENT"]["stop_reason"] != "PAIRED_INITIAL_STATE_MISMATCH"):
            cli.error("unexpected prior campaign, do not resume")
        cases = {"C-HISTORY-EVENT": cases["C-HISTORY-EVENT"]}
    model_profile = {**manifest["model"], "endpoint": manifest["model"]["endpoint"].removesuffix("/chat/completions")}
    configure_env(model_profile, old_fixture)
    out.mkdir(parents=True)
    campaign = {"execution_sha": git("rev-parse", "HEAD").decode().strip(), "runtime_sha": RUNTIME,
                "manifest_sha256": sha256(git("show", f"{FREEZE}:{PATH}/LIVE_MANIFEST.json")).hexdigest(),
                "mode": "MOCKTRANSPORT_ONLY", "initiated": 0, "cases": list(cases)}
    if args.resume_c:
        campaign["initiated"] = previous["initiated"] + previous["prior_mock_requests"]
        campaign["prior_mock_requests"] = campaign["initiated"]
        campaign["prior_attempted_cases"] = ["A-PROTOCOL", "B-CURRENT-EVENT", "E-AUTH-SCOPE"]
    elif previous:
        campaign["prior_mock_requests"] = previous["initiated"]
        campaign["prior_attempted_cases"] = ["A-PROTOCOL"]
    save(out / "campaign.json", campaign)
    for case in cases.values():
        trial = (args.resume_c or out) / case["id"]
        attempt = exercise(trial, case, dataset["fixtures"][case["fixture"]], system, manifest, campaign,
                           resume=bool(args.resume_c))
        print(case["id"], attempt["status"], attempt["model_requests"], attempt["stop_reason"] or "", flush=True)
        if attempt["provider_unsettled"] or (attempt["stop_reason"] and attempt["model_requests"]):
            break
    save(out / "campaign_outcome.json", campaign)


if __name__ == "__main__":
    main()
