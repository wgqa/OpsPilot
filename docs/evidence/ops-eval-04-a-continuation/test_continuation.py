"""Focused offline checks. The experiment runner is stubbed at the Trial boundary."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import httpx
import pytest

import run_continuation as continuation
from run_continuation import ALLOWED, CAMPAIGN, OLD_CAMPAIGN, load_inputs, namespace, original, original_asset, save
from context_common import MOCK_KEY, read_json, text_digest
from context_wire import ContextTransport, check_capacity
from live_transport import ENDPOINT, StopCampaign
import score_continuation


@pytest.fixture(scope="module")
def inputs():
    return load_inputs()


def test_four_frozen_slots_are_originally_unstarted(inputs):
    plan, cases, _ = inputs
    assert tuple(plan["cases"]) == ALLOWED
    assert all(plan["declared_previous_status"][slot] == "NOT_RUN" for slot in ALLOWED)
    failed = original_asset("raw/Q2-ROLLING_SUMMARY/attempt.json")
    assert failed["status"] == "STOPPED" and failed["outcome"]["error"] == "CONTEXT_SUMMARY_LIST_INVALID"
    assert cases["history_recipe"]["count"] == 29
    assert [(r["summary_max"], r["answer_max"]) for r in plan["trials"]] == [(2, 1), (0, 1), (2, 1), (2, 1)]


@pytest.mark.parametrize("mutate", ["historical_failure", "reordered", "borrowed_capacity"])
def test_scope_mutations_are_rejected(inputs, mutate):
    plan = deepcopy(inputs[0])
    prior = original.load_inputs()[0]
    attempts = {case: original_asset(f"raw/{case}/attempt.json") for case in prior["cases"]}
    if mutate == "historical_failure":
        known_failed = next(slot for slot in prior["trials"] if slot["id"] == "Q2-ROLLING_SUMMARY")
        plan["trials"][0] = known_failed
        plan["cases"][0] = known_failed["id"]
    elif mutate == "reordered":
        plan["trials"].reverse()
    else:
        plan["budget"]["campaign_requests"] = 11
        plan["budget"]["campaign_reservation_microusd"] = 53119
    with pytest.raises(StopCampaign, match="FROZEN_ORDER|BUDGET_DRIFT"):
        continuation.validate_scope(plan, prior, attempts)


def test_claims_are_independent_and_original_bytes_untouched(tmp_path):
    source = b"existing Archive Claim reviewed at Original Execution SHA"
    old = tmp_path / (OLD_CAMPAIGN + ".claim.json")
    old.write_bytes(source)
    with namespace():
        new = original.claim_once(tmp_path, {"campaign_id": CAMPAIGN, "mode": "SYNTHETIC_GUARD_TEST"})
        assert new.name == CAMPAIGN + ".claim.json"
        with pytest.raises(StopCampaign, match="CAMPAIGN_ALREADY_CLAIMED"):
            original.claim_once(tmp_path, {})
    assert old.read_bytes() == source
    assert original.CAMPAIGN == OLD_CAMPAIGN


def test_same_repo_requires_unchanged_original_claim(tmp_path, monkeypatch):
    known = b"simulated frozen source"
    monkeypatch.setattr(continuation, "original_asset", lambda _: {"one_shot_claim": {"sha256": sha256(known).hexdigest()}})
    path = tmp_path / (OLD_CAMPAIGN + ".claim.json")
    with pytest.raises(StopCampaign, match="ORIGINAL_CLAIM_MISSING_OR_CHANGED"):
        continuation.require_original_claim(tmp_path)
    path.write_bytes(known)
    assert continuation.require_original_claim(tmp_path) == path
    path.write_bytes(known + b" altered")
    with pytest.raises(StopCampaign, match="ORIGINAL_CLAIM_MISSING_OR_CHANGED"):
        continuation.require_original_claim(tmp_path)


def test_previous_identity_and_review_cannot_authorize_new_campaign(tmp_path, inputs):
    plan, _, manifest = inputs
    now = datetime.now(timezone.utc)
    old_plan, _, old_manifest = original.load_inputs()
    old = original.launch_identity("1"*40, old_plan, old_manifest)
    expires = (now + timedelta(minutes=5)).isoformat()
    auth_path = tmp_path / "synthetic-old-authorization.json"
    review_path = tmp_path / "synthetic-old-readiness.json"
    # Synthetic records only. Use deliberately nonexistent credentials to prove rejection before a read.
    save(auth_path, {**old, "source": "USER_EXPLICIT_NEW_AUTHORIZATION", "mode": "SDK_PROVIDER", "status": "APPROVED",
                     "issued_at": now.isoformat(), "expires_at": expires})
    review = {"source": "MAIN_AGENT_REVIEW", "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION", "mode": "SDK_PROVIDER",
              "independent_main_agent_review": True, "reviewed_at": now.isoformat(), "expires_at": expires,
              "official_price_check": original.pricing_expectation(plan, now),
              "authorization_sha256": sha256(auth_path.read_bytes()).hexdigest()}
    save(review_path, {**old, **review})
    args = SimpleNamespace(prepare_local=False, execute_sha="2"*40, authorization_record=auth_path,
                           readiness_record=review_path, credential_config=tmp_path/"absent",
                           local_precheck=tmp_path/"absent")
    with namespace():
        identity = original.launch_identity("2"*40, plan, manifest)
        assert identity["campaign_id"] == CAMPAIGN and identity["max_requests"] == 10
        with pytest.raises(StopCampaign, match="REQUIRED_MAIN_AGENT_EXACT_SHA"):
            original.external_admission(identity, plan, args, now)
        args.readiness_record = tmp_path / "synthetic-new-readiness.json"
        save(args.readiness_record, {**identity, **review})
        with pytest.raises(StopCampaign, match="LIVE_USER_AUTHORIZATION_MISSING_OR_MISMATCHED"):
            original.external_admission(identity, plan, args, now)


def test_new_independent_records_permit_only_local_precheck(tmp_path, inputs):
    plan, _, manifest = inputs
    now = datetime.now(timezone.utc)
    expiry = (now + timedelta(minutes=5)).isoformat()
    key = "test-only-continuation-token-xyz"
    auth, review, credentials = (tmp_path / name for name in ("synthetic-user.json", "synthetic-review.json", "fake.env"))
    with namespace():
        identity = original.launch_identity("2"*40, plan, manifest)
    save(auth, {**identity, "source": "USER_EXPLICIT_NEW_AUTHORIZATION", "mode": "SDK_PROVIDER", "status": "APPROVED",
                "issued_at": now.isoformat(), "expires_at": expiry})
    bound = {**identity, "authorization_sha256": sha256(auth.read_bytes()).hexdigest()}
    save(review, {**bound, "source": "MAIN_AGENT_REVIEW", "mode": "SDK_PROVIDER",
                  "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION", "independent_main_agent_review": True,
                  "reviewed_at": now.isoformat(), "expires_at": expiry, "official_price_check": original.pricing_expectation(plan, now)})
    credentials.write_text("OPSPILOT_MODEL_API_KEY="+key+"\nOPSPILOT_MODEL_NAME=deepseek-flash\n"
                           "OPSPILOT_MODEL_BASE_URL=https://api.deepseek.com\n", encoding="utf-8")
    args = SimpleNamespace(authorization_record=auth, readiness_record=review, credential_config=credentials,
                           prepare_local=True, execute_sha=None, local_precheck=None)
    _, verified_expiry, record, _ = original.external_admission(identity, plan, args, now)
    assert record["identity"] == bound and record["local_credential_sha256"] == text_digest(key)
    assert verified_expiry.isoformat() == expiry
    assert not list(tmp_path.glob("*.claim.json"))


def test_grant_identity_uses_continuation_namespace(inputs):
    plan, _, _ = inputs
    with namespace(), continuation.common.settings(plan, "HYBRID", MOCK_KEY):
        assert os.environ["OPSPILOT_ASSISTANT_SERVICE_IDENTITY"] == CAMPAIGN
        assert os.environ["OPSPILOT_MODEL_CONFIG_VERSION"] == plan["version"]


def test_tenth_request_allowed_but_eleventh_cannot_reach_transport(tmp_path, inputs):
    plan = inputs[0]
    slot = plan["trials"][-1]
    check_capacity({"initiated": 9}, ["SUMMARY", "SUMMARY"], slot, plan["budget"], "ANSWER")
    state = {"mode": "MOCK", "initiated": 10, "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()}
    seen = []
    transport = ContextTransport(tmp_path, MOCK_KEY, plan, state, slot, {}, {},
                                 mock=httpx.MockTransport(lambda req: seen.append(req)))

    async def verify():
        try:
            with pytest.raises(StopCampaign, match="CAMPAIGN_REQUEST_OR_COST_BOUND"):
                await transport.handle_async_request(httpx.Request("POST", ENDPOINT, content=b"{}"))
        finally:
            await transport.aclose()

    asyncio.run(verify())
    assert seen == [] and state["initiated"] == 10 and not list((tmp_path / "wire").glob("*.json"))


@pytest.mark.parametrize("stop", [None, "SUMMARY_INVALID_OR_INCOMPLETE", "FORMAL_LEDGER_UNRESOLVED",
                                  "PROVIDER_USAGE_EXCEEDED_BOUND", "PROTECTED_STATE_OR_UNEXPECTED_TOOL_CALL"])
def test_only_frozen_slots_start_and_stop_propagates(tmp_path, monkeypatch, inputs, stop):
    plan, cases, _ = inputs
    started = []

    async def trial(path, _plan, gate, slot, history, case, _key):
        assert original.CAMPAIGN == CAMPAIGN
        assert len(history) == 29 and case["id"] == slot["case_id"]
        started.append(slot["id"])
        path.mkdir()
        save(path / "attempt.json", {"trial_id": slot["id"], "status": "STOPPED" if stop else "EXECUTED"})
        return {"stop_reason": stop}

    monkeypatch.setattr(original, "run_trial", trial)
    gate = {"mode": "SDK_PROVIDER", "campaign_id": CAMPAIGN, "claim_created": True,
            "execution_sha": "1"*40, "initiated": 0, "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()}
    status = continuation.execute_slots(tmp_path, plan, cases, gate, MOCK_KEY)
    assert status == int(stop is not None)
    assert started == list(ALLOWED[:1] if stop else ALLOWED)
    assert read_json(tmp_path/"campaign_outcome.json")["stop_reason"] == stop
    if stop:
        assert all(read_json(tmp_path/slot/"attempt.json")["status"] == "NOT_RUN" for slot in ALLOWED[1:])


def test_score_adapter_rejects_old_identity_and_reuses_frozen_grader(tmp_path, monkeypatch, inputs):
    plan, _, manifest = inputs
    campaign = tmp_path/"campaign.json"
    save(campaign, {"campaign_id": OLD_CAMPAIGN, "cases": plan["cases"], "manifest_sha256": manifest})
    monkeypatch.setattr(sys, "argv", ["score", "--campaign", str(tmp_path), "--out", str(tmp_path/"grade.json")])
    with pytest.raises(StopCampaign, match="CONTINUATION_SCORE_SCOPE_MISMATCH"):
        score_continuation.main()
    campaign.write_text(campaign.read_text(encoding="utf-8").replace(OLD_CAMPAIGN, CAMPAIGN), encoding="utf-8")

    def grader():
        assert score_continuation.score_context.load_inputs()[0]["cases"] == list(ALLOWED)
        return 0

    monkeypatch.setattr(score_continuation.score_context, "main", grader)
    assert score_continuation.main() == 0
