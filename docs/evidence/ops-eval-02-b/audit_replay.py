"""Replay the immutable live Pilot and run isolated compatibility controls."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

from assets import BASE, HERE, frozen, git
from evidence import read_json, save, text_digest
from grader import outcome_body, prompt_origins
from runner import frozen_asset

LIVE = HERE.parent / "ops-eval-03-a-live-01"
sys.path.insert(0, str(HERE.parent / "ops-eval-03-a-preflight"))
from wire_grader import check_boundary, trial_bundle

CASES = ("E07-D", "E07-P")
RULE = "ops-eval-02-b/deepseek-wire-link/v1"


def archive():
    prefix = "docs/evidence/" + LIVE.name
    index = json.loads(git("show", f"{BASE}:{prefix}/RAW_SHA256.json"))["entries"]
    for name, expected in index.items():
        original = git("show", f"{BASE}:{prefix}/{name}")
        current = (LIVE / name).read_bytes()
        if original != current or len(current) != expected["bytes"] or sha256(current).hexdigest() != expected["sha256"]:
            raise ValueError(f"Historical archive mismatch: {name}")
    return index


def monitor_review(bundles):
    review = frozen("MAIN_AGENT_LIVE_REVIEW.json")
    old_results = read_json(LIVE / "RESULTS.json")
    combined = {}
    for item in review["cases"]:
        case = item["case_id"]
        bundle = bundles[case]
        _, answer = outcome_body(bundle["domain"])
        historical = old_results["cases"][case]
        original_grade = read_json(LIVE / "grades" / (case + ".json"))
        if (review["reviewed_head"] != BASE or item["attempt_id"] != bundle["attempt"]["attempt_id"]
                or item["answer_sha256"] != text_digest(answer["body"])
                or historical["answer_message_id"] != answer["message_id"]
                or historical["answer"] != answer["body"]):
            raise ValueError(f"Review identity mismatch: {case}")
        combined[case] = {
            "attempt_id": item["attempt_id"], "answer_sha256": item["answer_sha256"],
            "machine_grade_as_archived": original_grade["status"],
            "human_review_as_archived": original_grade["semantic_review"]["state"],
            "main_agent_static_semantics": item["semantic_conclusion"],
        }
    return combined


def compatibility(bundles):
    seen = {k: set() for k in ("run_id", "session_id", "task_id", "grant_id",
                              "call_id", "request_key", "provider_trace_id", "completion_id")}
    output = {}
    system_digest = json.loads(frozen_asset("FROZEN_HASHES.json"))["assistant_system_sha256"]

    def unique(values):
        for key, value in values.items():
            if not isinstance(value, str) or not value.strip():
                return f"MISSING_{key.upper()}"
            if value in seen[key]:
                return f"DUPLICATE_{key.upper()}"
            seen[key].add(value)
        return None

    try:
        for case in CASES:
            bundle = bundles[case]
            run, = bundle["domain"]["runs"]
            binding, = bundle["domain"]["bindings"]
            grant, = bundle["provider"]["ledger"]["grants"]
            user, = (m for m in bundle["domain"]["messages"] if m["role"] == "USER")
            _, answer = outcome_body(bundle["domain"])
            if bundle["attempt"]["case_id"] != case or bundle["attempt"]["run_id"] != run["run_id"]:
                return {"status": "REJECTED", "reason": "TRIAL_RUN_IDENTITY", "case": case}
            origins, detail = prompt_origins(bundle["calls"], None, run, user, system_digest,
                                              binding, bundle["domain"]["business"])
            if not origins:
                return {"status": "REJECTED", "reason": "MODEL_INPUT_ORIGIN", "case": case, "detail": detail}
            state, proof = check_boundary(bundle, run, answer)
            if state != "UNVERIFIED" or proof.get("reason") != "PROVIDER_REQUEST_ID_HEADER_MISSING":
                return {"status": "REJECTED", "reason": proof.get("reason", state), "case": case}
            rows = proof["requests"]
            requests = bundle["provider"]["requests"]
            if len(rows) != len(requests) or not rows:
                return {"status": "REJECTED", "reason": "INCOMPLETE_PROVIDER_REQUESTS", "case": case}
            reason = unique({**{k: run[k] for k in ("run_id", "session_id", "task_id")}, "grant_id": grant["grant_id"]})
            for row, request in zip(rows, requests, strict=True):
                reason = reason or unique({key: row[key] for key in
                                            ("call_id", "request_key", "provider_trace_id", "completion_id")})
                headers = request["response"]["headers"]
                transport_trace = headers.get("x-ds-trace-id")
                if transport_trace is not None and transport_trace != row["provider_trace_id"]:
                    reason = reason or "TRACE_ID_TRANSPORT_AND_SDK_MISMATCH"
                row["trace_sources"] = ["SDK", "TRANSPORT"] if transport_trace is not None else ["SDK"]
                row["request_sha256"] = request["sha256"]
                row["response_sha256"] = text_digest(request["response"]["body_utf8"])
            if reason:
                return {"status": "REJECTED", "reason": reason, "case": case}
            output[case] = {"legacy_boundary": state, "legacy_reason": proof["reason"], "requests": rows,
                            "identity": {k: run[k] for k in ("run_id", "session_id", "task_id", "source_message_id")},
                            "persisted_answer_sha256": proof["persisted_answer_sha256"]}
    except (KeyError, ValueError, TypeError, AttributeError) as error:
        return {"status": "REJECTED", "reason": "MALFORMED_OR_CROSS_TRIAL_EVIDENCE",
                "detail": f"{type(error).__name__}: {error}"}
    return {"status": "PASS_COMPATIBLE", "rule": RULE, "cases": output}


def replay_controls(bundles):
    def fields(variant, case="E07-D"):
        bundle = variant[case]
        wire = bundle["provider"]["requests"][-1]
        final_model = [c for c in bundle["calls"] if c["kind"] == "MODEL"][-1]
        return wire, final_model["result"][0]["data"]["response_metadata"]["headers"]

    def cross_trial(v):
        v["E07-P"]["provider"]["requests"][-1] = fields(v)[0]

    def changed_usage(v):
        wire, _ = fields(v)
        key = wire["send_grant"][0]["request_key"]
        spend = next(s for s in v["E07-D"]["provider"]["ledger"]["spends"] if s["request_key"] == key)
        usage = json.loads(spend["usage_json"])
        usage["input_tokens"] += 1
        spend["usage_json"] = json.dumps(usage)

    def transport_trace(v, matches):
        wire, sdk = fields(v)
        wire["response"]["headers"]["x-ds-trace-id"] = sdk["x-ds-trace-id"] if matches else "wrong-trace"

    controls = (
        ("duplicate_cross_trial_trace", lambda v: fields(v, "E07-P")[1].update(
            {"x-ds-trace-id": fields(v)[1]["x-ds-trace-id"]}), "DUPLICATE_PROVIDER_TRACE_ID"),
        ("cross_trial_wire", cross_trial, "MALFORMED_OR_CROSS_TRIAL_EVIDENCE"),
        ("altered_response_body", lambda v: fields(v)[0]["response"].update(
            body_utf8=fields(v)[0]["response"]["body_utf8"] + " "), "HTTP_RESPONSE_MISMATCH"),
        ("altered_settlement_usage", changed_usage, "PROVIDER_RESPONSE_OR_SETTLEMENT_MISMATCH"),
        ("completion_id_alone", lambda v: fields(v)[1].pop("x-ds-trace-id"), "MISSING_PROVIDER_TRACE_ID"),
        ("future_transport_trace_matches", lambda v: transport_trace(v, True), "PASS_COMPATIBLE"),
        ("future_transport_trace_mismatch", lambda v: transport_trace(v, False), "TRACE_ID_TRANSPORT_AND_SDK_MISMATCH"),
    )
    output = {}
    for name, mutate, expected in controls:
        variant = deepcopy(bundles)
        mutate(variant)
        actual = compatibility(variant)
        observed = actual.get("reason", actual["status"])
        output[name] = {"kind": "SYNTHETIC_COPY", "expected": expected, "actual": observed, "match": expected == observed}
    return output


def claim_controls(bundle):
    from opspilot.domain.s3 import receiver_sla_at_observation

    tools = {c["request"]["name"]: c for c in bundle["calls"] if c["kind"] == "MCP"}
    order = tools["get_order_status"]
    delivery = tools["get_callback_delivery"]
    receiver = tools["get_receiver_processing"]
    facts = receiver["result"]["facts"]
    event_id = facts["event_id"]
    latest = [c for c in bundle["calls"] if c["kind"] == "MODEL"][-1]
    current = latest["request"]["source_refs"]["current_run"]
    pin, = (row for row in current["business_observations"] if row["call_id"] == receiver["call_id"])
    pinned = all(pin[key] == receiver[key] for key in ("observation_id", "evidence_id"))
    sla = receiver_sla_at_observation(receiver["result"])
    scoped_event = delivery["result"]["facts"]["event_id"] == event_id
    order_facts = order["result"]["facts"]
    order_event = order_facts.get("body", {}).get("event_id") or order_facts.get("event_id")
    checks = {
        "expanded_event_attribution": ("PARTIAL", bool(scoped_event and not order_event),
           {"delivery_event": delivery["result"]["facts"]["event_id"], "receiver_event": event_id,
            "order_event": order_event, "order_call": order["call_id"]}),
        "queued_start_inference": ("PARTIAL", facts["status"] == "QUEUED" and not any(
            facts.get(field) for field in ("started_at", "processing_started_at")),
           {"receiver_state": facts["status"], "start_timestamp_observed": False, "receiver_call": receiver["call_id"]}),
        "verified_runtime_sla": ("SUPPORTED", pinned and current["run_id"] == receiver["run_id"]
                                  and pin["receiver_sla"] == sla and sla["assessment"] == "WITHIN_SLA",
           {"captured": pin["receiver_sla"], "recomputed": sla, "current_run": current["run_id"],
            "receiver_call": receiver["call_id"], "receiver_evidence": receiver["evidence_id"]}),
    }
    return {
        name: {"kind": "STRUCTURED_KNOWN_CLAIM", "expected": expected,
               "actual": expected if ok else "UNVERIFIED", "match": ok, "observed": evidence}
        for name, (expected, ok, evidence) in checks.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    index = archive()
    bundles = {case: trial_bundle(LIVE / "raw" / case) for case in CASES}
    link = compatibility(bundles)
    negatives = replay_controls(bundles)
    claims = claim_controls(bundles["E07-D"])
    save(args.out, {"protocol": RULE, "historical_files_sha256_verified": len(index),
                    "archive_anchor": BASE, "review_binding": monitor_review(bundles),
                    "provider_link": link, "synthetic_compatibility_controls": negatives,
                    "claim_controls": claims, "new_provider_requests": 0})
    succeeded = sum(r["match"] for r in [*negatives.values(), *claims.values()])
    planned = len(negatives) + len(claims)
    print(f"Archive {len(index)} hashes; compatibility {link['status']}; calibrations {succeeded}/{planned}")
    return int(link["status"] != "PASS_COMPATIBLE" or succeeded != planned)


if __name__ == "__main__":
    raise SystemExit(main())
