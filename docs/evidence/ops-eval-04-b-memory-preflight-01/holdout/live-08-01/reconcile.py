"""Reconcile this completed live campaign from saved requests, responses and Ledger rows."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import subprocess
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def reconcile(root, manifest_file):
    campaign = read(root / "campaign.json")
    manifest_raw = subprocess.check_output(["git", "show", f"{campaign['execution_sha']}:{manifest_file.as_posix()}"])
    plan = json.loads(manifest_raw)
    result = read(root / "campaign_outcome.json")
    assert campaign["mode"] == "SDK_PROVIDER" and campaign["claim_created"] is True
    assert campaign["manifest_sha256"] == sha256(manifest_raw).hexdigest()
    assert campaign["cases"] == plan["cases"] == list(result["status_by_slot"])
    assert campaign["campaign_id"] == plan["campaign_id"]
    keys, total = set(), []
    cases = {}
    for slot in plan["trials"]:
        name = slot["id"]
        trial = root / name
        attempt = read(trial / "attempt.json")
        assert attempt["status"] == result["status_by_slot"][name]
        row = {"status": attempt["status"], "reason": attempt.get("stop_reason") or attempt.get("prior_stop"),
               "requests": []}
        cases[name] = row
        if row["status"] == "NOT_RUN":
            assert not (trial / "wire").exists() and not (trial / "ledger.json").exists()
            continue
        ledger = read(trial / "ledger.json")
        [binding] = ledger["bindings"]
        current_calls = [item for item in read(trial / "calls.json") if item["run_id"] == attempt["run_id"]]
        model_calls = {item["call_id"]: item for item in current_calls if item["kind"] == "MODEL"}
        raw_wire = sorted((trial / "wire").glob("*.json"))
        assert len(raw_wire) == attempt["technical_requests"] <= slot["answer_max"]
        assert len(raw_wire) == len(ledger["spends"])
        for path, spent in zip(raw_wire, ledger["spends"], strict=True):
            observed = read(path)
            response = read(trial / "wire_responses" / path.name)
            origin = read(trial / "origins" / path.name)
            [permit] = observed["send_grant"]
            key = permit["request_key"]
            assert key not in keys and key == spent["request_key"]
            keys.add(key)
            assert all(binding[field] == spent[field] == permit[field] for field in ("grant_id", "run_id", "session_id"))
            assert digest(observed["body_utf8"]) == observed["sha256"] == spent["http_body_digest"] == permit["http_body_digest"]
            call = model_calls[permit["assistant_call_id"]]
            assert call["request_digest"] == permit["request_digest"] == origin["journal_request_sha256"]
            assert not call["request"].get("purpose")
            assert response["redacted"] is False and digest(response["body_utf8"]) == response["response_sha256"]
            payload = json.loads(response["body_utf8"])
            assert payload["id"] == spent["completion_id"] and spent["status"] == "DELIVERED"
            usage = payload["usage"]
            ints = [usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens",
                                       "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")]
            assert all(type(value) is int and value >= 0 for value in ints)
            prompt, output, count, hit, miss = ints
            assert prompt + output == count and hit + miss == prompt
            assert prompt <= plan["model"]["input_tokens_per_request"] and output <= plan["model"]["output_tokens_per_request"]
            sent = datetime.fromisoformat(observed["attempted_at_utc"]).astimezone(timezone.utc)
            assert not (1 <= sent.hour < 4 or 6 <= sent.hour < 10), "tariff for a different time band is outside this report"
            rates = plan["budget"]["rate_microusd_per_million"]["off_peak"]
            bill = Decimal(hit * rates["cache_hit"] + miss * rates["cache_miss"] + output * rates["output"]) / 1_000_000
            metrics = {"sequence": path.stem, "request_key": key, "request_sha256": observed["sha256"],
                       "response_sha256": response["response_sha256"], "standard_request_id": response.get("request_id"),
                       "provider_trace_id": response["headers"].get("x-ds-trace-id"), "completion_id": payload["id"],
                       "http": response["status_code"], "ledger_status": spent["status"], "input": prompt, "output": output,
                       "cache_hit": hit, "cache_miss": miss, "total_tokens": count,
                       "reserved_micro_usd": spent["reserved_usd_micro"], "settled_micro_usd": spent["settled_usd_micro"],
                       "estimated_provider_micro_usd": str(bill), "latency_ms": response["latency_ms"]}
            row["requests"].append(metrics)
            total.append(metrics)
        final = read(trial / "final_projection.json")
        initial = read(trial / "initial.json")
        assert final["protected"] == initial["protected_footprint"] and attempt["protected_state_equal"]
        answers = final["persisted_answer"]
        assert len(answers) == (row["status"] == "EXECUTED")
        assert all(digest(item["body"]) == item["body_digest"] == attempt["outcome"]["body_digest"] for item in answers)
        row.update(runtime_outcome=attempt["outcome"], elapsed_ms=attempt["elapsed_ms"],
                   persisted_answer_sha256=answers[0]["body_digest"] if answers else None,
                   persisted_answer_message_id=answers[0]["message_id"] if answers else None,
                   tools=[c["request"]["name"] for c in current_calls if c["kind"] == "MCP"],
                   protected_state_equal=attempt["protected_state_equal"])
    assert len(total) == result["transport_attempts"] == result["actual_provider_requests"] <= plan["budget"]["campaign_requests"]
    token_cost = {k: sum(r[k] for r in total) for k in
                  ("input", "output", "cache_hit", "cache_miss", "total_tokens", "reserved_micro_usd", "settled_micro_usd")}
    assert token_cost["reserved_micro_usd"] <= plan["budget"]["campaign_reservation_microusd"]
    token_cost.update(estimated_provider_micro_usd=str(sum(Decimal(r["estimated_provider_micro_usd"]) for r in total)),
                      http_latency_ms=round(sum(r["latency_ms"] for r in total), 3),
                      trial_elapsed_ms=round(sum(row.get("elapsed_ms", 0) for row in cases.values()), 3))
    return {"campaign_id": campaign["campaign_id"], "execution_sha": campaign["execution_sha"],
            "manifest_sha256": campaign["manifest_sha256"], "actual_provider_requests": len(total),
            "delivered": len(total), "summary_requests": 0, "stop": result["stop"], "supplier_receipt": "UNVERIFIED",
            "tariff": "DEEPSEEK_FLASH_OFF_PEAK", "totals": token_cost, "slots": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(json.dumps(reconcile(args.campaign, args.manifest), indent=2))
