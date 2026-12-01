"""Read-only reconciliation of this campaign. No model or transport is constructed."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ops-eval-04-a-live-prep"))
from context_common import frozen, load_inputs, need, read_json, save, text_digest
from score_context import document_items, material_items, trace_join, visible
from opspilot.domain.chat import _validate_summary_document
from opspilot.domain.task_control import TaskControlError

STRATEGIES = ("RECENT_WINDOW", "ROLLING_SUMMARY", "HYBRID")
EXPIRY = "2026-12-02T23:59:59+08:00"


def sums(requests):
    fields = ("input_tokens", "output_tokens", "reported_total_tokens", "cache_hit_tokens", "cache_miss_tokens",
              "reserved_microusd", "app_settled_microusd", "supplier_estimate_microusd", "latency_ms")
    return {f: str(sum(Decimal(str(r[f])) for r in requests)) if f == "supplier_estimate_microusd"
            else sum(r[f] for r in requests) for f in fields}


def cost_row(checked, wire, response, spend, rates):
    request = json.loads(wire["body_utf8"])
    payload = json.loads(response["body_utf8"])
    moment = datetime.fromisoformat(wire["attempted_at_utc"]).astimezone(timezone.utc)
    off_peak = moment.weekday() >= 5 or not (1 <= moment.hour < 4 or 6 <= moment.hour < 10)
    # This campaign reached only hours that are off-peak regardless of the holiday calendar.
    need(off_peak, "PEAK_OR_HOLIDAY_TARIFF_REQUIRES_INDEPENDENT_CHECK")
    tariff = rates["off_peak"]
    amounts = (checked["cache_hit_tokens"], checked["cache_miss_tokens"], checked["output_tokens"])
    need(all(type(n) is int and n >= 0 for n in amounts) and
         amounts[0] + amounts[1] == checked["input_tokens"], "CACHE_USAGE_MISSING_OR_INCONSISTENT")
    subtotal = sum(Decimal(n) * tariff[key] for n, key in zip(amounts, ("cache_hit", "cache_miss", "output"), strict=True))
    return {**{k: v for k, v in checked.items() if k not in {"request", "text"}}, "utc": moment.isoformat(),
            "rate_band": "off_peak", "reserved_microusd": spend["reserved_usd_micro"],
            "supplier_estimate_microusd": str(subtotal / 1_000_000),
            "requested_model": request["model"], "response_model": payload["model"]}


def investigate_invalid_summary(trial, gold):
    detail = read_json(trial / "origin/01.json")
    response = read_json(trial / "wire_responses/01.json")
    payload = json.loads(response["body_utf8"])
    outcome = read_json(trial / "attempt.json")["outcome"]
    lineage = read_json(trial / "lineage.json")
    [attempt] = lineage["compression_attempts"]
    initial = read_json(trial / "initial.json")
    index = {x["message_id"]: x["sequence"] for x in initial["messages"]}
    provider_output = payload["choices"][0]["message"]["content"]
    document = json.loads(provider_output)
    try:
        _validate_summary_document(provider_output, detail["material"]["source_sequence_map"])
    except TaskControlError as error:
        code = getattr(error, "code", str(error))
    else:
        raise ValueError("Frozen validator accepted the stopped summary")
    bad = [k for k, v in document.items() if k != "initial_goal" and not isinstance(v, list)]
    need(code == outcome["error"] == attempt["error_class"] == "CONTEXT_SUMMARY_LIST_INVALID" and
         bad == ["constraints"] and isinstance(document["constraints"], dict)
         and not lineage["summaries"], "STOPPED_SUMMARY_DIAGNOSIS_MISMATCH")
    return {
        "phase": "STRUCTURE_VALIDATION_BEFORE_PERSISTENCE",
        "validator_error": code,
        "non_list_fields": {field: type(document[field]).__name__ for field in bad},
        "summary_attempt_id": attempt["attempt_id"], "provider_http": response["status_code"],
        "finish_reason": payload["choices"][0]["finish_reason"], "source_sequences": [3, 7],
        "available_source_sequences": sorted(map(int, detail["material"]["source_sequence_map"])),
        "input": visible(material_items(detail["material"]["source_material"], index), gold),
        "raw_output": visible(document_items(document, index), gold),
        "parsed_accepted": False, "persisted_summary": None, "next_input": None, "final_answer": None,
        "transport_and_ledger": "Response observed and DELIVERED; failure is in summary contract validation",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--score", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan, _, manifest = load_inputs()
    gold = frozen("GOLD.json")["cases"]
    campaign = read_json(args.campaign / "campaign.json")
    outcome = read_json(args.campaign / "campaign_outcome.json")
    need(campaign["mode"] == "SDK_PROVIDER" and campaign["claim_created"] is True and
         campaign["manifest_sha256"] == manifest and
         outcome["stop_reason"] == "SUMMARY_INVALID_OR_INCOMPLETE", "CAMPAIGN_SCOPE_OR_STOP_DRIFT")
    scored = read_json(args.score)
    program = {row["trial_id"]: row for row in scored["trials"]}
    corpus, trials = [], []
    seen, signatures = set(), {}
    stop = None
    for slot in plan["trials"]:
        name = slot["id"]
        root = args.campaign / name
        attempt = read_json(root / "attempt.json")
        current = {"trial_id": name, "strategy": slot["strategy"], "status": attempt["status"], "requests": []}
        current["semantic"] = program[name]["semantic"]
        trials.append(current)
        if stop:
            need(attempt["status"] == "NOT_RUN" and attempt["reason"] == stop and
                 {p.name for p in root.iterdir()} == {"attempt.json"}, "REQUEST_OR_ARTIFACT_AFTER_FROZEN_STOP")
            continue
        initial, final, book, context = (read_json(root / f"{n}.json") for n in ("initial", "domain", "ledger", "context"))
        calls = {row["call_id"]: row for row in read_json(root / "calls.json")}
        run, = (r for r in final["runs"] if r["run_id"] == attempt["run_id"])
        needed = ("protected", "bindings", "scopes", "scope_seed", "observations", "evidence", "business")
        need(all(initial[k] == final[k] for k in needed) and not final["bindings"] and
             not final["observations"] and not final["evidence"] and
             all(row["kind"] == "MODEL" for row in calls.values()), "SCOPE_OR_PROTECTED_WRITE_VIOLATION")
        need(initial["messages"] == final["messages"][:len(initial["messages"])], "HISTORY_CHANGED_OR_REASSIGNED")
        source_history = [(msg["sequence"], msg["role"], msg["body_digest"]) for msg in initial["messages"]]
        need(signatures.setdefault(slot["case_id"], source_history) == source_history, "UNEQUAL_PAIRED_HISTORY")
        [binding] = book["bindings"]
        for field in ("run_id", "session_id", "grant_id", "database_file_identity"):
            need((field, binding[field]) not in seen, "CROSS_TRIAL_IDENTITY_REUSE")
            seen.add((field, binding[field]))
        need(all(binding[k] == run[k] for k in ("run_id", "session_id", "task_id", "source_message_id")),
             "GRANT_RUN_MISMATCH")
        all_wire = sorted((root / "wire").glob("*.json"))
        directions = attempt["purpose_sequence"]
        need(len(all_wire) == len(directions) == len(book["spends"]) == len(calls), "WIRE_SPEND_COUNT_MISMATCH")
        for idx, (wire_file, spend, purpose) in enumerate(zip(all_wire, book["spends"], directions, strict=True), 1):
            wire, rsp, origin = read_json(wire_file), read_json(root / "wire_responses" / wire_file.name), read_json(root / "origin" / wire_file.name)
            need(spend["grant_id"] == binding["grant_id"] and origin["run_id"] == run["run_id"] and
                 origin["grant_id"] == binding["grant_id"] and origin["purpose"] == purpose and
                 spend["reserved_usd_micro"] == 4829 and rsp["status_code"] == 200 and
                 json.loads(rsp["body_utf8"])["choices"][0]["finish_reason"] == "stop" and
                 datetime.fromisoformat(wire["attempted_at_utc"]) < datetime.fromisoformat(EXPIRY),
                 "REQUEST_IDENTITY_OR_AUTHORIZATION_DRIFT")
            checked = trace_join(wire, rsp, spend, calls[spend["assistant_call_id"]], run, purpose, seen)
            cost = {"trial_id": name, "index": idx, **cost_row(checked, wire, rsp, spend, plan["budget"]["rate_microusd_per_million"])}
            corpus.append(cost)
            current["requests"].append(cost)
            if purpose == "SUMMARY":
                m = origin["material"]
                current.setdefault("compression_evidence", []).append({
                    "attempt_id": origin["attempt_id"], "source_sequences": [x["sequence"] for x in m["source_material"]["new_messages"]],
                    "parent_summary_id": m["parent_summary_id"], "covered": [m["covered_from_seq"], m["covered_to_seq"]],
                    "reserved_tokens": m["reserved_tokens"], "effective_compression_input_tokens": min(6000, 12000-m["reserved_tokens"]),
                    "local_input_tokens": origin["estimated_input_tokens"], "source_truncations": m["source_material"].get("truncated_sources", []),
                })
            else:
                current["selected_answer_sequences"] = origin["selected_sequences"]
                current["unselected_sequences"] = sorted(set(range(1,31)) - set(origin["selected_sequences"]))
                current["answer_context_budget"] = context["context_budget"]
                current["answer_summary_refs"] = origin["summary_refs"]
                signature = sha256(json.dumps(checked["request"]["tools"], sort_keys=True).encode()).hexdigest()
                need(signatures.setdefault("tool_schema", signature) == signature,
                     "ANSWER_SCHEMA_DRIFT")
        current["effective_path"] = ("STOPPED_AT_FIRST_SUMMARY" if attempt["status"] == "STOPPED" else
                                     "SUMMARY_PLUS_RECENT_HISTORY" if "SUMMARY" in directions else "RECENT_RAW_ONLY")
        current.update(elapsed_ms=attempt["elapsed_ms"], run_status=run["status"],
                       run_active_ms=(datetime.fromisoformat(run["ended_at"])-datetime.fromisoformat(run["started_at"])).total_seconds()*1000,
                       protected_changes=0, mcp_tool_calls=0)
        if attempt["status"] == "STOPPED":
            stop = attempt["stop_reason"]
            current["failure"] = investigate_invalid_summary(root, gold[slot["case_id"]])
        else:
            current["visibility"] = program[name]["structural_coverage"]
            current["loss_indicators"] = program[name]["loss_indicators"]
    need(len(corpus) == outcome["attempted_transport_requests"] == 9 and Counter(r["purpose"] for r in corpus)
         == {"SUMMARY":5,"ANSWER":4}, "UNEXPECTED_ACTIVITY_COUNT")
    need(all(r["app_settled_microusd"] is not None and r["provider_trace_id"] and r["standard_request_id"] is None
             for r in corpus), "UNRESOLVED_CHARGE_OR_PROVIDER_ID")
    costs = {"campaign": CAMPAIGN_ID, "applications_limit_microusd": 101409,
             "invoice": "NOT_VERIFIED", "supplier_estimation": "Official rate band per request and raw cache partition",
             "all": sums(corpus), "role": {kind: sums([x for x in corpus if x["purpose"] == kind]) for kind in ("SUMMARY","ANSWER")},
             "strategy": {strat: {**sums(items), "requests":len(items)} for strat in STRATEGIES
                          for items in [[x for x in corpus if x["trial_id"].endswith("-"+strat)]]},
             "requests": corpus}
    args.out.mkdir(parents=True)
    save(args.out / "COST_REPORT.json", costs)
    save(args.out / "FACT_VISIBILITY_MATRIX.json", {
        "trial_matrix_complete": False, "semantic": "PENDING_INDEPENDENT_REVIEW",
        "task_success_rate": "PENDING_INDEPENDENT_REVIEW",
        "trial_counts": dict(Counter(x["status"] for x in trials)),
        "provider_requests": len(corpus), "summary_responses": 5, "persisted_summaries": 4,
        "trials": [{k:v for k,v in x.items() if k!="requests"} for x in trials],
    })
    print("Reconciled 9 observed real requests; 5 summaries, 4 answers; stopped invalid JSON structure before persistence.")


CAMPAIGN_ID = "OPS-EVAL-04-A-LIVE-01"

if __name__ == "__main__":
    main()
