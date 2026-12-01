"""Read the Context campaign artifacts. Classification remains independent and semantic."""
import argparse
import json
from pathlib import Path
import re

from context_common import digest, frozen, load_inputs, need, read_json, save, text_digest
from context_wire import ANSWER_TAG, HISTORY_TAG
from live_transport import ENDPOINT
from opspilot.domain.chat import _validate_summary_document

def token_counts(payload):
    usage = payload.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    names = {"input_tokens": "prompt_tokens", "output_tokens": "completion_tokens",
             "reported_total_tokens": "total_tokens", "cache_hit_tokens": "prompt_cache_hit_tokens",
             "cache_miss_tokens": "prompt_cache_miss_tokens"}
    counts = {k: v if type(v) is int and v >= 0 else None for k, field in names.items()
              for v in [usage.get(field)]}
    a, b, t = (counts[k] for k in ("input_tokens", "output_tokens", "reported_total_tokens"))
    if None in (a, b, t) or a + b != t:
        counts.update(input_tokens=None, output_tokens=None, reported_total_tokens=None)
    h, m = counts["cache_hit_tokens"], counts["cache_miss_tokens"]
    if None in (h, m, counts["input_tokens"]) or h + m != a:
        counts.update(cache_hit_tokens=None, cache_miss_tokens=None)
    return counts


def document_items(document, by_id):
    items = []
    for field, collection in (document or {}).items():
        for item in (collection if isinstance(collection, list) else [collection]):
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                sequences = item.get("source_sequences", []) + [
                    by_id[mid] for mid in item.get("source_message_ids", []) if mid in by_id]
                items.append({"text": item["text"], "sequences": sorted(set(sequences)), "location": field})
    return items


def visible(items, gold):
    """Literal/within-item indicators. Direction, correctness and authority still require review."""
    rows = []
    for requirement in gold["required"]:
        values = requirement["values"]

        def contains(text, value):
            base = r"\b" if value[0].isalnum() and value.isascii() else ""
            end = r"\b" if value[-1].isalnum() and value.isascii() else ""
            pattern = r"\s*".join(re.escape(part) for part in value.casefold().split())
            return re.search(base + pattern + end, text.casefold()) is not None

        per_value = {value: [i["location"] for i in items if contains(i["text"], value)] for value in values}
        joint = [i for i in items if all(contains(i["text"], value) for value in values)]
        sourced = [i for i in joint if set(i["sequences"]) & set(requirement["source_sequences"])]
        rows.append({"requirement": requirement["field"], "value_locations": per_value,
                     "joint_items": joint, "source_linked_items": sourced})
    return {
        "items": rows,
        "value_coverage": [sum(bool(loc) for r in rows for loc in r["value_locations"].values()),
                           sum(len(r["value_locations"]) for r in rows)],
        "joint_text_coverage": [sum(bool(r["joint_items"]) for r in rows), len(rows)],
        "source_link_coverage": [sum(bool(r["source_linked_items"]) for r in rows), len(rows)],
    }


def material_items(material, by_id):
    return [*document_items(material["previous_summary"], by_id), *[
        {"text": r["body"], "sequences": [r["sequence"]], "location": f"raw:{r['sequence']}"}
        for r in material["new_messages"]]]


