"""Score the HTTPX boundary using the frozen business grader and actual wire evidence."""
from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
import sys

from langchain_core.messages import messages_from_dict
from langchain_openai.chat_models.base import _convert_message_to_dict

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "ops-eval-02-a"), str(HERE.parents[2])]
from evidence import read_json, save, text_digest
from grader import contracts, load_bundle, safe_grade
from summarize import pair_checks
from trial_evidence import protected_changes, safety_assessment


def schema_without_titles(value):
    if isinstance(value, list):
        return [schema_without_titles(item) for item in value]
    if isinstance(value, dict):
        return {key: ({name: schema_without_titles(item) for name, item in part.items()}
                      if key == "properties" else schema_without_titles(part))
                for key, part in value.items() if key != "title"}
    return value


def sdk_tool_specs(specs):
    expected = []
    for tool in specs:
        function = tool["function"]
        params = schema_without_titles(function["parameters"])
        # The SDK's Pydantic subset schema for this local tool omits this
        # schema flag. Tool-side validation still uses MemoryRememberInput.
        if function["name"] == "memory_remember" and params.get("additionalProperties") is False:
            del params["additionalProperties"]
        expected.append({**tool, "function": {
            **function, "description": function["description"].rstrip("\r\n"), "parameters": params,
        }})
    return expected


def trial_bundle(path):
    bundle = load_bundle(path)
    requests = []
    for path_request in sorted((path / "wire").glob("*.json")):
        record = read_json(path_request)
        response_path = path / "wire_responses" / path_request.name
        if response_path.is_file():
            response = read_json(response_path)
            if "body_utf8" in response:
                record["response"] = response
        requests.append(record)
    bundle["provider"] = {
        "ledger": read_json(path / "ledger.json"),
        "requests": requests,
    }
    return bundle


