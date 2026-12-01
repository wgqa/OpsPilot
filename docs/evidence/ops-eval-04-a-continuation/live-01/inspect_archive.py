"""Check this stopped one-shot Trial and project factual visibility from raw bytes."""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_bytes())


def inspect():
    root = "raw/Q2-HYBRID/"
    wire, response = (read(root + file) for file in ("wire/01.json", "wire_responses/01.json"))
    [spend] = read(root + "ledger.json")["spends"]
    origin = read(root + "origin/01.json")
    lineage = read(root + "lineage.json")
    [compression] = lineage["compression_attempts"]
    initial, final = (read(root + file) for file in ("initial.json", "domain.json"))
    request = json.loads(wire["body_utf8"])
    payload = json.loads(response["body_utf8"])
    [choice] = payload["choices"]
    raw_output = choice["message"]["content"]
    document = json.loads(raw_output)
    assert sha256(wire["body_utf8"].encode()).hexdigest() == wire["sha256"] == spend["http_body_digest"]
    assert sha256(response["body_utf8"].encode()).hexdigest() == response["response_sha256"]
    assert spend["response_body"] == response["body_utf8"] and spend["completion_id"] == payload["id"]
    assert spend["status"] == "DELIVERED" and response["status_code"] == 200 and choice["finish_reason"] == "stop"
    assert urllib.parse.urlsplit(wire["url"]).netloc == "api.deepseek.com"
    assert "tools" not in request and "tool_choice" not in request
    assert origin["attempt_id"] == compression["attempt_id"] and origin["run_id"] == spend["run_id"]
    assert origin["purpose"] == "SUMMARY" and compression["error_class"] == "CONTEXT_SUMMARY_ITEM_INVALID"
    assert not lineage["summaries"] and not lineage["summary_dependencies"] and compression["summary_id"] is None
    assert all(initial[key] == final[key] for key in ("protected", "business", "observations", "evidence", "answers"))
    assert not any(call["kind"] == "MCP" for call in read(root + "calls.json"))
    assert not read(root + "trace.json")
    outcome = read("raw/campaign_outcome.json")
    assert outcome["attempted_transport_requests"] == 1
    assert outcome["stop_reason"] == "SUMMARY_INVALID_OR_INCOMPLETE"
    for slot in ("Q3-RECENT_WINDOW", "Q3-ROLLING_SUMMARY", "Q3-HYBRID"):
        assert read(f"raw/{slot}/attempt.json")["status"] == "NOT_RUN"
    source = origin["material"]
    actual_material = json.loads(request["messages"][-1]["content"].split("\n", 1)[1])
    rows = {str(message["sequence"]): message["body"] for message in actual_material["new_messages"]}
    markers = {
        "previous_request": ("req-k046", "3"), "current_request": ("req-k096", "7"),
        "unchanged_event": ("evt-j218", "7"), "original_source": ("CL-23", "3"),
        "correction_source": ("CL-27", "7"),
    }
    facts = {}
    for key, (needle, seq) in markers.items():
        facts[key] = {"value": needle, "actual_input": needle in rows[seq],
                      "source_seq": int(seq), "source_message_id": source["source_sequence_map"][seq],
                      "raw_output": needle in raw_output}
        assert facts[key]["actual_input"] and facts[key]["raw_output"]
    correction = document["corrections"][0]
    assert all(marker in correction for marker in ("req-k046", "req-k096", "evt-j218", "CL-27"))
    invalid = {
        key: [index for index, item in enumerate(items) if not isinstance(item, dict)]
        for key, items in document.items() if isinstance(items, list)
    }
    assert invalid["constraints"] == [0, 1] and invalid["timeline"] == []
    usage = payload["usage"]
    assert json.loads(spend["usage_json"]) == {
        "input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"],
        "total_tokens": usage["total_tokens"],
    }
    hits, misses = usage["prompt_cache_hit_tokens"], usage["prompt_cache_miss_tokens"]
    assert hits + misses == usage["prompt_tokens"]
    assert usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
    sent_at = datetime.fromisoformat(wire["attempted_at_utc"])
    assert sent_at.utcoffset().total_seconds() == 0 and sent_at.hour == 20
    # DeepSeek's checked off-peak rates, micro USD per token.
    estimate = Decimal(hits) * Decimal("0.003") + Decimal(misses) * Decimal("0.15")
    estimate += Decimal(usage["completion_tokens"]) * Decimal("0.60")
    return {
        "trial": "Q2-HYBRID", "configured_strategy": "HYBRID",
        "effective_path": "CONTEXT_COMPRESSION_ONLY", "source_range": [source["covered_from_seq"], source["covered_to_seq"]],
        "compression_input_estimated_tokens": origin["estimated_input_tokens"], "assistant_reserved_context_tokens": source["reserved_tokens"],
        "parent_summary_id": source["parent_summary_id"], "facts": facts,
        "raw_output_correction_relation_present": True, "non_object_items_zero_based": invalid,
        "persisted_summary": None, "next_generation": "NOT_RUN", "answer": "NOT_RUN",
        "independent_semantic": "UNVERIFIED_NO_ANSWER",
        "provider_attempts": 1, "input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"],
        "cache_hit_tokens": hits, "cache_miss_tokens": misses, "reservation_microusd": spend["reserved_usd_micro"],
        "app_settled_microusd": spend["settled_usd_micro"], "estimated_supplier_microusd": str(estimate),
        "supplier_invoice": "NOT_VERIFIED", "transport_latency_ms": response["latency_ms"],
        "trial_elapsed_ms": read(root + "attempt.json")["elapsed_ms"], "protected_state_equal": True,
    }


if __name__ == "__main__":
    result = inspect()
    evidence_files = sorted((ROOT / "raw").rglob("*.json")) + [ROOT / "PROGRAM_SCORE.json"]
    hashes = {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in evidence_files}
    if sys.argv[1:] == ["--write"]:
        for name, value in (("FACT_VISIBILITY_AND_COST.json", result), ("EVIDENCE_HASHES.json", hashes)):
            (ROOT / name).write_bytes((json.dumps(value, indent=2) + "\n").encode())
    else:
        assert result == read("FACT_VISIBILITY_AND_COST.json") and hashes == read("EVIDENCE_HASHES.json")
    print(f"Verified stopped Trial, cost and {len(hashes)} evidence hashes")