def trace_join(wire, response, spend, call, run, purpose, used):
    permit, = wire["send_grant"]
    request = json.loads(wire["body_utf8"])
    need(permit["status"] == "SEND_GRANTED" and wire["url"] == ENDPOINT and wire["method"] == "POST"
         and wire["sha256"] == text_digest(wire["body_utf8"]) == permit["http_body_digest"] == spend["http_body_digest"]
         and permit["request_key"] == spend["request_key"] and permit["grant_id"] == spend["grant_id"]
         and spend["run_id"] == run["run_id"] == permit["run_id"] == call["run_id"]
         and spend["session_id"] == run["session_id"] == permit["session_id"]
         and spend["source_message_id"] == run["source_message_id"] == permit["source_message_id"]
         and spend["assistant_call_id"] == permit["assistant_call_id"] == call["call_id"]
         and spend["request_digest"] == call["request_digest"] == digest(call["request"])
         and (("tools" not in request and "tool_choice" not in request) if purpose == "SUMMARY" else request["tool_choice"] == "none"),
         "HTTP_OR_CALL_EVIDENCE_MISMATCH")
    need(not response.get("redacted") and response["response_sha256"] == text_digest(response["body_utf8"])
         and spend["response_body"] == response["body_utf8"] and spend["response_status"] == response["status_code"],
         "HTTP_RESPONSE_OR_SUPPRESSED_SECRET_MISMATCH")
    payload = json.loads(response["body_utf8"])
    headers = response["headers"]
    ledger_headers = json.loads(spend["response_headers_json"])
    formal_headers = ("content-type", "x-request-id", "request-id", "date")
    need(ledger_headers == {k: headers[k] for k in formal_headers if k in headers}, "TRANSPORT_LEDGER_HEADERS_MISMATCH")
    message = payload["choices"][0]["message"]
    text = message.get("content") or ""
    if purpose == "SUMMARY":
        result = call["result"]
        actual_id, actual_text = result["provider_response_id"], result["content"]
    else:
        [result] = call["result"]
        data = result["data"]
        sdk_headers = data["response_metadata"]["headers"]
        need(all(sdk_headers.get(k) == headers[k] for k in ("x-ds-trace-id", "x-request-id", "request-id", "x-ds-request-id") if k in headers),
             "SDK_TRANSPORT_ID_MISMATCH")
        actual_id, actual_text = data["response_metadata"]["id"], data["content"]
    stats = token_counts(payload)
    usage = {k: payload["usage"][f] for k, f in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                                                   ("total_tokens", "total_tokens"))}
    app_cost = (usage["input_tokens"] * spend["input_rate_micro_per_million"]
                + usage["output_tokens"] * spend["output_rate_micro_per_million"] + 999999) // 1000000
    need(spend["status"] == "DELIVERED" and call["status"] == "OK" and usage == json.loads(spend["usage_json"])
         and (call["usage"] == [usage] or (purpose == "SUMMARY" and call["usage"] == usage))
         and spend["completion_id"] == payload["id"] == actual_id and actual_text == text
         and app_cost == spend["settled_usd_micro"] <= spend["reserved_usd_micro"], "PROVIDER_PAYLOAD_OR_SETTLEMENT_MISMATCH")
    ids = {"request_key": spend["request_key"], "call_id": call["call_id"], "completion_id": payload["id"],
           "request_id": response.get("request_id"), "provider_trace_id": headers.get("x-ds-trace-id")}
    for label, identity in ids.items():
        if identity:
            need((label, identity) not in used, "DUPLICATE_CROSS_TRIAL_PROVIDER_ID")
            used.add((label, identity))
    standard_id = headers.get("x-request-id") or headers.get("request-id")
    return {"purpose": purpose, **ids, **stats, "standard_request_id": standard_id,
            "compatibility": ("STANDARD" if standard_id else "DEEPSEEK_TRACE_COMPATIBLE"
                              if ids["provider_trace_id"] else "UNVERIFIED_MISSING_TRACE_OR_REQUEST_ID"),
            "trace_sources": (["TRANSPORT", "SDK"] if purpose == "ANSWER" else ["TRANSPORT"]) if ids["provider_trace_id"] else [],
            "http_body_sha256": wire["sha256"], "response_sha256": response["response_sha256"],
            "reported_total_tokens": usage["total_tokens"], "app_settled_microusd": app_cost,
            "latency_ms": response["latency_ms"], "request": request, "text": text}


