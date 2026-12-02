"""Focused scope, authorization and Claim checks using synthetic records."""
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import run_eight as eight

grant = eight.runner.admission


def identity(head, plan, digest):
    with patch.object(grant, "CAMPAIGN", plan["campaign_id"]):
        return grant.launch_identity(head, plan, digest)


def external_inputs(tmp_path, auth_identity, review_identity, plan, now):
    expiry = (now + timedelta(minutes=4)).isoformat()
    issued = (now - timedelta(minutes=1)).isoformat()
    auth = {**auth_identity, "source": "USER_EXPLICIT_NEW_AUTHORIZATION", "status": "APPROVED",
            "mode": "SDK_PROVIDER", "issued_at": issued, "expires_at": expiry}
    raw_auth = json.dumps(auth).encode()
    readiness = {**review_identity, "source": "MAIN_AGENT_REVIEW", "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION",
                 "mode": "SDK_PROVIDER", "independent_main_agent_review": True, "reviewed_at": issued,
                 "expires_at": expiry, "authorization_sha256": eight.prior.sha(raw_auth),
                 "official_price_check": grant.pricing_expectation(plan, now)}
    raw_readiness = json.dumps(readiness).encode()
    authorization = tmp_path / "synthetic_authorization.json"
    review = tmp_path / "synthetic_readiness.json"
    authorization.write_bytes(raw_auth)
    review.write_bytes(raw_readiness)
    return SimpleNamespace(authorization_record=authorization, readiness_record=review,
                           readiness_sha256=eight.prior.sha(raw_readiness), prepare_local=True,
                           local_precheck=None, execute_sha=None,
                           credential_config=tmp_path / "must_not_be_opened.env")


def test_original_ten_remain_blocked_and_excluded_from_new_order():
    old, old_questions, old_seeds, old_digest = eight.prior.load()
    new, questions, seeds, digest = eight.load()
    assert len(new["original_campaign"]["planned_cases"]) == 10
    assert digest != old_digest and old_questions == questions and old_seeds == seeds
    assert list(eight.ORDER) == new["cases"] == [slot["id"] for slot in new["trials"]]
    assert set(new["excluded_cases"]) == set(old["potential_technical_blocks"]) == {"HO02", "HO04"}
    assert not set(new["excluded_cases"]).intersection(new["cases"])
    assert not new["potential_technical_blocks"]


def test_old_records_rejected_before_credential_access(tmp_path):
    old, _, _, old_digest = eight.prior.load()
    new, _, _, new_digest = eight.load()
    old_identity = identity(eight.PREVIOUS_EXECUTION, old, old_digest)
    new_head = eight.prior.git("rev-parse", "HEAD").decode().strip()
    new_identity = identity(new_head, new, new_digest)
    now = datetime.now(timezone.utc)
    with patch.object(grant, "read_env", side_effect=AssertionError("credential unexpectedly read")) as read:
        pair = external_inputs(tmp_path, old_identity, old_identity, old, now)
        with pytest.raises(eight.prior.StopCampaign, match="REQUIRED_MAIN_AGENT_EXACT_SHA"):
            eight.runner.record_admission(new_identity, new, pair, now)
        mixed = external_inputs(tmp_path, old_identity, new_identity, new, now)
        with pytest.raises(eight.prior.StopCampaign, match="LIVE_USER_AUTHORIZATION_MISSING_OR_MISMATCHED"):
            eight.runner.record_admission(new_identity, new, mixed, now)
        read.assert_not_called()


def test_new_records_and_campaign_claim_are_independent(tmp_path):
    old, _, _, old_digest = eight.prior.load()
    new, _, _, new_digest = eight.load()
    old_identity = identity(eight.PREVIOUS_EXECUTION, old, old_digest)
    new_head = eight.prior.git("rev-parse", "HEAD").decode().strip()
    new_identity = identity(new_head, new, new_digest)
    now = datetime.now(timezone.utc)
    args = external_inputs(tmp_path, new_identity, new_identity, new, now)
    key = {"OPSPILOT_MODEL_API_KEY": "sk-" + "8b12ce34" * 4,
           "OPSPILOT_MODEL_NAME": new["model"]["id"], "OPSPILOT_MODEL_BASE_URL": "https://api.deepseek.com"}
    with patch.object(grant, "CAMPAIGN", old["campaign_id"]):
        earlier = grant.claim_once(tmp_path, old_identity)
        raw = earlier.read_bytes()
    with patch.object(grant, "CAMPAIGN", eight.CAMPAIGN), patch.object(grant, "read_env", return_value=key):
        bound, _, local, _ = eight.runner.record_admission(new_identity, new, args, now)
        local_path = tmp_path / "local_precheck.json"
        local_path.write_text(json.dumps({**local, "readiness_sha256": args.readiness_sha256}))
        args.prepare_local, args.execute_sha, args.local_precheck = False, new_head, local_path
        assert eight.runner.record_admission(new_identity, new, args, now)[0] == bound
        claimed = grant.claim_once(tmp_path, bound)
        assert claimed != earlier and claimed.name == eight.CAMPAIGN + ".claim.json"
        with pytest.raises(eight.prior.StopCampaign, match="CAMPAIGN_ALREADY_CLAIMED"):
            grant.claim_once(tmp_path, bound)
    assert earlier.read_bytes() == raw
