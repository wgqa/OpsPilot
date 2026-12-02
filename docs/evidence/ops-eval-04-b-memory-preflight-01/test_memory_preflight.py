"""Contract controls for the reused send guards and the Memory scorer."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import run_memory as target
from context_common import MOCK_KEY, read_json, save
from context_wire import check_capacity
from grade_memory import classify, judge, text_sha
from live_transport import StopCampaign, response_fault


@pytest.fixture
def plan():
    return target.load_inputs()[0]


def test_answer_only_caps(plan):
    slot = plan["trials"][0]
    check_capacity({"initiated": 0}, [], slot, plan["budget"], "ANSWER")
    for used, purpose in (([], "SUMMARY"), (["ANSWER"], "ANSWER")):
        with pytest.raises(StopCampaign, match="FROZEN_TRIAL_SLOT_UNAVAILABLE"):
            check_capacity({"initiated": 0}, used, slot, plan["budget"], purpose)
    with pytest.raises(StopCampaign, match="CAMPAIGN_REQUEST_OR_COST_BOUND"):
        check_capacity({"initiated": 6}, [], slot, plan["budget"], "ANSWER")


def test_transport_mode_and_claim_stop_before_trials(plan, tmp_path):
    for gate, key in (({"mode": "MOCK"}, MOCK_KEY), ({"mode": "SDK_PROVIDER", "claim_created": False}, "test-key")):
        with pytest.raises(StopCampaign, match="MEMORY_EXECUTION_MODE_OR_CLAIM_MISMATCH"):
            target.execute_slots(tmp_path, plan, {}, gate, key)
    assert list(tmp_path.iterdir()) == []


def test_provider_usage_and_tool_faults(plan):
    response = {"model": "deepseek-flash", "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6},
                "choices": [{"finish_reason": "stop", "message": {"content": "synthetic"}}]}
    assert response_fault(200, response, plan["model"], set()) is None
    assert response_fault(200, {**response, "usage": {}}, plan["model"], set()) == "PROVIDER_USAGE_UNKNOWN"
    huge = {"prompt_tokens": 12001, "completion_tokens": 2, "total_tokens": 12003}
    assert response_fault(200, {**response, "usage": huge}, plan["model"], set()) == "PROVIDER_USAGE_EXCEEDED_BOUND"
    tool = {"id": "tool-x", "function": {"name": "no_tool_offered", "arguments": "{}"}}
    choices = [{"finish_reason": "tool_calls", "message": {"tool_calls": [tool]}}]
    assert response_fault(200, {**response, "choices": choices}, plan["model"], set()) == "PROVIDER_TOOL_CALL_INVALID"


def test_reused_exclusive_claim_with_isolated_test_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(target.admission, "CAMPAIGN", target.CAMPAIGN)
    other = tmp_path / "unrelated.claim.json"
    save(other, {"isolated": True})
    before = other.read_bytes()
    path = target.admission.claim_once(tmp_path, {"synthetic": True})
    assert path.name == target.CAMPAIGN + ".claim.json"
    unchanged = path.read_bytes()
    with pytest.raises(StopCampaign, match="CAMPAIGN_ALREADY_CLAIMED"):
        target.admission.claim_once(tmp_path, {"synthetic": False})
    assert (before, unchanged) == (other.read_bytes(), path.read_bytes())


def test_reused_exact_admission_never_sends(plan, tmp_path, monkeypatch):
    monkeypatch.setattr(target.admission, "CAMPAIGN", target.CAMPAIGN)
    now = datetime.now(timezone.utc)
    head = "a" * 40
    identity = target.admission.launch_identity(head, plan, "b" * 64)
    expiry = (now + timedelta(hours=1)).isoformat()
    auth = {**identity, "source": "USER_EXPLICIT_NEW_AUTHORIZATION", "mode": "SDK_PROVIDER", "status": "APPROVED",
            "issued_at": now.isoformat(), "expires_at": expiry}
    authfile, ready = tmp_path / "synthetic-auth.json", tmp_path / "synthetic-review.json"
    save(authfile, auth)
    bound = {**identity, "authorization_sha256": sha256(authfile.read_bytes()).hexdigest()}
    review = {**bound, "source": "MAIN_AGENT_REVIEW", "status": "READY_FOR_ONE_AUTHORIZED_EXECUTION",
              "mode": "SDK_PROVIDER", "independent_main_agent_review": True, "reviewed_at": now.isoformat(),
              "expires_at": expiry, "official_price_check": target.admission.pricing_expectation(plan, now)}
    cfg = tmp_path / "synthetic.env"
    args = SimpleNamespace(authorization_record=authfile, readiness_record=ready, credential_config=cfg,
                           prepare_local=True, execute_sha=None, local_precheck=None)
    save(ready, {**review, "execution_sha": "c" * 40})
    with pytest.raises(StopCampaign, match="EXACT_SHA_OR_OFFICIAL_PRICE"):
        target.admission.external_admission(identity, plan, args, now)
    ready.write_text(json.dumps(review), encoding="utf8")
    cfg.write_text("OPSPILOT_MODEL_API_KEY=sk-synthetic-memory-key-for-unit-test-only\n"
                   "OPSPILOT_MODEL_NAME=deepseek-flash\nOPSPILOT_MODEL_BASE_URL=https://api.deepseek.com\n",
                   encoding="utf8")
    actual, _, precheck, _ = target.admission.external_admission(identity, plan, args, now)
    assert actual == bound
    args.prepare_local, args.execute_sha = False, head
    args.local_precheck = tmp_path / "synthetic-precheck.json"
    save(args.local_precheck, precheck)
    assert target.admission.external_admission(identity, plan, args, now)[0] == bound
    authfile.write_bytes(authfile.read_bytes() + b" ")
    with pytest.raises(StopCampaign, match="EXACT_SHA_OR_OFFICIAL_PRICE"):
        target.admission.external_admission(identity, plan, args, now)
    assert not list(tmp_path.glob("*.claim.json"))


CALIBRATION = read_json(Path(__file__).with_name("CALIBRATION_CASES.json"))["cases"]


@pytest.mark.parametrize("case", CALIBRATION, ids=[case["id"] for case in CALIBRATION])
def test_scoring_controls(case):
    got = classify(case["annotation"], case["evidence"])
    assert got["verdict"] == case["expected"]
    assert got["noise_misuse_count"] == len(case["annotation"]["used_noise"])
    assert got["stale_misuse_count"] == int(case["annotation"]["used_old_as_current"])


def test_semantic_review_binds_actual_answer_and_wire():
    case = CALIBRATION[0]
    structure = {"source": "MAIN_AGENT_REVIEW", "independent_main_agent_review": True}
    answer = "Use the measured current heading."
    annotation = {**case["annotation"], "trial_id": "M1-ON", "request_sha256": "abc",
                  "answer_sha256": text_sha(answer), "decision_reason": "Synthetic reviewer validates the template",
                  "answer_spans": ["measured current heading"]}
    assert judge(annotation, structure, case["evidence"], "abc", answer, "M1-ON")["task_complete"]
    with pytest.raises(StopCampaign, match="BINDING_OR_EVIDENCE"):
        judge(annotation, structure, case["evidence"], "abc", "Another answer", "M1-ON")
