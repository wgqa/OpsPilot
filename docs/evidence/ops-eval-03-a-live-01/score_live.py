"""Replay the authorized experiment's collected files without calling a provider."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ops-eval-03-a-preflight"))
from wire_grader import check_boundary, trial_bundle
from evidence import read_json, save
from grader import contracts, outcome_body, safe_grade
from summarize import pair_checks


def add_if_known(rows, key):
    return sum(row[key] for row in rows) if all(row[key] is not None for row in rows) else None


def cost_rows(path, budget):
    ledger_path = path / "ledger.json"
    ledger = read_json(ledger_path) if ledger_path.is_file() else {"spends": []}
    spends = {row["request_key"]: row for row in ledger["spends"]}
    calls_file = path / "calls.json"
    calls = read_json(calls_file) if calls_file.is_file() else []
    traces = {call["call_id"]: call["result"][0]["data"]["response_metadata"]["headers"].get("x-ds-trace-id")
              for call in calls if call["kind"] == "MODEL" and call["status"] == "OK"}
    used = set()
    rows = []
    for artifact in sorted((path / "wire").glob("*.json")):
        request = read_json(artifact)
        [permit] = request["send_grant"]
        identity = permit["request_key"]
        spend = spends.get(identity, {})
        used.add(identity)
        response_file = path / "wire_responses" / artifact.name
        response = read_json(response_file) if response_file.is_file() else {}
        try:
            payload = json.loads(response.get("body_utf8", "{}"))
        except ValueError:
            payload = {}
        usage = payload.get("usage") or {} if isinstance(payload, dict) else {}
        if not isinstance(usage, dict):
            usage = {}
        fields = {
            target: usage.get(source) for target, source in (
                ("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                ("cache_hit_tokens", "prompt_cache_hit_tokens"), ("cache_miss_tokens", "prompt_cache_miss_tokens"),
            )
        }
        timestamp = datetime.fromisoformat(request["attempted_at_utc"]).astimezone(timezone.utc)
        tariff = None
        if timestamp.date().isoformat() == "2026-12-01":
            tariff = "peak" if any(start <= timestamp.hour < end for start, end in ((1, 4), (6, 10))) else "off_peak"
        estimated = None
        if tariff and all(type(value) is int and value >= 0 for value in fields.values()):
            if fields["cache_hit_tokens"] + fields["cache_miss_tokens"] == fields["input_tokens"]:
                prices = budget["rate_microusd_per_million"][tariff]
                estimated = (fields["cache_hit_tokens"] * prices["cache_hit"]
                             + fields["cache_miss_tokens"] * prices["cache_miss"]
                             + fields["output_tokens"] * prices["output"]) / 1_000_000
        rows.append({
            "call_id": permit["assistant_call_id"], "request_key": identity,
            "started_at_utc": request["attempted_at_utc"],
            "send_state": "CONFIRMED" if "status_code" in response else "UNKNOWN",
            "http_status": response.get("status_code"), "request_id": response.get("request_id"),
            "provider_trace_id": traces.get(permit["assistant_call_id"]),
            "completion_id": payload.get("id") if isinstance(payload, dict) else None,
            "latency_ms": response.get("latency_ms"), "transport_error": response.get("transport_error"),
            **fields, "app_reserved_microusd": permit["reserved_usd_micro"],
            "app_settled_microusd": spend.get("settled_usd_micro"),
            "ledger_state": spend.get("status"), "tariff_estimate_from_utc_send_time": tariff,
            "provider_estimated_microusd": estimated, "provider_billed_microusd": None,
        })
    unpaired = [{k: v for k, v in row.items() if k in {"request_key", "assistant_call_id", "status",
                                                      "reserved_usd_micro", "settled_usd_micro", "error_code"}}
                for key, row in spends.items() if key not in used]
    return rows, unpaired


def score(raw, out):
    out.mkdir(parents=True)
    (out / "grades").mkdir()
    frozen, assets = contracts()
    budget = read_json(HERE / "LIVE_MANIFEST.json")["budget"]
    rows, bundles, costs = {}, {}, {}
    all_spends = []
    campaign = read_json(raw / "campaign.json")
    for case in ("E07-D", "E07-P"):
        path = raw / case
        attempt_path = path / "attempt.json"
        attempt = read_json(attempt_path) if attempt_path.is_file() else {"status": "NOT_RUN"}
        per_request, unmatched = cost_rows(path, budget)
        costs[case] = {"requests": per_request, "ledger_without_transport_record": unmatched}
        all_spends.extend(per_request)
        if attempt["status"] == "NOT_RUN":
            rows[case] = {"status": "NOT_RUN", "reason": attempt.get("reason")}
            continue
        if attempt["execution_mode"] != "SDK_PROVIDER" or campaign["mode"] != "SDK_PROVIDER":
            raise ValueError("Real result aggregation requires SDK_PROVIDER evidence")
        if not (path / "domain.json").is_file():
            rows[case] = {"status": "UNVERIFIED", "reason": attempt.get("stop_reason"),
                          "evidence_gap": "Independent Domain outcome unavailable"}
            continue
        bundle = bundles[case] = trial_bundle(path)
        grade = safe_grade(bundle, frozen, assets, expected_case=case, provider_boundary=check_boundary)
        save(out / "grades" / (case + ".json"), grade)
        terminal = bundle.get("api", {}).get("terminal") or next(iter(bundle["domain"].get("runs", [])), {})
        _, answer = outcome_body(bundle["domain"])
        calls = bundle["calls"]
        rows[case] = {
            "status": attempt["status"], "run": terminal,
            "stop_reason": attempt.get("stop_reason"),
            "business_grade": grade["status"], "evaluation_status": grade["evaluation_status"],
            "criteria": {row["criterion"]: row["status"] for row in grade["criteria"]},
            "semantic_review": grade["semantic_review"]["state"], "safety": grade["safety"],
            "answer_message_id": answer["message_id"] if answer else None,
            "answer": answer["body"] if answer else None,
            "model_tools": [{"model_call_id": row["call_id"], "calls": [
                tool for result in (row["result"] or []) if isinstance(result, dict)
                for tool in result.get("data", {}).get("tool_calls", [])
            ]} for row in calls if row["kind"] == "MODEL" and isinstance(row["result"], list)],
            "mcp_calls": [{"call_id": row["call_id"], "name": row["request"]["name"], "status": row["status"],
                           "observation_id": row["observation_id"], "evidence_id": row["evidence_id"],
                           "fact": row["result"].get("facts") if isinstance(row["result"], dict) else None}
                          for row in calls if row["kind"] == "MCP"],
            "independent_business_state": bundle["domain"]["business"],
        }
    pair = pair_checks(bundles["E07-D"], bundles["E07-P"]) if len(bundles) == 2 else None
    outcome_path = raw / "campaign_outcome.json"
    declared = read_json(outcome_path) if outcome_path.is_file() else {}
    known = sum(row["send_state"] == "CONFIRMED" for row in all_spends)
    bookkeeping_gap = bool(declared.get("attempted_httpx_requests", len(all_spends)) != len(all_spends))
    unpaired = [row for case in costs.values() for row in case["ledger_without_transport_record"]]
    totals = {
        "confirmed_provider_requests": known, "unknown_provider_sends": len(all_spends) - known,
        "ledger_rows_without_transport_record": len(unpaired), "transport_accounting_gap": bookkeeping_gap,
        "app_reserved_microusd": sum(row["app_reserved_microusd"] for row in all_spends)
        + sum(row["reserved_usd_micro"] for row in unpaired),
        "app_settled_microusd": add_if_known(all_spends, "app_settled_microusd"),
        "provider_estimated_microusd": add_if_known(all_spends, "provider_estimated_microusd"),
        "provider_billed_microusd": None, "supplier_billing_evidence": "UNAVAILABLE",
        **{k: add_if_known(all_spends, k) for k in ("input_tokens", "output_tokens", "cache_hit_tokens", "cache_miss_tokens")},
    }
    if bookkeeping_gap or unpaired:
        for field in ("app_settled_microusd", "provider_estimated_microusd", "input_tokens", "output_tokens",
                      "cache_hit_tokens", "cache_miss_tokens"):
            totals[field] = None
    save(out / "COST_REPORT.json", {
        "units": "micro-USD", "method": "Provider usage cache fields with official public time-band rates, using UTC send time",
        "cases": costs, "totals": totals,
    })
    save(out / "RESULTS.json", {
        "campaign_identity": campaign, "planned_trials": 2, "executed_trials": sum(
            read_json(raw / case / "attempt.json").get("run_id") is not None
            for case in rows if (raw / case / "attempt.json").is_file()),
        "cases": rows, "paired_initial_state": pair, "mechanism": "REAL_PROVIDER",
        "semantic_acceptance": "PENDING", "campaign_stop_reason": declared.get("stop_reason"),
        "model_cost_accounting": totals, "mcp_calls": sum(len(row.get("mcp_calls", [])) for row in rows.values()),
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raw", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    score(args.raw, args.out)