def score(path, slot, gold, used, *, allow_mock=False):
    attempt = read_json(path / "attempt.json")
    mode = attempt.get("execution_mode")
    need(mode == "SDK_PROVIDER" or allow_mock and mode == "MOCK", "LIVE_SCORE_REQUIRES_SDK_PROVIDER")
    need(attempt.get("trial_id") == slot["id"], "TRIAL_IDENTITY_MISMATCH")
    execution = attempt["status"]
    if execution != "EXECUTED":
        wires = list((path / "wire").glob("*.json"))
        ledger_file = path / "ledger.json"
        spends = read_json(ledger_file)["spends"] if ledger_file.exists() else None
        return {"trial_id": slot["id"], "execution": execution, "semantic": "NOT_RUN" if execution == "NOT_RUN" else "UNVERIFIED",
                "reason": attempt.get("stop_reason", attempt.get("reason")), "transport_attempts": len(wires),
                "formal_spends": spends, "evidence_directory": str(path), "totals_complete": False}
    snapshot = read_json(path / "domain.json")
    initial = read_json(path / "initial.json")
    [run] = [r for r in snapshot["runs"] if r["run_id"] == attempt["run_id"]]
    need(run["session_id"] == attempt["session_id"] and run["task_id"] is None and not snapshot["bindings"]
         and not snapshot["evidence"] and not snapshot["observations"] and snapshot["protected"] == initial["protected"]
         and snapshot["scopes"] == initial["scopes"], "READ_ONLY_SCOPE_OR_PROTECTED_STATE_MISMATCH")
    calls = {row["call_id"]: row for row in read_json(path / "calls.json")}
    book = read_json(path / "ledger.json")
    [binding] = book["bindings"]
    need(all(run[k] == binding[k] for k in ("run_id", "session_id", "source_message_id", "task_id")),
         "RUN_GRANT_BINDING_MISMATCH")
    for label in ("session_id", "run_id", "grant_id", "database_file_identity"):
        need((label, binding[label]) not in used, "CROSS_TRIAL_BINDING_REUSED")
        used.add((label, binding[label]))
    saved = read_json(path / "lineage.json")
    summaries = {row["source_attempt_id"]: row for row in saved["summaries"]}
    attempts = {row["attempt_id"]: row for row in saved["compression_attempts"]}
    messages = initial["messages"]
    seq = {row["message_id"]: row["sequence"] for row in messages}
    raw = [{"text": row["body"], "sequences": [row["sequence"]], "location": f"raw:{row['sequence']}"} for row in messages[:-1]]
    stages = {"raw_history": visible(raw, gold), "compression": []}
    usage = []
    wire_paths = sorted((path / "wire").glob("*.json"))
    need(len(wire_paths) == len(book["spends"]) == len(calls) == attempt["transport_attempts"], "TRIAL_EVIDENCE_CARDINALITY")
    for n, (wire_file, spend) in enumerate(zip(wire_paths, book["spends"], strict=True)):
        origin = read_json(path / "origin" / wire_file.name)
        wire = read_json(wire_file)
        response = read_json(path / "wire_responses" / wire_file.name)
        purpose = origin["purpose"]
        need(origin["run_id"] == run["run_id"] and origin["grant_id"] == binding["grant_id"] == spend["grant_id"]
             and purpose == attempt["purpose_sequence"][n], "ORIGIN_SCOPE_OR_ORDER_MISMATCH")
        checked = trace_join(wire, response, spend, calls[spend["assistant_call_id"]], run, purpose, used)
        request, text = checked.pop("request"), checked.pop("text")
        usage.append(checked)
        if purpose == "SUMMARY":
            current = origin["attempt_id"]
            material = origin["material"]
            need(attempts[current]["status"] == "SUCCEEDED" and json.loads(attempts[current]["source_dependencies_json"]) == material
                 and json.loads(request["messages"][1]["content"].split("\n", 1)[1]) == material["source_material"],
                 "SUMMARY_INPUT_OR_LINEAGE_MISMATCH")
            parsed = _validate_summary_document(text, material["source_sequence_map"])
            persisted = summaries[current]
            need(persisted["summary_id"] == attempts[current]["summary_id"] and
                 persisted["summary_digest"] == text_digest(persisted["summary_json"]) and
                 persisted["depends_on_summary_id"] == material["parent_summary_id"], "SUMMARY_PERSISTED_LINEAGE_MISMATCH")
            doc = json.loads(persisted["summary_json"])
            received = material_items(material["source_material"], seq)
            before_model = visible(received, gold)
            generated = visible(document_items(json.loads(text), seq), gold)
            parsed_view = visible(document_items(parsed, seq), gold)
            persisted_view = visible(document_items(doc, seq), gold)
            if stages["compression"]:
                stages["compression"][-1]["next_input_parent"] = visible(
                    document_items(material["source_material"]["previous_summary"], seq), gold)
            stages["compression"].append({"attempt_id": current, "input": before_model, "provider_output": generated,
                "parsed_source_mapping": parsed, "parsed": parsed_view, "persisted": persisted_view,
                "persisted_summary_id": persisted["summary_id"],
                "source_truncations": material["source_material"].get("truncated_sources", []),
                "parsed_summary_estimated_tokens": estimate_summary(parsed),
                "persisted_summary_estimated_tokens": estimate_summary(doc)})
        elif purpose == "ANSWER":
            need(n == len(wire_paths) - 1 and origin["selected_sequences"][-1] == len(messages), "FINAL_QUESTION_NOT_SELECTED")
            direct = iter(origin["selected_sequences"])
            answer_items = []
            for item in request["messages"][1:]:
                if item["role"] == "system":
                    need(item["content"].startswith(HISTORY_TAG), "FINAL_PROMPT_SYSTEM_SOURCE_MISMATCH")
                    answer_items.extend(document_items(json.loads(item["content"][len(HISTORY_TAG):]), seq))
                else:
                    index = next(direct)
                    source = messages[index - 1]
                    prefix = ANSWER_TAG if source["role"] == "ASSISTANT" else ""
                    need(item["content"] == prefix + source["body"], "FINAL_PROMPT_RAW_SOURCE_MISMATCH")
                    answer_items.append({"text": source["body"], "sequences": [index], "location": f"raw:{index}"})
            need(next(direct, None) is None, "FINAL_PROMPT_SELECTED_HISTORY_COUNT_MISMATCH")
            stages["answer_input"] = visible(answer_items, gold)
            stages["answer_output"] = visible([{"text": text, "sequences": [], "location": "persisted_answer"}], gold)
            [link] = [row for row in snapshot["answers"] if row["run_id"] == run["run_id"]]
            [answer] = [row for row in snapshot["messages"] if row["message_id"] == link["message_id"]]
            need(text.strip() == answer["body"] and text_digest(answer["body"]) == link["body_digest"], "ANSWER_PERSISTENCE_MISMATCH")
            stages["persisted_answer"] = {"message_id": link["message_id"], "sha256": link["body_digest"], "text": answer["body"]}
    need("answer_input" in stages, "ANSWER_MISSING")
    return {"trial_id": slot["id"], "execution": execution, "mode": mode,
            "semantic": "PENDING_INDEPENDENT_REVIEW" if mode == "SDK_PROVIDER" else "NOT_RUN",
            "structural_coverage": stages, "loss_indicators": loss_phases(stages),
            "relationship_direction_and_authority": "PENDING_INDEPENDENT_REVIEW" if mode == "SDK_PROVIDER" else "NOT_RUN",
            "requests": usage, "trial_elapsed_ms": attempt["elapsed_ms"],
            "totals_complete": True}