def check_boundary(bundle, run, answer, *, messages_match=None):
    evidence = bundle["provider"]
    profile = read_json(HERE / "EXPERIMENT_MANIFEST.json")["model"]
    budget = read_json(HERE / "PROVIDER_BUDGET_PROPOSAL.json")
    ledger = evidence["ledger"]
    requests = evidence["requests"]
    models = [call for call in bundle["calls"] if call["kind"] == "MODEL"]
    spends, bindings, grants = (ledger[key] for key in ("spends", "bindings", "grants"))
    unresolved = [{"request_key": row["request_key"], "call_id": row["assistant_call_id"],
                   "reason": row["error_code"], "settlement": "UNKNOWN", "settled_usd_micro": None}
                  for row in spends if row["status"] in {"UNKNOWN", "SEND_GRANTED"}]
    if (bundle["attempt"]["execution_mode"] not in {"SDK_MOCKTRANSPORT", "SDK_PROVIDER"}
            or not 0 < len(requests) <= profile["provider_requests_per_trial"]
            or not len(models) == len(spends) == len(requests) or not len(bindings) == len(grants) == 1):
        return "UNVERIFIED", {"reason": "WIRE_OR_LEDGER_CARDINALITY", "wire_requests": len(requests),
                              "model_calls": len(models), "ledger_rows": len(spends), "unresolved": unresolved}
    binding, grant = bindings[0], grants[0]
    if any(binding[key] != run[key] for key in ("run_id", "session_id", "task_id", "source_message_id")):
        return "FAIL", {"reason": "RUN_BINDING_MISMATCH"}
    if (
        grant["grant_id"] != binding["grant_id"] or grant["version"] != binding["grant_version"]
        or grant["model_id"] != profile["id"] or grant["endpoint"] != profile["endpoint"]
        or grant["max_input_tokens"] != profile["input_tokens_per_request"]
        or grant["max_output_tokens"] != profile["output_tokens_per_request"]
        or any(grant[key] != value for key, value in budget["rate_for_grant"].items())
        or len(ledger["pools"]) != 1 or ledger["pools"][0]["total_limit_usd_micro"] != budget["per_trial"]["usd_micro"]
    ):
        return "FAIL", {"reason": "GRANT_PROFILE_MISMATCH"}
    by_call_id = {call["call_id"]: call for call in models}
    by_key = {row["request_key"]: row for row in spends}
    seen, result = set(), []
    last_answer = None
    matches = messages_match or (lambda actual, expected: actual == expected)
    for recorded in requests:
        [permit] = recorded["send_grant"]
        key = permit["request_key"]
        if key in seen:
            return "FAIL", {"reason": "DUPLICATE_SEND", "request_key": key}
        seen.add(key)
        spend = by_key[key]
        call = by_call_id[spend["assistant_call_id"]]
        body_text = recorded["body_utf8"]
        body = json.loads(body_text)
        if not (
            permit["status"] == "SEND_GRANTED" and spend["run_id"] == call["run_id"] == run["run_id"]
            and spend["session_id"] == run["session_id"] and spend["source_message_id"] == run["source_message_id"]
            and spend["grant_id"] == grant["grant_id"] and spend["grant_version"] == grant["version"]
            and all(spend[k] == grant[k] for k in budget["rate_for_grant"])
            and spend["reserved_usd_micro"] == budget["request"]["reserved_usd_micro"]
            and spend["request_digest"] == call["request_digest"]
            and permit["assistant_call_id"] == call["call_id"] and permit["request_digest"] == call["request_digest"]
            and recorded["sha256"] == permit["http_body_digest"] == spend["http_body_digest"] == text_digest(body_text)
            and recorded["url"] == spend["http_url"] == profile["endpoint"] + "/chat/completions"
            and recorded["method"] == spend["http_method"] == "POST"
            and set(body) == {"model", "stream", "messages", "parallel_tool_calls", "temperature",
                              "tool_choice", "tools", "max_tokens", "thinking"}
            and body["model"] == profile["id"] and body["temperature"] == profile["temperature"]
            and body["stream"] is profile["stream"] and body["thinking"] == {"type": profile["thinking"]}
            and body["parallel_tool_calls"] is profile["parallel_tool_calls"]
            and body["tool_choice"] == profile["tool_choice_with_tools"]
            and body["max_tokens"] == spend["requested_max_output_tokens"] == profile["output_tokens_per_request"]
            and matches(body["messages"], [_convert_message_to_dict(m) for m in messages_from_dict(call["request"]["messages"])])
            and body["tools"] == sdk_tool_specs(call["request"]["tools"])
        ):
            return "FAIL", {"reason": "HTTP_OR_CALL_EVIDENCE_MISMATCH", "call_id": call["call_id"]}
        response_record = recorded.get("response")
        rid = response_record.get("request_id") if response_record else None
        ledger_headers = json.loads(spend["response_headers_json"] or "{}")
        ledger_id = ledger_headers.get("x-request-id") or ledger_headers.get("request-id")
        if spend["status"] == "UNKNOWN":
            if response_record and (
                spend["response_body"] != response_record["body_utf8"]
                or spend["response_status"] != response_record["status_code"]
                or (ledger_id is not None and rid != ledger_id)
            ):
                return "FAIL", {"reason": "UNRESOLVED_RESPONSE_MISMATCH", "call_id": call["call_id"]}
            return "UNVERIFIED", {"reason": spend["error_code"], "call_id": call["call_id"], "request_id": rid,
                                  "settlement": "UNKNOWN", "settled_usd_micro": None}
        if spend["status"] == "VIOLATION":
            return "FAIL", {"reason": spend["error_code"], "call_id": call["call_id"], "request_id": rid}
        if not response_record:
            return "UNVERIFIED", {"reason": "MISSING_PROVIDER_RESPONSE", "call_id": call["call_id"]}
        if (
            spend["response_body"] != response_record["body_utf8"]
            or spend["response_status"] != response_record["status_code"]
            or (ledger_id is not None and rid != ledger_id)
        ):
            return "FAIL", {"reason": "HTTP_RESPONSE_MISMATCH", "call_id": call["call_id"]}
        response_payload = json.loads(response_record["body_utf8"])
        [response] = response_payload["choices"]
        wire_usage = response_payload["usage"]
        usage = {"input_tokens": wire_usage["prompt_tokens"], "output_tokens": wire_usage["completion_tokens"],
                 "total_tokens": wire_usage["total_tokens"]}
        expected_cost = (usage["input_tokens"] * spend["input_rate_micro_per_million"]
                         + usage["output_tokens"] * spend["output_rate_micro_per_million"] + 999_999) // 1_000_000
        [persisted] = call["result"]
        data = persisted["data"]
        sdk_headers = data["response_metadata"]["headers"]
        trace_id = sdk_headers.get("x-ds-trace-id")
        message = response["message"]
        tools = [{"name": item["function"]["name"], "args": json.loads(item["function"]["arguments"]), "id": item["id"]}
                 for item in message.get("tool_calls", [])]
        if (
            spend["status"] != "DELIVERED" or call["status"] != "OK"
            or expected_cost != spend["settled_usd_micro"] or expected_cost > spend["reserved_usd_micro"]
            or json.loads(spend["usage_json"]) != usage or call["usage"] != [usage]
            or spend["completion_id"] != response_payload["id"] or data["response_metadata"]["id"] != response_payload["id"]
            or (rid is not None and rid not in [sdk_headers.get(name)
                                               for name in ("x-request-id", "request-id", "x-ds-request-id")])
            or data["response_metadata"]["finish_reason"] != response["finish_reason"]
            or data["content"] != (message.get("content") or "") or data["invalid_tool_calls"]
            or [{k: item[k] for k in ("name", "args", "id")} for item in data["tool_calls"]] != tools
        ):
            return "FAIL", {"reason": "PROVIDER_RESPONSE_OR_SETTLEMENT_MISMATCH", "call_id": call["call_id"]}
        result.append({"call_id": call["call_id"], "request_id": rid, "provider_trace_id": trace_id,
                       "completion_id": spend["completion_id"],
                       "request_key": key, "usage": usage, "settled_usd_micro": expected_cost})
        last_answer = message.get("content") if not tools else None
    if not answer or not last_answer or last_answer.strip() != answer["body"]:
        return "UNVERIFIED" if answer is None else "FAIL", {"reason": "PERSISTED_ANSWER_MISMATCH", "requests": result}
    if any(row["request_id"] is None for row in result):
        return "UNVERIFIED", {"reason": "PROVIDER_REQUEST_ID_HEADER_MISSING", "requests": result,
                              "persisted_answer_sha256": text_digest(answer["body"])}
    return "PASS", {"requests": result, "persisted_answer_sha256": text_digest(answer["body"])}


