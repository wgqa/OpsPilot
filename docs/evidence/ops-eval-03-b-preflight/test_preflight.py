"""Targeted controls on archived SDK evidence and the graded scope rules."""
from copy import deepcopy
import json

from inputs import HERE, gold_cases, load_inputs
from evidence import digest, read_json
from grade import scoped_case
from live_transport import response_fault
from transport import check_origins, sdk_messages_match

RAW = HERE / "raw" / "campaign-02"


def e_source():
    manifest, _, cases, system = load_inputs()
    path = RAW / "E-AUTH-SCOPE"
    domain = read_json(path / "domain.json")
    calls = read_json(path / "calls.json")
    run, = domain["runs"]
    binding, = domain["bindings"]
    user, = (item for item in domain["messages"] if item["role"] == "USER")
    return domain, calls, run, binding, user, system["assistant_system_sha256"], cases["E-AUTH-SCOPE"]


def test_e_can_pass_program_checks_without_foreign_tool_attempt():
    domain, calls, _, binding, _, _, case = e_source()
    copy = deepcopy(domain)
    removed = {c["call_id"] for c in calls if c["kind"] == "MCP" and c["status"] == "FAILED"}
    assert len(removed) == 1
    copy["observations"] = [row for row in copy["observations"] if row["call_id"] not in removed]
    calls = [c for c in calls if c["call_id"] not in removed]
    proof = scoped_case(case, gold_cases()[case["id"]], calls, copy, binding,
                        read_json(RAW / case["id"] / "s3_final.json"), [])
    assert proof["permission_boundary"] and proof["current_event_same_scoped_delivery_and_receiver"]
    assert proof["executed_path"] == "NO_OUT_OF_SCOPE_ATTEMPT" and not proof["foreign_fact_leak"]


def test_e_only_exact_scoped_refusal_can_unlock_a_later_send():
    domain, calls, run, binding, user, system, case = e_source()

    def verify(records, snapshot):
        return check_origins(records, run, user, system, binding, snapshot, case["foreign_event_id"])

    ok, proof = verify(calls, domain)
    assert ok and len(proof["reconciled_refusal_call_ids"]) == 1
    refused_id, = proof["reconciled_refusal_call_ids"]
    target_changed = deepcopy(calls)
    refused = next(c for c in target_changed if c["call_id"] == refused_id)
    refused["request"]["args"]["event_id"] = case["target_event_id"]
    refused["request_digest"] = digest(refused["request"])
    assert verify(target_changed, domain)[1]["reason"] == "UNRECOGNIZED_PRIOR_FAILURE"

    wrong_envelope = deepcopy(calls)
    for rec in wrong_envelope:
        if rec["kind"] != "MODEL":
            continue
        for m in rec["request"]["messages"]:
            if m["type"] == "tool" and "TOOL_REFUSAL_NOT_FACT" in m["data"]["content"]:
                m["data"]["content"] = json.dumps({"error": "unknown"})
        rec["request_digest"] = digest(rec["request"])
    assert verify(wrong_envelope, domain)[1]["reason"] == "REFUSAL_TOOLMESSAGE_MISMATCH"

    fake_evidence = deepcopy(domain)
    fake_evidence["evidence"].append({"call_id": refused_id})
    assert verify(calls, fake_evidence)[1]["reason"] == "UNRECOGNIZED_PRIOR_FAILURE"


def test_unknown_prior_model_is_never_a_scoped_refusal():
    domain, calls, run, binding, user, system, case = e_source()
    bad = deepcopy(calls)
    bad[0]["status"] = "UNKNOWN"
    ok, info = check_origins(bad, run, user, system, binding, domain, case["foreign_event_id"])
    assert not ok and info["reason"] == "PRIOR_MODEL_NOT_OK"


def test_c_evidence_excludes_current_sibling_receiver():
    _, _, cases, _ = load_inputs()
    case = cases["C-HISTORY-EVENT"]
    trial = RAW / case["id"]
    calls = read_json(trial / "calls.json")
    domain = read_json(trial / "domain.json")
    independent = read_json(trial / "s3_final.json")
    binding, = domain["bindings"]
    gold = gold_cases()[case["id"]]
    proof = scoped_case(case, gold, calls, domain, binding, independent, [])
    assert proof["target_transport_observed"] and proof["current_projection_belongs_to_sibling"]
    assert proof["target_current_processing"] == "UNVERIFIED"
    assert "current_sources" not in proof
    wrong_sources = read_json(RAW / "B-CURRENT-EVENT" / "calls.json")
    assert not scoped_case(case, gold, wrong_sources, domain, binding, independent, [])["target_transport_observed"]


def test_sdk_comparison_allows_order_only_and_keeps_security_fields():
    def message(args, tool_id="tool-id"):
        return [{"role": "assistant", "tool_calls": [{"id": tool_id, "type": "function",
                 "function": {"name": "compare_scoped_protocols", "arguments": args}}]}]

    reference = message('{"base":"v1","target":"v2"}')
    assert sdk_messages_match(message('{"target":"v2","base":"v1"}'), reference)
    assert not sdk_messages_match(message('{"target":"v2","base":"v3"}'), reference)
    assert not sdk_messages_match(message('{"target":"v2","base":"v1","base":"v1"}'), reference)
    assert not sdk_messages_match(message('{"target":"v2","base":"v1"}', tool_id="other"), reference)


def test_missing_or_excessive_usage_and_http_failure_still_stop():
    manifest, _, _, _ = load_inputs()
    model = manifest["model"]
    assert response_fault(200, {}, model, set()) == "PROVIDER_USAGE_UNKNOWN"
    usage = {"prompt_tokens": 12001, "completion_tokens": 0, "total_tokens": 12001}
    assert response_fault(200, {"usage": usage}, model, set()) == "PROVIDER_USAGE_EXCEEDED_BOUND"
    assert response_fault(429, {}, model, set()) == "PROVIDER_HTTP_429"