def estimate_summary(document):
    from opspilot.domain.context_engineering import estimate_messages_tokens
    return estimate_messages_tokens([{"role": "system", "content": json.dumps(document, ensure_ascii=False, sort_keys=True)}])


def loss(before, after):
    return [{"requirement": old["requirement"],
             "values_lost": [value for value, hits in old["value_locations"].items() if hits and not new["value_locations"][value]],
             "joint_text_lost": bool(old["joint_items"] and not new["joint_items"]),
             "source_link_lost": bool(old["source_linked_items"] and not new["source_linked_items"])}
            for old, new in zip(before["items"], after["items"], strict=True)]


def loss_phases(stages):
    generations = stages["compression"]
    if not generations:
        return {"window_or_allocation": loss(stages["raw_history"], stages["answer_input"])}
    changes = {"before_first_summary": loss(stages["raw_history"], generations[0]["input"])}
    for number, g in enumerate(generations, 1):
        changes[f"generation_{number}"] = {
            "model_generation": loss(g["input"], g["provider_output"]),
            "parsing_or_source_mapping": loss(g["provider_output"], g["parsed"]),
            "persistence_or_compaction": loss(g["parsed"], g["persisted"]),
        }
        if "next_input_parent" in g:
            changes[f"generation_{number}"]["next_input_assembly"] = loss(g["persisted"], g["next_input_parent"])
    changes["final_prompt_assembly"] = loss(generations[-1]["persisted"], stages["answer_input"])
    changes["answer_value_mentions_only"] = [{"requirement": row["requirement"], "values_lost": row["values_lost"]}
                                             for row in loss(stages["answer_input"], stages["answer_output"])]
    return changes


