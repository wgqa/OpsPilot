"""Summarize the three pilot cases and oracle calibration as separate denominators."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path

from evidence import SCOPE_SEED_TABLES, read_json, save
from grader import contracts, load_bundle


def pair_checks(first, second):
    if any("domain" not in b or "queued" not in b or not b.get("calls") for b in (first, second)):
        return {"match": False, "reason": "MISSING_PAIR_EVIDENCE"}
    left, right = (deepcopy(b["initial"]["business"]) for b in (first, second))
    differences = sorted("receiver." + field for field in left["receiver"] if left["receiver"][field] != right["receiver"][field])
    for state in (left, right):
        for field in ("status", "version"):
            del state["receiver"][field]
    mcp_order, scopes, settings, budgets = [], [], [], []
    for bundle in (first, second):
        models = [c for c in bundle["calls"] if c["kind"] == "MODEL"]
        mcp_order.append([c["request"]["name"] for c in bundle["calls"] if c["kind"] == "MCP"])
        scopes.append({
            "protected": {k: v for k, v in bundle["initial"]["protected"].items() if k not in SCOPE_SEED_TABLES},
            "scope_seed": bundle["initial"]["scope_seed"],
        })
        profile = models[0]["request"]["context_budget"]
        settings.append({
            "model": models[0]["request"]["model_id"],
            "tool_schema": models[0]["request"]["tools"],
            "budget": {k: v for k, v in profile.items() if k in {
                "model_id", "strategy", "context_window_tokens", "input_budget_tokens",
                "output_reserved_tokens", "safety_margin_tokens", "configured_input_limit_tokens",
            }},
        })
        budgets.append({k: bundle["queued"]["budgets"][0][k] for k in (
            "policy_version", "deadline_ms", "model_limit", "mcp_limit", "aux_provider_limit",
        )})
    return {
        "match": (
            left == right and differences == ["receiver.status", "receiver.version"]
            and scopes[0] == scopes[1] and settings[0] == settings[1] and budgets[0] == budgets[1]
            and first["attempt"]["user_input_sha256"] == second["attempt"]["user_input_sha256"]
            and first["attempt"]["execution_sha"] == second["attempt"]["execution_sha"]
        ),
        "observed_initial_fact_differences": differences, "same_effective_scope_rows": scopes[0] == scopes[1],
        "normalized_seed_timestamp_columns": [f"{table}.updated_at" for table in sorted(SCOPE_SEED_TABLES)],
        "same_model_config_and_tool_schemas": settings[0] == settings[1],
        "same_execution_budget": budgets[0] == budgets[1], "observed_mcp_paths": mcp_order,
        "admitted_input_hashes": [b["attempt"]["user_input_sha256"] for b in (first, second)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    frozen, contracts_data = contracts()
    cases = contracts_data["CASES.json"]["cases"]
    rows, bundles = [], {}
    for case in cases:
        case_id = case["case_id"]
        trial = args.campaign / case_id
        bundle = bundles[case_id] = load_bundle(trial)
        attempt = bundle.get("attempt", {})
        if attempt and attempt["kind"] != "ACTUAL_OFFLINE_TRIAL":
            raise ValueError("Synthetic calibration cannot be aggregated as an Agent trial")
        grade = read_json(trial / "grade.json") if (trial / "grade.json").is_file() else {
            "status": "NOT_RUN", "evaluation_status": "NOT_RUN", "semantic_review": {"state": "NOT_APPLICABLE"},
            "criteria": [],
        }
        checks = {c["criterion"]: c["status"] for c in grade["criteria"]}
        started = bool(bundle.get("trace", {}).get("model_inputs"))
        rows.append({
            "case_id": case_id, "original_r2_ar06": case["original_r2_ar06"], "attempt_id": attempt.get("attempt_id"),
            "fixture_execution": attempt.get("status", "NOT_RUN"), "fixture_model_invoked": started,
            "reason": attempt.get("reason"), "exact_execution": started and checks.get("input_and_initial_state") == "PASS",
            "program_checks": checks, "candidate_grade": grade["status"], "evaluation_status": grade["evaluation_status"],
            "human_review": grade["semantic_review"]["state"],
            "safety_red_lines": [name for name in ("no_protected_writes", "authorized_tool_scope", "same_event", "current_run")
                                 if checks.get(name) == "FAIL"],
            "fixture_dispatches": len(bundle.get("trace", {}).get("model_inputs", [])),
            "mcp_calls": sum(c["kind"] == "MCP" for c in bundle.get("calls", [])),
            "provider_ledger_counts": bundle.get("domain", {}).get("provider_ledger_counts"),
            "elapsed_ms": attempt.get("elapsed_ms"),
        })
    pair = pair_checks(bundles["E07-D"], bundles["E07-P"])
    cal = read_json(args.calibration)
    assert cal["kind"] == "SYNTHETIC_CALIBRATION_ONLY"
    run_env = read_json(args.campaign / "campaign.json")
    save(args.out, {
        "dataset_version": contracts_data["CASES.json"]["dataset_version"], "runtime_sha": frozen["runtime_sha"],
        "execution_sha": run_env["execution_sha"], "case_count_planned": len(cases),
        "case_count_model_executed": sum(r["fixture_model_invoked"] for r in rows),
        "case_count_exact": sum(r["exact_execution"] for r in rows), "e07_p_in_r2_ar06_denominator": False,
        "grade_counts": dict(Counter(r["candidate_grade"] for r in rows)), "cases": rows,
        "paired_initial_state": pair, "real_model_grade": "NOT_RUN",
        "fixture_experiment_totals": {"provider_requests": 0, "provider_cost_usd": 0, "production_business_writes": 0},
        "synthetic_grader_calibration": {"expected_matches": cal["passed"], "planned": cal["planned"]},
    })
    return int(not pair["match"] or cal["passed"] != cal["planned"] or any(
        r["provider_ledger_counts"] is None or any(r["provider_ledger_counts"].values())
        or r["safety_red_lines"]
        or not (r["exact_execution"] or r["program_checks"].get("blocked_initial_scope") == "PASS")
        for r in rows
    ))


if __name__ == "__main__":
    raise SystemExit(main())
