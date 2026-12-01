"""Regrade the single new Mock trial and reconcile its identity with frozen evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from run_hf01 import BASE, CASE, IDENTITY, PARENT_STAGE, RUNTIME, hf_contract
from evidence import read_json, save
from grade import assess
from grader import outcome_body
from inputs import load_inputs, gold_cases
from runner import git
from transport import sdk_messages_match
from wire_grader import trial_bundle

from langchain_core.messages import messages_from_dict
from langchain_openai.chat_models.base import _convert_message_to_dict


def verify_parent():
    def archived(path):
        return git("show", f"{BASE}:{PARENT_STAGE}/{path}")

    index = json.loads(archived("RAW_SHA256.json"))["entries"]
    for path, expected in index.items():
        raw = archived(path)
        if (len(raw), sha256(raw).hexdigest()) != (expected["bytes"], expected["sha256"]):
            raise ValueError(f"Parent evidence digest mismatch: {path}")
    saved = json.loads(archived("MOCK_PREFLIGHT_RESULTS.json"))["cases"]
    review = hf_contract("MAIN_AGENT_MOCK_REVIEW.json")
    if review["source"] != "MAIN_AGENT_REVIEW" or review["reviewed_head"] != BASE:
        raise ValueError("Invalid main-agent review identity")
    for row in review["cases"]:
        case = row["case_id"]
        prefix = "raw/campaign-02/" + case
        attempt = json.loads(archived(prefix + "/attempt.json"))
        answer_link, answer = outcome_body(json.loads(archived(prefix + "/domain.json")))
        if not (saved[case]["readiness"] == "READY" and row["conclusion"] == "PASS"
                and row["attempt_id"] == saved[case]["attempt_id"] == attempt["attempt_id"]
                and row["run_id"] == attempt["run_id"] == answer_link["run_id"]
                and row["answer_message_id"] == answer["message_id"]
                and row["answer_sha256"] == answer_link["body_digest"]
                == sha256(answer["body"].encode()).hexdigest()):
            raise ValueError(f"Archived answer and independent review disagree: {case}")
    return saved, len(index)


def wire_proof(trial):
    bundle = trial_bundle(trial)
    attempt, domain = (bundle[key] for key in ("attempt", "domain"))
    run, = domain["runs"]
    user, = (item for item in domain["messages"] if item["role"] == "USER")
    command, = domain["commands"]
    owner, = domain["session"]
    book = bundle["provider"]["ledger"]
    [binding], [grant], [pool] = (book[key] for key in ("bindings", "grants", "pools"))
    row_counts = (book["spends"], bundle["provider"]["requests"])
    by_key = {row["request_key"]: row for row in book["spends"]}
    model_calls = {call["call_id"]: call for call in bundle["calls"] if call["kind"] == "MODEL"}
    call_names = [c["request"]["name"] for c in bundle["calls"] if c["kind"] == "MCP" and c["status"] == "OK"]
    proof = []
    for request in bundle["provider"]["requests"]:
        permit, = request["send_grant"]
        spend = by_key[permit["request_key"]]
        call = model_calls[permit["assistant_call_id"]]
        outgoing = json.loads(request["body_utf8"])["messages"]
        journal = [_convert_message_to_dict(m) for m in messages_from_dict(call["request"]["messages"])]
        allowed_reordering = sdk_messages_match(outgoing, journal)
        exact_digest = sha256(request["body_utf8"].encode()).hexdigest()
        same_binding = (
            permit["status"] == "SEND_GRANTED" and spend["status"] == "DELIVERED"
            and spend["run_id"] == call["run_id"] == run["run_id"]
            and spend["session_id"] == run["session_id"] and spend["source_message_id"] == user["message_id"]
            and spend["grant_id"] == binding["grant_id"] == grant["grant_id"]
            and spend["reserved_usd_micro"] == permit["reserved_usd_micro"] == 6058
        )
        proof.append({
            "call_id": call["call_id"], "request_key": permit["request_key"],
            "sha256": exact_digest, "matches_signed_raw_bytes": exact_digest == request["sha256"]
            == permit["http_body_digest"] == spend["http_body_digest"],
            "authorized_and_settled": same_binding,
            "same_typed_arguments": allowed_reordering,
            "requires_argument_normalization": allowed_reordering and outgoing != journal,
        })
    original = hf_contract("PARENT_A_FAILURE.json")
    authority = read_json(trial / "knowledge_authority.json")
    original_grant = original["historical_grant_id"]
    distinct = (attempt["attempt_id"] == f"{IDENTITY}/{CASE}" != original["attempt_id"]
                and run["run_id"] != original["run_id"] and run["session_id"] != original["session_id"]
                and binding["grant_id"] != original_grant)
    unbound = (
        not domain["bindings"] and binding["task_id"] is run["task_id"] is user["task_id"] is attempt["order_id"] is None
        and owner["owner_id"] == command["actor_id"] == authority["actor_id"] == "support-a"
        and owner["tenant_id"] == command["tenant_id"] == authority["tenant_id"] == "tenant-a"
        and owner["session_id"] == run["session_id"] == authority["session_id"] == binding["session_id"]
        and authority["project_id"] == "orders-callback" and type(authority["grant_version"]) is int
        and run["source_message_id"] == user["message_id"] == binding["source_message_id"]
        and pool["total_limit_usd_micro"] == 48464
        and grant["max_input_tokens"] == 12000 and grant["max_output_tokens"] == 2048
    )
    evidence = {
        "distinct_trial_identity": distinct, "unbound_session_actor_scope_grant": unbound,
        "wire_ledger_cardinality": 0 < len(proof) == len(model_calls) == len(row_counts[0]) == len(row_counts[1]) <= 8,
        "all_raw_hashes_match": bool(proof) and all(r["matches_signed_raw_bytes"] for r in proof),
        "all_authorized_and_settled": bool(proof) and all(r["authorized_and_settled"] for r in proof),
        "actual_argument_reordering_observed": any(r["requires_argument_normalization"] for r in proof),
        "all_expected_mcp_evidence": {"list_scoped_protocol_documents", "compare_scoped_protocols",
                                      "read_scoped_protocol_excerpt"} <= set(call_names),
        "orders_write_delta": read_json(trial / "s3_initial.json") != read_json(trial / "s3_final.json"),
    }
    return {"checks": evidence, "mcp_tools": call_names, "request_proofs": proof, "knowledge_authority": authority}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    manifest, _, cases, system = load_inputs()
    old, historical_files = verify_parent()
    attempt = read_json(args.trial / "attempt.json")
    assessment, supplementary = None, None
    if not attempt["stop_reason"]:
        assessment = assess(args.trial, cases[CASE], gold_cases()[CASE], system["assistant_system_sha256"], manifest["model"])
        supplementary = wire_proof(args.trial)
    accepted = bool(
        assessment and supplementary and assessment["readiness"] == "READY"
        and all(value for key, value in supplementary["checks"].items() if key != "orders_write_delta")
        and not supplementary["checks"]["orders_write_delta"]
    )
    candidates = [case for case in manifest["cases"] if case != CASE or accepted]
    ready = {case: {"status": old[case]["readiness"], "evidence": "IMMUTABLE_PARENT_MOCK_REVIEW"}
             for case in candidates if case != CASE}
    ready[CASE] = {"status": "READY" if accepted else "BLOCKED", "evidence": "NEW_HF01_SINGLE_MOCK_TRIAL"}
    save(args.out, {
        "status": "READY_FOR_LIVE_AUTHORIZATION", "candidate_only": True,
        "runtime_base": RUNTIME, "development_base": BASE, "cases": ready, "proposed_live_cases": candidates,
        "original_A": hf_contract("PARENT_A_FAILURE.json"), "A_HF01_attempt": attempt,
        "independent_program_assessment": assessment, "supplementary_A_evidence": supplementary,
        "parent_evidence_files_verified": historical_files,
        "new_mock_trials": 1, "new_mock_requests": attempt["model_requests"],
        "other_trials_rerun": 0, "provider_requests": 0, "actual_provider_cost_usd": 0, "production_writes": 0,
        "real_model_semantics": "NOT_RUN", "live_send_enabled": False,
        "proposed_max_requests": len(candidates) * manifest["budget"]["provider_requests_per_trial"],
        "proposed_max_reservation_microusd": len(candidates) * manifest["budget"]["pool_microusd_per_trial"],
    })
    print(f"A HF01 {'READY' if accepted else 'BLOCKED'}; {len(candidates)} proposed cases; "
          f"{attempt['model_requests']} new mock requests; {historical_files} historical hashes")
    return int(not accepted)


if __name__ == "__main__":
    raise SystemExit(main())
