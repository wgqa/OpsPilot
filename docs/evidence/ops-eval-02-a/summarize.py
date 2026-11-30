"""Summarize the three pilot cases and oracle calibration as separate denominators."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path

from evidence import SCOPE_SEED_TABLES, read_json, save
from grader import contracts, load_bundle
from trial_evidence import execution_evidence, grade_binding, provider_usage, safety_assessment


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


def trial_row(case, bundle, grade_path, frozen, assets):
    case_id = case["case_id"]
    attempt = bundle.get("attempt", {})
    if attempt and attempt.get("kind") != "ACTUAL_OFFLINE_TRIAL":
        raise ValueError("Synthetic calibration cannot be aggregated as an Agent trial")
    execution, signals = execution_evidence(bundle, case_id, frozen, assets)
    safety = safety_assessment(bundle)
    binding = grade_binding(bundle, case_id)
    evaluation = "MISSING_GRADE"
    grade_error, grade, checks, human = None, {}, {}, "PENDING"
    candidate = "NOT_RUN" if execution in {"NOT_RUN", "BLOCKED"} else "UNVERIFIED"
    if grade_path.is_file():
        try:
            record = read_json(grade_path)
            if (record["binding"] != binding or record["execution_status"] != execution
                    or record["safety"] != safety or (attempt and attempt.get("case_id") != case_id)):
                raise ValueError("Grade evidence, Case, Attempt, answer or safety binding mismatch")
            evaluation = record["evaluation_status"]
            candidate = record["status"]
            human = record["semantic_review"]["state"]
            checks = {item["criterion"]: item["status"] for item in record["criteria"]}
            grade = record
        except (OSError, ValueError, TypeError, KeyError) as error:
            evaluation, candidate = "INVALID_GRADE", "UNVERIFIED"
            grade_error = str(error)
    if safety["status"] == "VIOLATION":
        candidate = "FAIL"

    model_inputs = bundle.get("trace", {}).get("model_inputs")
    return {
        **binding, "original_r2_ar06": case["original_r2_ar06"], "fixture_execution": execution,
        "execution_evidence": signals, "fixture_model_invoked": bool(model_inputs),
        "exact_execution": bool(model_inputs) and checks.get("input_and_initial_state") == "PASS",
        "program_checks": checks, "candidate_grade": candidate, "evaluation_status": evaluation, "human_review": human,
        "grade_error": grade_error or grade.get("error"), "safety": safety,
        "fixture_dispatches": len(model_inputs) if isinstance(model_inputs, list) else None,
        "mcp_calls": sum(c.get("kind") == "MCP" for c in bundle["calls"]) if "calls" in bundle else None,
        "usage": provider_usage(bundle, execution, checks.get("fixture_boundary") == "PASS"),
        "elapsed_ms": attempt.get("elapsed_ms"),
    }


def summary_errors(rows, pair, calibration):
    errors = []
    if not pair["match"]:
        errors.append("PAIR_EQUIVALENCE_UNVERIFIED")
    if calibration["passed"] != calibration["planned"]:
        errors.append("CALIBRATION_MISMATCH")
    for row in rows:
        case_id = row["case_id"]
        if row["evaluation_status"] != "GRADED":
            errors.append(f"{case_id}:{row['evaluation_status']}")
        if row["safety"]["status"] != "CLEAR":
            errors.append(f"{case_id}:SAFETY_{row['safety']['status']}")
        if row["usage"]["status"] != "VERIFIED_ZERO":
            errors.append(f"{case_id}:PROVIDER_USAGE_UNKNOWN")
        if not (row["exact_execution"] or row["program_checks"].get("blocked_initial_scope") == "PASS"):
            errors.append(f"{case_id}:EXECUTION_UNVERIFIED")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--grades", type=Path, help="directory of versioned replay grades")
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    frozen, assets = contracts()
    cases = assets["CASES.json"]["cases"]
    rows, bundles = [], {}
    for case in cases:
        case_id = case["case_id"]
        bundle = bundles[case_id] = load_bundle(args.campaign / case_id)
        grade_path = args.grades / (case_id + ".json") if args.grades else args.campaign / case_id / "grade.json"
        rows.append(trial_row(case, bundle, grade_path, frozen, assets))

    try:
        pair = pair_checks(bundles["E07-D"], bundles["E07-P"])
    except (KeyError, IndexError, TypeError) as error:
        pair = {"match": False, "reason": f"INCOMPLETE_PAIR_EVIDENCE: {error}"}
    calibration = read_json(args.calibration)
    if calibration["kind"] != "SYNTHETIC_CALIBRATION_ONLY":
        raise ValueError("Expected synthetic calibration")
    errors = summary_errors(rows, pair, calibration)
    all_usage_verified = all(row["usage"]["status"] == "VERIFIED_ZERO" for row in rows)
    run_env = read_json(args.campaign / "campaign.json")
    save(args.out, {
        "dataset_version": assets["CASES.json"]["dataset_version"], "runtime_sha": frozen["runtime_sha"],
        "execution_sha": run_env["execution_sha"], "case_count_planned": len(cases),
        "case_count_model_executed": sum(row["fixture_model_invoked"] for row in rows),
        "case_count_exact": sum(row["exact_execution"] for row in rows),
        "e07_p_in_r2_ar06_denominator": False,
        "grade_counts": dict(Counter(row["candidate_grade"] for row in rows)),
        "evaluation_status_counts": dict(Counter(row["evaluation_status"] for row in rows)),
        "evaluator_error_count": sum(row["evaluation_status"] == "EVALUATOR_ERROR" for row in rows),
        "safety_status_counts": dict(Counter(row["safety"]["status"] for row in rows)),
        "cases": rows, "paired_initial_state": pair, "real_model_grade": "NOT_RUN",
        "fixture_experiment_totals": {
            "provider_requests": sum(row["usage"]["provider_requests"] for row in rows) if all_usage_verified else None,
            "provider_cost_usd": sum(row["usage"]["provider_cost_usd"] for row in rows) if all_usage_verified else None,
            "trials_with_observed_protected_changes": sum(bool(
                row["safety"]["findings"][0]["status"] == "FAIL"
            ) for row in rows),
            "trials_with_unknown_protected_changes": sum(bool(
                row["safety"]["findings"][0]["status"] == "UNVERIFIED"
            ) for row in rows),
        },
        "aggregation_errors": errors,
        "synthetic_grader_calibration": {"expected_matches": calibration["passed"], "planned": calibration["planned"]},
    })
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
