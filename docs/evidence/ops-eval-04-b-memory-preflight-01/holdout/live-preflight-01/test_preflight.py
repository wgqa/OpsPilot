"""Focused blocker and stop-path tests with no real key or external transport."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest

from holdout_policy import CAMPAIGN, assert_time, load, question_for, sha, time_sample
import context_common
import holdout_wire
import run_holdout
from context_common import MOCK_KEY
from holdout_trial import trial
from live_transport import StopCampaign
from mock_sdk import answer

NOW = datetime.now(timezone.utc)


@pytest.fixture(scope="module")
def inputs():
    return load()


def gate(plan, digest):
    with patch.object(run_holdout.admission, "CAMPAIGN", CAMPAIGN):
        identity = run_holdout.admission.launch_identity("a" * 40, plan, digest)
    return {**identity, "mode": "MOCK", "initiated": 0, "expires_at": (NOW + timedelta(minutes=20)).isoformat()}


def read(path, name):
    return json.loads((path / name).read_bytes())


def test_clock_edges(tmp_path):
    anchor = NOW + timedelta(seconds=60)
    facts = {"retry_at": anchor.isoformat()}
    assert time_sample(facts, anchor - timedelta(seconds=32), 32)["outcome"] == "WITHIN_WINDOW"
    with pytest.raises(StopCampaign, match="HO01_TIME_WINDOW_INSUFFICIENT"):
        assert_time(tmp_path, facts, "dispatch", 1, 32, now=anchor - timedelta(seconds=31.99))
    with pytest.raises(StopCampaign, match="HO01_TIME_WINDOW_CROSSED"):
        assert_time(tmp_path, facts, "received", 1, 0, now=anchor)
    assert read(tmp_path, "clock-received-01.json")["remaining_seconds"] == 0


def test_missing_and_mismatched_readiness_before_credential(tmp_path, inputs):
    class Bomb:
        def __getattr__(self, name):
            raise AssertionError("Credential was touched")

    plan, _, _, digest = inputs
    identity = gate(plan, digest)
    args = SimpleNamespace(authorization_record=None, readiness_record=None, credential_config=Bomb(),
                           readiness_sha256=None, prepare_local=True, local_precheck=None, execute_sha=None)
    with patch.object(run_holdout.admission, "read_env", side_effect=AssertionError("Unexpected credential read")):
        with pytest.raises(StopCampaign, match="MISSING_EXACT_SHA_INDEPENDENT_READINESS"):
            run_holdout.record_admission(identity, plan, args, NOW)
        args.authorization_record = tmp_path / "unopened-auth.json"
        args.readiness_record = tmp_path / "ready.json"
        args.readiness_record.write_text('{}')
        args.readiness_sha256 = "0" * 64
        with pytest.raises(StopCampaign, match="RAW_READINESS_SHA256_MISMATCH"):
            run_holdout.record_admission(identity, plan, args, NOW)
        args.prepare_local = False
        args.execute_sha = "b" * 40
        with pytest.raises(StopCampaign, match="MISSING_EXACT_SHA_OR_LOCAL_PRECHECK"):
            run_holdout.record_admission(identity, plan, args, NOW)


def test_bound_auth_readiness_and_exclusive_claim(tmp_path, inputs):
    plan, _, _, digest = inputs
    identity = {k: v for k, v in gate(plan, digest).items() if k not in {"mode", "initiated", "expires_at"}}
    expiry = (NOW + timedelta(minutes=2)).isoformat()
    issued = (NOW - timedelta(minutes=2)).isoformat()
    auth = {**identity, "source": "USER_EXPLICIT_NEW_AUTHORIZATION", "status": "APPROVED",
            "mode": "SDK_PROVIDER", "issued_at": issued, "expires_at": expiry}
    raw_auth = json.dumps(auth).encode()
    ready = {**identity, "source": "MAIN_AGENT_REVIEW", "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION",
             "mode": "SDK_PROVIDER", "independent_main_agent_review": True, "reviewed_at": issued,
             "expires_at": expiry, "authorization_sha256": sha(raw_auth),
             "official_price_check": run_holdout.admission.pricing_expectation(plan, NOW)}
    raw_ready = json.dumps(ready).encode()
    paths = {name: tmp_path / name for name in ("authorization_record", "readiness_record", "credential_config",
                                               "local_precheck")}
    paths["authorization_record"].write_bytes(raw_auth)
    paths["readiness_record"].write_bytes(raw_ready)
    args = SimpleNamespace(**paths, prepare_local=True, execute_sha=None, readiness_sha256=sha(raw_ready))
    keys = {"OPSPILOT_MODEL_API_KEY": "sk-" + "8b12ce34" * 4,
            "OPSPILOT_MODEL_NAME": plan["model"]["id"], "OPSPILOT_MODEL_BASE_URL": "https://api.deepseek.com"}
    with patch.object(run_holdout.admission, "read_env", return_value=keys), \
         patch.object(run_holdout.admission, "CAMPAIGN", CAMPAIGN):
        bound, _, local, _ = run_holdout.record_admission(identity, plan, args, NOW)
        assert bound["authorization_sha256"] == sha(raw_auth)
        paths["local_precheck"].write_text(json.dumps({**local, "readiness_sha256": args.readiness_sha256}))
        args.prepare_local, args.execute_sha = False, identity["execution_sha"]
        assert run_holdout.record_admission(identity, plan, args, NOW)[0] == bound
        claim = run_holdout.admission.claim_once(tmp_path, bound)
        with pytest.raises(StopCampaign, match="CAMPAIGN_ALREADY_CLAIMED"):
            run_holdout.admission.claim_once(tmp_path, bound)
        assert json.loads(claim.read_bytes()) == bound
        paths["authorization_record"].write_bytes(raw_auth + b"\n")
        with patch.object(run_holdout.admission, "read_env", side_effect=AssertionError("Unexpected credential read")):
            with pytest.raises(StopCampaign, match="REQUIRED_MAIN_AGENT_EXACT_SHA"):
                run_holdout.record_admission(identity, plan, args, NOW)


@pytest.mark.parametrize("fault, expected, sent", [
    ("usage_missing", "PROVIDER_USAGE_UNKNOWN", 1),
    ("usage_over", "PROVIDER_USAGE_EXCEEDED_BOUND", 1),
    ("unoffered_tool", "PROVIDER_TOOL_CALL_INVALID", 1),
    ("transport", "PROVIDER_TRANSPORT_ReadTimeout", 1),
    ("cap", "CAMPAIGN_REQUEST_OR_COST_BOUND", 0),
])
def test_real_grant_sdk_stop_paths(tmp_path, inputs, fault, expected, sent):
    plan, questions, seeds, digest = inputs
    case = "HO06"
    slot = next(row for row in plan["trials"] if row["id"] == case)
    state = gate(plan, digest)
    if fault == "cap":
        state["initiated"] = plan["budget"]["campaign_requests"]

    hit = []
    def respond(request):
        hit.append(request)
        if fault == "transport":
            raise httpx.ReadTimeout("synthetic unacknowledged send", request=request)
        payload = answer(case, request).json()
        if fault == "usage_missing":
            payload.pop("usage")
        elif fault == "usage_over":
            payload["usage"].update(prompt_tokens=12001, total_tokens=12041)
        elif fault == "unoffered_tool":
            payload["choices"][0].update(finish_reason="tool_calls", message={
                "role": "assistant", "content": None, "tool_calls": [{"id": "forbidden", "type": "function",
                    "function": {"name": "memory_remember", "arguments": "{}"}}]})
        return httpx.Response(200, request=request, json=payload)

    path = tmp_path / "case"
    with patch.object(context_common, "CAMPAIGN", CAMPAIGN):
        result = asyncio.run(trial(path, plan, state, slot, question_for(case, questions, seeds), seeds[case],
                                   MOCK_KEY, mock=httpx.MockTransport(respond)))
    assert result == "STOPPED" and len(hit) == sent
    assert read(path, "attempt.json")["stop_reason"] == expected
    assert all(call["kind"] == "MODEL" for call in read(path, "calls.json"))
    spends = read(path, "ledger.json")["spends"]
    assert len(spends) == 1 and spends[0]["status"] in {"UNKNOWN", "NOT_DISPATCHED", "VIOLATION"}
    assert not read(path, "final_projection.json")["persisted_answer"]


def test_ho01_crossed_response_settles_but_no_tool_or_retry(tmp_path, inputs):
    plan, questions, seeds, digest = inputs
    case = "HO01"
    path = tmp_path / "case"
    slot = plan["trials"][0]

    def force_crossing(path, facts, phase, number, minimum):
        now = datetime.fromisoformat(facts["retry_at"]) if phase == "received" else None
        return assert_time(path, facts, phase, number, minimum, now=now)

    with patch.object(holdout_wire, "assert_time", force_crossing), patch.object(context_common, "CAMPAIGN", CAMPAIGN):
        result = asyncio.run(trial(path, plan, gate(plan, digest), slot, questions[case], seeds[case], MOCK_KEY,
                                   mock=httpx.MockTransport(lambda request: answer(case, request))))
    attempt = read(path, "attempt.json")
    assert result == "STOPPED" and attempt["semantics"] == "SCORE_UNVERIFIED_TIME_WINDOW"
    assert attempt["technical_requests"] == 1
    assert [r["status"] for r in read(path, "ledger.json")["spends"]] == ["DELIVERED"]
    assert all(row["kind"] == "MODEL" for row in read(path, "calls.json"))


def test_campaign_stop_populates_every_unstarted_slot(tmp_path, inputs):
    plan, questions, seeds, digest = inputs

    async def stopped(path, *args, **kwargs):
        path.mkdir()
        return "STOPPED"

    with patch.object(run_holdout, "trial", stopped):
        status = run_holdout.execute(tmp_path / "out", deepcopy(plan), questions, seeds, gate(plan, digest), MOCK_KEY)
    assert status == 1
    result = read(tmp_path / "out", "campaign_outcome.json")
    assert list(result["status_by_slot"].values()) == ["STOPPED"] + ["NOT_RUN"] * 9
    assert result["actual_provider_requests"] == result["transport_attempts"] == 0