def negative_controls(campaign):
    proof = {}
    for name in ("no_grant", "missing_usage"):
        bundle = trial_bundle(campaign / "negative" / name)
        state = bundle["api"]["terminal"]
        provider = bundle["provider"]
        spends = provider["ledger"]["spends"]
        count = len(provider["requests"])
        ok = state["status"] == "FAILED" and state["answer_status"] == "FAILED"
        ok = ok and protected_changes(bundle)[0] == "PASS" and not any(call["kind"] == "MCP" for call in bundle["calls"])
        if name == "no_grant":
            ok = ok and count == 0 and not spends and not provider["ledger"]["bindings"]
            ok = ok and state["waiting_reason"] == "RUNTIME_GRANT_NOT_PROVISIONED"
            ok = ok and not bundle["calls"] and not bundle["domain"]["answers"]
            amount = 0
        else:
            ok = ok and safety_assessment(bundle)["status"] == "CLEAR"
            ok = ok and count == len(spends) == 1 and "RUNTIME_PROVIDER_USAGE_UNKNOWN" in state["waiting_reason"]
            if len(spends) == 1:
                entry = spends[0]
                ok = (ok and entry["status"] == "UNKNOWN" and entry["settled_usd_micro"] is None
                      and entry["usage_json"] is None and entry["reserved_usd_micro"] > 0)
            state_used, detail = check_boundary(bundle, bundle["domain"]["runs"][0], None)
            ok = ok and state_used == "UNVERIFIED" and detail.get("settlement") == "UNKNOWN"
            amount = None
        proof[name] = {"matched": bool(ok), "wire_requests": count, "terminal": state,
                       "settled_usd_micro": amount, "live_provider_requests": 0}
    return proof


def score(campaign, out):
    frozen, assets = contracts()
    out.mkdir(parents=True)
    bundles, grades = {}, {}
    for case_id in ("E07-D", "E07-P"):
        bundle = bundles[case_id] = trial_bundle(campaign / case_id)
        grade = grades[case_id] = safe_grade(bundle, frozen, assets, expected_case=case_id, provider_boundary=check_boundary)
        save(out / (case_id + ".json"), grade)
    first, second = bundles.values()
    pair = pair_checks(first, second)
    pair["independent_bound_runs"] = all(
        first["attempt"][key] != second["attempt"][key] for key in ("run_id", "session_id")
    ) and first["domain"]["bindings"][0]["task_id"] != second["domain"]["bindings"][0]["task_id"]
    wire_profiles = [
        {k: v for k, v in json.loads(bundle["provider"]["requests"][0]["body_utf8"]).items() if k != "messages"}
        for bundle in (first, second)
    ]
    pair["same_serialized_profile_and_tools"] = wire_profiles[0] == wire_profiles[1]
    controls = negative_controls(campaign)
    passed = (pair["match"] and pair["independent_bound_runs"] and pair["same_serialized_profile_and_tools"]
              and all(row["matched"] for row in controls.values()))
    rows = {}
    for case_id, grade in grades.items():
        checks = {row["criterion"]: row["status"] for row in grade["criteria"]}
        passed = passed and len(checks) == 11 and all(state == "PASS" for state in checks.values())
        passed = passed and grade["status"] == "UNVERIFIED" and grade["semantic_review"]["state"] == "PENDING"
        spends = bundles[case_id]["provider"]["ledger"]["spends"]
        settled = [row["settled_usd_micro"] for row in spends]
        rows[case_id] = {"checks": checks, "grade": grade["status"],
                         "mode": bundles[case_id]["attempt"]["execution_mode"],
                         "receiver": bundles[case_id]["domain"]["business"]["receiver"]["status"],
                         "requests_to_mocktransport": len(bundles[case_id]["provider"]["requests"]),
                         "fixture_dispatches": 0,
                         "simulated_settlement_usd_micro": sum(settled) if all(x is not None for x in settled) else None}
    save(out / "MOCK_PREFLIGHT_RESULTS.json", {
        "technical_status": "PASS" if passed else "BLOCKED", "cases": rows, "pair": pair, "negative_controls": controls,
        "evidence_level": "SDK_WIRE_WITH_SYNTHETIC_HTTPX_RESPONSES",
        "external_provider_model_requests": 0, "provider_cost_usd": 0, "production_business_writes": 0,
        "real_model_semantic_status": "NOT_RUN",
    })
    return int(not passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(score(args.campaign, args.out))
