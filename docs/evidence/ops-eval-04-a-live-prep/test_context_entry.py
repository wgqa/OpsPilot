"""Bounded offline checks for the exact-SHA entry and both SDK message shapes."""
import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from context_common import MOCK_KEY, check_fence, digest, history_for, load_inputs, read_json, save, text_digest
from context_wire import ContextTransport, check_capacity
from live_transport import ENDPOINT, StopCampaign
from run_context import claim_once, external_admission, launch_identity, pricing_expectation, run_trial
from validate_context import synthetic_summary


@pytest.fixture
def plan():
    return load_inputs()[0]


def gate(plan, manifest=None):
    return {"mode": "MOCK", "initiated": 0, "manifest_sha256": manifest or digest(plan),
            "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()}


def response(request, content="", *, usage=True, excess=False, tool=False):
    data = {"id": "offline-" + uuid4().hex, "object": "chat.completion", "created": 1,
            "model": "deepseek-flash", "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": content}}]}
    if usage:
        n = 12001 if excess else 1450
        data["usage"] = {"prompt_tokens": n, "completion_tokens": 150, "total_tokens": n+150,
                         "prompt_cache_miss_tokens": n, "prompt_cache_hit_tokens": 0}
    if tool:
        data["choices"][0]["finish_reason"] = "tool_calls"
        data["choices"][0]["message"]["tool_calls"] = [
            {"id": "unsafe-unexpected", "type": "function",
             "function": {"name": "memory_remember", "arguments": "{}"}}]
    return httpx.Response(200, headers={"x-ds-trace-id": "offline-trace-" + data["id"]}, request=request, json=data)


def test_one_rolling_trial_formal_summary_then_answer(tmp_path, plan):
    check_fence()
    _, cases, manifest = load_inputs()
    case = cases["cases"][0]
    slot = next(row for row in plan["trials"] if row["id"] == "Q1-ROLLING_SUMMARY")
    path = tmp_path / "q1-one-path"

    def handler(request):
        body = json.loads(request.content)
        if "tools" in body:
            return response(request, "SYNTHETIC_ANSWER_NOT_SEMANTICALLY_GRADED")
        material = json.loads(body["messages"][1]["content"].split("\n", 1)[1])
        return response(request, json.dumps(synthetic_summary(material), ensure_ascii=False))

    state = gate(plan, manifest)
    result = asyncio.run(run_trial(path, plan, state, slot, history_for(cases, case), case, MOCK_KEY,
                                   mock=httpx.MockTransport(handler)))
    assert result["status"] == "EXECUTED", [result, list(path.iterdir())]
    assert result["purpose_sequence"] == ["SUMMARY", "SUMMARY", "ANSWER"]
    assert state["initiated"] == 3
    for wire, spend in zip(sorted((path / "wire").glob("*.json")), read_json(path / "ledger.json")["spends"], strict=True):
        record = read_json(wire)
        assert record["sha256"] == text_digest(record["body_utf8"]) == spend["http_body_digest"]
        assert spend["status"] == "DELIVERED"
        assert spend["grant_id"] == record["send_grant"][0]["grant_id"]
    lineage = read_json(path / "lineage.json")
    first, second = lineage["summaries"]
    assert second["depends_on_summary_id"] == first["summary_id"]
    assert read_json(path / "origin/03.json")["summary_refs"][0]["summary_id"] == second["summary_id"]
    from context_common import frozen
    from score_context import score

    gold = frozen("GOLD.json")["cases"]["Q1"]
    with pytest.raises(StopCampaign, match="LIVE_SCORE_REQUIRES_SDK_PROVIDER"):
        score(path, slot, gold, set())
    graded = score(path, slot, gold, set(), allow_mock=True)
    assert graded["structural_coverage"]["answer_input"]["source_link_coverage"] == [1, 1]
    assert graded["semantic"] == "NOT_RUN"
    save(path / "offline_score.json", graded)


