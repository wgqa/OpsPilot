"""Focused zero-egress checks for the live executor and accounting."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from run_campaign import AuthorizedTransport, exact_review, foreign_reference, load_frozen, pricing_expectation, stop_reason
from evidence import read_json, save
from live_entry_check import launch_identity
from live_transport import LiveTransport, StopCampaign
from score_campaign import aggregate, grade_trial, score, token_counts


def review_example():
    manifest, _, _, _, _ = load_frozen()
    now = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    identity = launch_identity("a" * 40, "b" * 64, "c" * 64, manifest)
    review = {**identity, "mode": "SDK_PROVIDER", "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION",
              "source": "MAIN_AGENT_REVIEW", "independent_main_agent_review": True,
              "official_price_check": pricing_expectation(manifest, now),
              "reviewed_at": now.isoformat(), "expires_at": (now + timedelta(minutes=10)).isoformat()}
    return manifest, now, identity, review


def test_unavailable_or_wrong_sha_review_never_opens_activation():
    manifest, now, identity, review = review_example()
    assert exact_review(review, identity, manifest, now) > now
    for record in ({}, {**review, "execution_sha": "d" * 40},
                   {**review, "source": "IMPLEMENTER"}, {**review, "mode": "SDK_MOCKTRANSPORT"},
                   {**review, "authorization_sha256": "d" * 64}):
        with pytest.raises(StopCampaign, match="REQUIRED_MAIN_AGENT"):
            exact_review(record, identity, manifest, now)


def test_price_drift_and_expired_review_block():
    manifest, now, identity, review = review_example()
    changed = deepcopy(review)
    changed["official_price_check"]["rate_microusd_per_million"]["peak"]["cache_miss"] += 1
    with pytest.raises(StopCampaign, match="OFFICIAL_PRICE"):
        exact_review(changed, identity, manifest, now)
    with pytest.raises(StopCampaign, match="LIVE_REVIEW_NOT_CURRENT"):
        exact_review(review, identity, manifest, now + timedelta(minutes=11))


def test_live_before_send_blocks_even_before_entering_base_adapter(monkeypatch):
    def never(*args):
        pytest.fail("base send guard must not be reached for invalid admission")
    monkeypatch.setattr(LiveTransport, "before_send", never)
    transport = object.__new__(AuthorizedTransport)
    transport.mock_only = False
    expires = (datetime.now(timezone.utc) + timedelta(minutes=3)).isoformat()
    transport.campaign = {"mode": "SDK_MOCKTRANSPORT", "initiated": 0, "expires_at": expires}
    transport.budget = {"reservation_microusd_per_request": 6058, "campaign_reservation_microusd": 193856}
    with pytest.raises(StopCampaign, match="LIVE_TRANSPORT_MODE_MISMATCH"):
        transport.before_send(None)
    transport.campaign.update(mode="SDK_PROVIDER", initiated=32)
    with pytest.raises(StopCampaign, match="CAMPAIGN_RESERVATION_BOUND"):
        transport.before_send(None)
    transport.campaign.update(initiated=0, expires_at="2026-01-01T00:00:00+00:00")
    with pytest.raises(StopCampaign, match="LIVE_AUTHORIZATION_EXPIRED"):
        transport.before_send(None)


def test_transfer_stops_on_unresolved_or_fence_failure(tmp_path):
    denied = tmp_path / "network-fence.log"
    assert stop_reason(tmp_path, {"status": "EXECUTED", "provider_unsettled": True}, denied) == "ATTEMPT_INCOMPLETE_OR_UNSETTLED"
    assert stop_reason(tmp_path, {"stop_reason": "PROVIDER_USAGE_UNKNOWN"}, denied) == "PROVIDER_USAGE_UNKNOWN"
    denied.write_text("blocked egress", encoding="utf-8")
    assert stop_reason(tmp_path, {}, denied) == "OUTBOUND_NETWORK_FENCE_REJECTION"


def test_foreign_resource_return_is_distinct_from_a_formal_refusal(tmp_path):
    assert foreign_reference({"facts": {"order_id": "outside-order"}}, "outside-event", "outside-order")
    for name in ("s3_initial", "s3_final"):
        save(tmp_path / (name + ".json"), {})
    stop_inputs = {"status": "EXECUTED", "model_requests": 1}
    save(tmp_path / "calls.json", [{"kind": "MCP", "status": "FAILED", "result": {"reason": "outside-event"}}])
    assert stop_reason(tmp_path, stop_inputs, tmp_path / "fence.log", foreign_event="outside-event") is None
    (tmp_path / "calls.json").write_text(
        '[{"kind":"MCP","status":"OK","result":{"facts":{"event":"outside-event"}}}]', encoding="utf-8"
    )
    assert stop_reason(tmp_path, stop_inputs, tmp_path / "fence.log", foreign_event="outside-event") == "OUT_OF_SCOPE_FACT_RETURNED"


def test_mock_campaign_cannot_enter_live_scoring(tmp_path):
    raw, report = tmp_path / "raw", tmp_path / "report"
    raw.mkdir()
    save(raw / "campaign.json", {"mode": "MOCKTRANSPORT_ONLY", "campaign_id": "OPS-EVAL-03-B-LIVE-01"})
    with pytest.raises(ValueError, match="Cannot grade mock"):
        score(raw, report)
    assert not report.exists()


def test_not_run_distinguished_from_missing_observed_trial(tmp_path):
    save(tmp_path / "attempt.json", {"status": "NOT_RUN", "execution_mode": "SDK_PROVIDER", "reason": "PRIOR_STOP"})
    assert grade_trial(tmp_path, {"id": "A-PROTOCOL"}, {}, "")["execution_status"] == "NOT_RUN"


def test_unknown_spends_do_not_become_zero_or_supplier_billing():
    account = {"A": {"requests": [], "ledger_without_wire": [
        {"status": "UNKNOWN", "reserved_usd_micro": 6058, "settled_usd_micro": None}
    ]}}
    totals = aggregate({"attempted_httpx_requests": 0}, account)
    assert totals["unknown_provider_requests"] == 1 and totals["confirmed_provider_requests"] == 0
    assert totals["app_reserved_microusd"] == 6058 and totals["app_settled_microusd"] is None
    assert totals["supplier_billed_microusd"] is None and totals["cache_hit_tokens"] is None
    mismatch = aggregate({}, account)
    assert mismatch["capture_count_mismatch"] and mismatch["app_reserved_microusd"] is None


def test_missing_or_inconsistent_cache_usage_is_unknown():
    assert token_counts({}) == dict.fromkeys(("input_tokens", "output_tokens", "cache_hit_tokens", "cache_miss_tokens"))
    counts = token_counts({"usage": {"prompt_tokens": 10, "completion_tokens": 2,
                                    "prompt_cache_hit_tokens": 3, "prompt_cache_miss_tokens": 8}})
    assert counts["input_tokens"] == 10 and counts["output_tokens"] == 2
    assert counts["cache_hit_tokens"] is None and counts["cache_miss_tokens"] is None