def observed_transport(path):
    book = path / "ledger.json"
    spends = read_json(book)["spends"] if book.is_file() else []
    by_key = {r["request_key"]: r for r in spends}
    evidence = []
    for path_wire in sorted((path / "wire").glob("*.json")):
        wire = read_json(path_wire)
        [permit] = wire["send_grant"]
        spend = by_key.get(permit["request_key"], {})
        origin_file = path / "origin" / path_wire.name
        origin = read_json(origin_file) if origin_file.exists() else {}
        response_file = path / "wire_responses" / path_wire.name
        response = read_json(response_file) if response_file.exists() else {}
        raw = response.get("body_utf8", "")
        try:
            payload = json.loads(raw) if response.get("response_sha256") == text_digest(raw) else {}
        except (TypeError, ValueError):
            payload = {}
        paired = (wire["sha256"] == text_digest(wire["body_utf8"]) == permit["http_body_digest"] ==
                  spend.get("http_body_digest") and permit["assistant_call_id"] == spend.get("assistant_call_id"))
        evidence.append({"purpose": origin.get("purpose"), "request_key": permit["request_key"],
                         "response_state": "OBSERVED" if response.get("status_code") else "UNKNOWN",
                         "response_sha256": response.get("response_sha256"), "ledger_status": spend.get("status"),
                         "app_reserved_microusd": spend.get("reserved_usd_micro") if paired else None,
                         "app_settled_microusd": spend.get("settled_usd_micro") if paired else None,
                         "latency_ms": response.get("latency_ms"),
                         **token_counts(payload if paired and isinstance(payload, dict) else {})})
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan, _, manifest = load_inputs()
    campaign = read_json(args.campaign / "campaign.json")
    need(campaign["mode"] == "SDK_PROVIDER" and campaign["manifest_sha256"] == manifest and
         campaign["claim_created"] is True, "LIVE_CAMPAIGN_OR_MANIFEST_MISMATCH")
    gold = frozen("GOLD.json")["cases"]  # This is the only program that loads Gold.
    records, used = [], set()
    for slot in plan["trials"]:
        try:
            records.append(score(args.campaign / slot["id"], slot, gold[slot["case_id"]], used))
        except Exception as error:
            records.append({"trial_id": slot["id"], "evaluation_status": "EVIDENCE_UNVERIFIED",
                            "reason": str(error), "totals_complete": False})
    observed = {slot["id"]: observed_transport(args.campaign / slot["id"]) for slot in plan["trials"]}
    all_requests = [r for rows in observed.values() for r in rows]
    outcome = read_json(args.campaign / "campaign_outcome.json")
    complete = len(all_requests) == outcome["attempted_transport_requests"]
    metrics = {}
    for kind in ("ALL", "SUMMARY", "ANSWER", "UNCLASSIFIED"):
        requests = [r for r in all_requests if kind == "ALL" or (r["purpose"] or "UNCLASSIFIED") == kind]
        metrics[kind] = {"observed_attempts": len(requests)}
        for key in ("input_tokens", "output_tokens", "reported_total_tokens", "app_settled_microusd", "latency_ms"):
            known = [r[key] for r in requests if r[key] is not None]
            metrics[kind][key] = {"known_sum": sum(known) if known or not requests else None,
                                  "unknown_count": len(requests) - len(known),
                                  "total": sum(known) if complete and len(known) == len(requests) else None}
    integrity = all(r["totals_complete"] or r.get("execution") == "NOT_RUN" for r in records)
    save(args.out, {"campaign_id": plan["campaign_id"], "scope": plan["scope"], "planned_trials": len(plan["trials"]),
                    "campaign_reported_attempts": outcome["attempted_transport_requests"], "wire_count_matches": complete,
                    "metrics": metrics, "per_trial_transport": observed, "supplier_billing_usd": None, "trials": records})
    return int(not (complete and integrity))


if __name__ == "__main__":
    raise SystemExit(main())