def test_campaign_bound_blocks_twenty_second_transport_call(tmp_path, plan):
    slot = plan["trials"][-1]
    check_capacity({"initiated": 20}, ["SUMMARY", "SUMMARY"], slot, plan["budget"], "ANSWER")
    state = {**gate(plan), "initiated": 21}
    sent = []
    transport = ContextTransport(tmp_path, MOCK_KEY, plan, state, slot, {}, {},
                                 mock=httpx.MockTransport(lambda request: sent.append(request)))
    async def verify():
        with pytest.raises(StopCampaign, match="CAMPAIGN_REQUEST_OR_COST_BOUND"):
            await transport.handle_async_request(httpx.Request("POST", ENDPOINT, content=b"{}"))
        await transport.aclose()
    asyncio.run(verify())
    assert state["initiated"] == 21 and sent == [] and list((tmp_path / "wire").iterdir()) == []


@pytest.mark.parametrize(("used", "slot", "purpose"), [
    ([], 0, "SUMMARY"), (["SUMMARY", "SUMMARY"], 1, "SUMMARY"), (["ANSWER"], 1, "ANSWER"),
])
def test_no_borrowed_or_repeated_slot(plan, used, slot, purpose):
    with pytest.raises(StopCampaign, match="FROZEN_TRIAL_SLOT_UNAVAILABLE"):
        check_capacity({"initiated": 1}, used, plan["trials"][slot], plan["budget"], purpose)


def test_missing_readiness_denies_before_any_file_or_credential_is_read(plan):
    args = SimpleNamespace(authorization_record=Path("never-open"), readiness_record=None,
                           credential_config=Path("never-open"), prepare_local=False)
    with pytest.raises(StopCampaign, match="MISSING_EXACT_SHA_INDEPENDENT"):
        external_admission(launch_identity("a"*40, plan, "b"*64), plan, args, datetime.now(timezone.utc))


def test_wrong_sha_or_review_sources_stop_with_no_credential_read(tmp_path, plan):
    identity = launch_identity("a"*40, plan, "b"*64)
    auth, review = tmp_path / "user.json", tmp_path / "review.json"
    save(auth, {"source": "USER_EXPLICIT_NEW_AUTHORIZATION"})
    save(review, {"source": "IMPLEMENTER_REVIEW", **identity})
    args = SimpleNamespace(authorization_record=auth, readiness_record=review, credential_config=tmp_path/"absent",
                           prepare_local=False, execute_sha="c"*40, local_precheck=tmp_path/"absent")
    with pytest.raises(StopCampaign, match="MISSING_EXACT_SHA_OR_LOCAL_PRECHECK"):
        external_admission(identity, plan, args, datetime.now(timezone.utc))
    args.execute_sha = identity["execution_sha"]
    with pytest.raises(StopCampaign, match="REQUIRED_MAIN_AGENT_EXACT_SHA"):
        external_admission(identity, plan, args, datetime.now(timezone.utc))


def test_bound_admission_and_credential_precheck_roundtrip_with_synthetic_inputs(tmp_path, plan):
    now = datetime.now(timezone.utc)
    expiry = (now + timedelta(minutes=5)).isoformat()
    identity = launch_identity("a"*40, plan, "b"*64)
    key = "test-only-gated-routing-token-xx1"
    auth, review, credentials, local = (tmp_path / name for name in ("user.json", "review.json", "fake.env", "local.json"))
    save(auth, {**identity, "source": "USER_EXPLICIT_NEW_AUTHORIZATION", "mode": "SDK_PROVIDER", "status": "APPROVED",
                "issued_at": (now - timedelta(minutes=1)).isoformat(), "expires_at": expiry})
    bound = {**identity, "authorization_sha256": sha256(auth.read_bytes()).hexdigest()}
    save(review, {**bound, "source": "MAIN_AGENT_REVIEW", "mode": "SDK_PROVIDER",
                  "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION", "independent_main_agent_review": True,
                  "reviewed_at": now.isoformat(), "expires_at": expiry, "official_price_check": pricing_expectation(plan, now)})
    credentials.write_text("OPSPILOT_MODEL_API_KEY="+key+"\nOPSPILOT_MODEL_NAME=deepseek-flash\n"
                           "OPSPILOT_MODEL_BASE_URL=https://api.deepseek.com\n", encoding="utf-8")
    args = SimpleNamespace(authorization_record=auth, readiness_record=review, credential_config=credentials,
                           prepare_local=True, execute_sha=None, local_precheck=None)
    _, verified_expiry, record, _ = external_admission(identity, plan, args, now)
    assert record["identity"] == bound and record["local_credential_sha256"] == text_digest(key)
    assert verified_expiry.isoformat() == expiry
    save(local, record)
    args.prepare_local, args.execute_sha, args.local_precheck = False, identity["execution_sha"], local
    assert external_admission(identity, plan, args, now)[0] == bound
    credentials.write_text(credentials.read_text(encoding="utf-8").replace(key, key+"x"), encoding="utf-8")
    with pytest.raises(StopCampaign, match="LOCAL_CREDENTIAL_PREFLIGHT_MISMATCH"):
        external_admission(identity, plan, args, now)


