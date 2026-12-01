"""Exercise future-entry checks without constructing a real HTTP transport."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from inspect import signature

import httpx
import pytest

from run_hf01 import HERE
from evidence import read_json, text_digest
from inputs import load_inputs
from live_entry_check import launch_identity, require_live_usage, validate_live_activation, validate_trial_grant
from live_transport import StopCampaign
from transport import CandidateTransport, CaseSendChecks

TRIAL = HERE / "raw" / "mock-01" / "A-PROTOCOL"


def fixture_identity():
    manifest, _, _, _ = load_inputs()
    identity = launch_identity("1" * 40, "2" * 64, "3" * 64, manifest)
    now = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    creds = {"OPSPILOT_MODEL_API_KEY": "synthetic-unit-test-key-000000",
             "OPSPILOT_MODEL_NAME": manifest["model"]["id"],
             "OPSPILOT_MODEL_BASE_URL": "https://api.deepseek.com"}
    provenance = {**identity, "mode": "SDK_PROVIDER"}
    auth = {**provenance, "status": "APPROVED", "source": "USER_EXPLICIT_NEW_AUTHORIZATION",
            "expires_at": (now + timedelta(minutes=10)).isoformat()}
    ready = {**provenance, "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION",
             "independent_main_agent_review": True,
             "local_credential_sha256": text_digest(creds["OPSPILOT_MODEL_API_KEY"])}
    return manifest, identity, auth, ready, creds, now


def test_activation_requires_new_authorization_and_exact_reviewed_sha_scope():
    _, identity, auth, ready, creds, now = fixture_identity()
    validate_live_activation(identity, auth, ready, creds, now)
    for rejected in ({}, {**auth, "cases": auth["cases"][1:]}, {**auth, "execution_sha": "4" * 40},
                     {**auth, "mode": "SDK_MOCKTRANSPORT"}):
        with pytest.raises(StopCampaign, match="LIVE_USER_AUTHORIZATION_MISSING_OR_MISMATCHED"):
            validate_live_activation(identity, rejected, ready, creds, now)
    with pytest.raises(StopCampaign, match="LIVE_USER_AUTHORIZATION_NOT_CURRENT"):
        validate_live_activation(identity, auth, ready, creds, now + timedelta(minutes=11))
    with pytest.raises(StopCampaign, match="LIVE_READY_RECORD_MISMATCH"):
        validate_live_activation(identity, auth, {**ready, "manifest_sha256": "4" * 64}, creds, now)


def test_activation_rejects_mock_key_and_wrong_endpoint():
    _, identity, auth, ready, creds, now = fixture_identity()
    for bad in ({**creds, "OPSPILOT_MODEL_BASE_URL": "https://different.invalid"},
                {**creds, "OPSPILOT_MODEL_API_KEY": "offline-preflight-placeholder"}):
        with pytest.raises(StopCampaign, match="LIVE_LOCAL_CREDENTIAL_CONFIG_MISMATCH"):
            validate_live_activation(identity, auth, ready, bad, now)


def test_proposal_caps_match_four_or_three_cases():
    manifest, identity, _, _, _, _ = fixture_identity()
    assert (identity["max_requests"], identity["reservation_microusd"]) == (32, 193856)
    variant = deepcopy(manifest)
    variant["cases"] = variant["cases"][1:]
    variant["budget"].update(campaign_requests=24, campaign_reservation_microusd=145392)
    smaller = launch_identity("1" * 40, "2" * 64, "3" * 64, variant)
    assert (smaller["max_requests"], smaller["reservation_microusd"]) == (24, 145392)
    variant["budget"]["provider_requests_per_trial"] = 9
    with pytest.raises(StopCampaign, match="LIVE_FROZEN_IDENTITY_OR_SCOPE_INVALID"):
        launch_identity("1" * 40, "2" * 64, "3" * 64, variant)


def test_exact_grant_pool_and_unknown_spend_checks_reuse_A_evidence():
    manifest, _, _, _, _, _ = fixture_identity()
    book = read_json(TRIAL / "ledger.json")
    run, = read_json(TRIAL / "domain.json")["runs"]
    grant, = book["grants"]
    config = {k: grant[k] for k in ("service_identity", "model_config_version", "price_version")}
    grant_before_send, = read_json(TRIAL / "wire" / "04.json")["send_grant"]
    book["spends"][-1] = grant_before_send
    model, budget = manifest["model"], manifest["budget"]
    validate_trial_grant(book, run, grant_before_send, model, budget, config)
    wrong = deepcopy(book)
    wrong["pools"][0]["total_limit_usd_micro"] += 1
    with pytest.raises(StopCampaign, match="LIVE_FORMAL_GRANT_OR_POOL_MISMATCH"):
        validate_trial_grant(wrong, run, grant_before_send, model, budget, config)
    unknown = deepcopy(book)
    unknown["spends"][0]["status"] = "UNKNOWN"
    with pytest.raises(StopCampaign, match="LIVE_GRANT_PRIOR_SPEND_UNRESOLVED_OR_CAP"):
        validate_trial_grant(unknown, run, grant_before_send, model, budget, config)


def test_mock_entry_cannot_promote_to_real_transport(tmp_path):
    manifest, _, _, _, _, _ = fixture_identity()
    args = (tmp_path, "test", manifest["model"], manifest["budget"], {}, {})
    with pytest.raises(TypeError, match="Preflight requires an offline MockTransport"):
        CandidateTransport(*args, case={}, selected_project="orders-callback", mock=None)
    mocked = httpx.MockTransport(lambda _: None)
    transport = CandidateTransport(*args, case={}, selected_project="orders-callback", mock=mocked)
    assert transport.mock_only is True and transport.inner is mocked
    assert type(transport).validate_wire is CaseSendChecks.validate_wire
    assert signature(CandidateTransport).parameters["mock"].default is signature(CandidateTransport).empty


def test_usage_stops_on_unknown_or_actual_overflow():
    manifest, _, _, _, _, _ = fixture_identity()
    profile = manifest["model"]
    body = {"model": profile["id"], "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
            "choices": [{"finish_reason": "stop", "message": {"content": "synthetic transport record"}}]}
    assert require_live_usage(200, body, profile, set()) == body["usage"]
    with pytest.raises(StopCampaign, match="PROVIDER_USAGE_UNKNOWN"):
        require_live_usage(200, {}, profile, set())
    over = {**body, "usage": {"prompt_tokens": 12001, "completion_tokens": 1, "total_tokens": 12002}}
    with pytest.raises(StopCampaign, match="PROVIDER_USAGE_EXCEEDED_BOUND"):
        require_live_usage(200, over, profile, set())
    with pytest.raises(StopCampaign, match="PROVIDER_HTTP_429"):
        require_live_usage(429, body, profile, set())