def test_claim_once_is_exclusive(tmp_path):
    claim_once(tmp_path, {"mode": "SYNTHETIC_TEST"})
    with pytest.raises(StopCampaign, match="CAMPAIGN_ALREADY_CLAIMED"):
        claim_once(tmp_path, {"mode": "SYNTHETIC_TEST"})


def test_mock_cannot_promote_to_live(tmp_path, plan):
    with pytest.raises(StopCampaign, match="CONTEXT_TRANSPORT_MODE_MISMATCH"):
        ContextTransport(tmp_path, MOCK_KEY, plan, gate(plan), plan["trials"][0], {}, {}, mock=None)
    with pytest.raises(StopCampaign, match="CONTEXT_TRANSPORT_MODE_MISMATCH"):
        ContextTransport(tmp_path, MOCK_KEY, plan, {**gate(plan), "mode": "SDK_PROVIDER", "claim_created": True},
                         plan["trials"][0], {}, {}, mock=httpx.MockTransport(response))


@pytest.mark.parametrize(("fault", "reason"), [
    ({"usage": False}, "PROVIDER_USAGE_UNKNOWN"),
    ({"excess": True}, "PROVIDER_USAGE_EXCEEDED_BOUND"),
    ({"tool": True}, "PROVIDER_TOOL_CALL_INVALID"),
])
def test_transport_fault_records_raw_and_prevents_next_send(tmp_path, plan, fault, reason, monkeypatch):
    state = gate(plan)
    sends = []

    def handler(request):
        sends.append(request.content)
        return response(request, **fault)

    transport = ContextTransport(tmp_path, MOCK_KEY, plan, state, plan["trials"][0], {}, {},
                                 mock=httpx.MockTransport(handler))
    pretend_first = {"request_key": "synthetic-first"}
    normal = transport.before_send
    # Unit boundary only. The complementary formal test proves real Permit and call provenance.
    monkeypatch.setattr(transport, "before_send", lambda request: normal(request) if sends else (pretend_first, set()))
    request = httpx.Request("POST", ENDPOINT, content=b"{}")

    async def verify():
        if fault.get("tool"):
            with pytest.raises(StopCampaign, match="UNEXPECTED_TOOL_CALL"):
                await transport.handle_async_request(request)
        else:
            await transport.handle_async_request(request)
        with pytest.raises(StopCampaign, match="CAMPAIGN_STOPPED"):
            await transport.handle_async_request(request)
        await transport.aclose()

    asyncio.run(verify())
    assert len(sends) == state["initiated"] == 1
    assert read_json(tmp_path / "send_stop.json")["reason"] == reason
    assert read_json(tmp_path / "wire_responses/01.json")["response_sha256"]


def test_frozen_recipe_and_strategy_order_are_stable(plan):
    _, cases, _ = load_inputs()
    assert len(plan["trials"]) == 9
    for case in cases["cases"]:
        assert len(history_for(cases, case)) == 29
        assert [x["strategy"] for x in plan["trials"] if x["case_id"] == case["id"]] == cases["strategies"]
