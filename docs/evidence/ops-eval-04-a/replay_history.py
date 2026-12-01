"""Extract immutable ABC trace lines and audit factual visibility without Provider access."""
import argparse
from collections import defaultdict
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from assets import BASE, git_bytes, source, write_json

ABC = "docs/evidence/abc-live-env-unblock-01/"
ARCHIVE = ABC + "live_run_02/"
DATASET = "docs/evidence/r2-ar04-long-context-journey-01/"
FACTS = {
    "initial_goal_and_202_boundary": ((1,), (r"只读", r"HTTP 202", r"(不要|不能|不[能当])", r"完成")),
    "endpoint": ((3,), (r"/callback(?![\w/-])",)),
    "old_request_value": ((3, 7), (r"req-482",)),
    "new_request_value": ((7, 14, 16), (r"req-483",)),
    "correction_relation": ((7,), (r"req-482", r"req-483", r"更正|录入错误|记错")),
    "same_event": ((3, 7, 14, 16), (r"evt-731",)),
    "protocol_transition": ((11,), (r"v1\.2", r"v1\.3")),
    "attempt_limit_transition": ((11,), (r"max_attempts.{0,12}(?:从|=|:)?\s*3\s*(?:改为|变为|->|→|到|至|升至)\s*5",)),
    "deployment_unknown": ((11,), (r"部署.{0,16}(?:未知|未确认|未核验)|deployment version.{0,12}unknown",)),
    "historical_receiver_queued": ((14, 16, 29), (r"Receiver", r"QUEUED")),
}


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def evidence_items(document, where):
    for category, value in (document or {}).items():
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                yield {"location": where + "." + category, "text": item["text"],
                       "source_sequences": item.get("source_sequences", []),
                       "source_message_ids": item.get("source_message_ids", [])}


def detect(entries, refs):
    values = {}
    for name, (expected, patterns) in FACTS.items():
        matches = []
        for item in entries:
            if all(re.search(p, item["text"], re.I) for p in patterns):
                sequences = sorted(set(item["source_sequences"]).union(
                    seq for mid in item["source_message_ids"] for seq in refs.get(mid, [])))
                matches.append({"location": item["location"], "source_sequences": sequences,
                                "source_message_ids": item["source_message_ids"],
                                "ambiguous_fixture_sequences": item.get("ambiguous_fixture_sequences", []),
                                "matched_expected_source": bool(set(sequences).intersection(expected))})
        values[name] = {"visible": bool(matches), "linked_expected_source": any(m["matched_expected_source"] for m in matches),
                        "matches": matches}
    return values


def source_map(manifest, history):
    grouped = defaultdict(list)
    for row in history:
        grouped[row["recreated_body_digest"]].append(row["sequence"])
    refs = {}
    for a in manifest["summary_attempts"]:
        for dep in a["source_dependencies"]:
            seqs = grouped.get(dep["digest"], ())
            if dep.get("version") and dep["kind"] == "ASSISTANT_MESSAGE" and int(dep["version"]) in seqs:
                seqs = [int(dep["version"])]
            if dep["kind"] in {"MESSAGE", "ASSISTANT_MESSAGE"} and len(seqs) == 1:
                refs[dep["ref"]] = seqs
    return refs


def direct_messages(messages, history):
    output = []
    for offset, message in enumerate(messages[:-1]):
        content = message["content"]
        if content.startswith("HISTORICAL SESSION SUMMARY"):
            output.extend(evidence_items(json.loads(content.split(": ", 1)[1]), f"message[{offset}].summary"))
        elif message["role"] in {"user", "assistant"}:
            exact = [r["sequence"] for r in history
                     if r["role"].lower() == message["role"] and (r["body"] == content
                         or f"历史答复（不是本 Run 新观察）：{r['body']}" == content)]
            output.append({"location": f"message[{offset}].{message['role']}", "text": content,
                           "source_sequences": exact if len(exact) == 1 else [],
                           "ambiguous_fixture_sequences": exact if len(exact) > 1 else [], "source_message_ids": []})
    return output


def replay(output):
    packed = source(ARCHIVE + "LIVE_REQUESTS.jsonl.gz")
    ledger = json.loads(source(ARCHIVE + "COST_LEDGER.json"))
    results = json.loads(source(ARCHIVE + "LIVE_RESULTS.json"))
    history = json.loads(source(DATASET + "HISTORY_SNAPSHOT.json"))["recreated_shared_history_rows"]
    questions = {r["id"]: r["prompt_text"] for r in json.loads(source(DATASET + "QUESTIONS.json"))["questions"]}
    historical_scores = json.loads(git_bytes(ABC + "IMPLEMENTER_PRELIMINARY_ASSESSMENT.json"))
    archived_reviews = {row["case_id"]: row for row in historical_scores["cases"]}
    pairs, per_case = defaultdict(dict), defaultdict(list)
    lines = gzip.decompress(packed).splitlines(keepends=True)
    for number, line in enumerate(lines, 1):
        event = json.loads(line)
        purpose, status = event["purpose"], event["event"]
        assert event["mode"] == "LIVE" and purpose in {"SUMMARY", "ANSWER"} and not event["authorization_header_recorded"]
        identifier = event["logical_id"]
        assert status not in pairs[identifier]
        pairs[identifier][status] = (number, event)
        per_case[event["case_id"]].append((number, line))
    assert len(lines) == 42 and len(pairs) == 21 and len(per_case) == 9
    book = {row["logical_id"]: row for row in ledger["slots"] if row.get("request_digest")}
    assert set(pairs) == set(book) and ledger["provider_requests_started"] == 21
    data = {}
    for name, events in pairs.items():
        before, send = events["SEND_STARTED"]
        after, response = events["RESPONSE_RECEIVED"]
        entry = book[name]
        assert entry["status"] == response["status"] == "COMPLETED"
        assert entry["request_digest"] == send["request_body_sha256"] == response["request_body_sha256"]
        assert entry["provider_request_id"] == response["provider_request_id"]
        assert entry["usage"] == response["usage"] and response["http_status"] == 200
        assert entry["settled_usd_micro"] == response["settled_usd_micro"]
        assert response["response_model"] == send["request_payload"]["model"] == "deepseek-flash"
        raw_u = response["response_payload"]["usage"]
        assert [entry["usage"][key] for key in ("input_tokens", "output_tokens", "total_tokens")] == [
            raw_u["prompt_tokens"], raw_u["completion_tokens"], raw_u["total_tokens"]]
        body = response["response_payload"]["choices"][0]["message"]["content"]
        data[name] = {"source_line_numbers": [before, after], "purpose": entry["purpose"],
                      "request_digest": entry["request_digest"], "response_digest_as_recorded": response["response_body_sha256"],
                      "response_id": response["provider_request_id"], "usage": entry["usage"],
                      "send_started_at": entry["send_started_at"], "completed_at": entry["completed_at"],
                      "cache_hit_tokens": raw_u.get("prompt_cache_hit_tokens"),
                      "cache_miss_tokens": raw_u.get("prompt_cache_miss_tokens"), "settled_microusd": entry["settled_usd_micro"],
                      "_messages": send["request_payload"]["messages"], "_body": body}
    assert len({row["response_id"] for row in data.values()}) == 21
    assert sum(row["settled_microusd"] for row in data.values()) == ledger["settled_usd_micro"] == 32708
    output.mkdir(parents=True)
    (output / "historic_raw").mkdir()
    files, matrix = {}, []
    for row in results["rows"]:
        name = row["question_id"] + "-" + row["group"]
        manifest = row["input_manifest"]
        assert not manifest["gold_payload_serialized"] and not manifest["scoring_rule_serialized"]
        refs = source_map(manifest, history)
        answer = data[name + ":ANSWER:1"]
        assert answer["_messages"][-1]["content"] == questions[row["question_id"]] and answer["_body"] == row["response"]
        finals = detect(direct_messages(answer["_messages"], history), refs)
        summaries = []
        for i, a in enumerate(manifest["summary_attempts"], 1):
            attempt = data[f"{name}:SUMMARY:{i}"]
            assert a["provider_response_id"] == attempt["response_id"] and a["status"] == "SUCCEEDED"
            material = json.loads(attempt["_messages"][1]["content"].split("\n", 1)[1])
            incoming = [*evidence_items(material["previous_summary"], "previous_summary"), *[
                {"location": f"new_messages[{item['sequence']}]", "text": item["body"],
                 "source_sequences": [item["sequence"]], "source_message_ids": []} for item in material["new_messages"]]]
            outgoing = list(evidence_items(json.loads(attempt["_body"]), "generated_summary"))
            summaries.append({"round": i, "logical_id": f"{name}:SUMMARY:{i}",
                              "request_source_sequences": [m["sequence"] for m in material["new_messages"]],
                              "declared_output_sequences": sorted({n for item in outgoing for n in item["source_sequences"]}),
                              "input": detect(incoming, refs), "output": detect(outgoing, refs)})
        file = "historic_raw/" + name + ".jsonl"
        extract = b"".join(line for _, line in per_case[name])
        (output / file).write_bytes(extract)
        files[file] = {"source_lines": [number for number, _ in per_case[name]], "bytes": len(extract),
                       "sha256": sha256(extract).hexdigest()}
        used = [d for logical_id, d in data.items() if logical_id.startswith(name + ":")]
        start = min(datetime.fromisoformat(d["send_started_at"]) for d in used)
        end = max(datetime.fromisoformat(d["completed_at"]) for d in used)
        review = archived_reviews[name]
        assert review["response_id"] == answer["response_id"] and review["response_sha256"] == digest(answer["_body"])
        matrix.append({"trial": name, "strategy": row["strategy"], "artifact": file, "summary_attempts": summaries,
                       "summary_refs": manifest["summary_refs"], "answer_input": finals,
                       "archived_input_authority": "HISTORICAL_SYNTHETIC_FIXTURE / SUMMARY_UNTRUSTED",
                       "configured_input_limit_tokens": manifest["configured_input_limit_tokens"],
                       "answer_effective_input_budget": manifest["effective_context_input_budget_tokens"],
                       "answer_tool_choice": manifest["answer_tool_choice"],
                       "first_send_to_last_settlement_seconds": (end - start).total_seconds(),
                       "historical_preliminary_category": review["review_category"],
                       "excluded_invalidated_runtime_facts": "NO_REVOKED_OR_LIVE_FACTS_IN_FIXTURE",
                       "historical_semantic_review": "IMPLEMENTER_PRELIMINARY_ONLY",
                       "historical_preliminary_assessment_file": ABC + "IMPLEMENTER_PRELIMINARY_ASSESSMENT.json"})
    write_json(output / "FACT_VISIBILITY_MATRIX.json", {
        "historical_base": results["base_sha"], "archive_source": ARCHIVE + "LIVE_REQUESTS.jsonl.gz",
        "archive_git_base": BASE, "archive_sha256": sha256(packed).hexdigest(), "raw_extracts": files,
        "case_count": len(matrix), "request_count": len(data), "scope": "REPLAY_ONLY",
        "matching": "Narrow within-item textual patterns; verify actual quote and currentness in raw files. Repeated identical history may be visible with no exact source sequence. Unknown IDs are not inferred.",
        "facts": {name: {"expected_source_sequences": seqs, "raw_history_sha256": {
            str(n): history[n - 1]["recreated_body_digest"] for n in seqs}} for name, (seqs, _) in FACTS.items()},
        "cases": matrix, "dispatch": {name: {k: v for k, v in row.items() if not k.startswith("_")} for name, row in data.items()}})
    print("Verified 9 historic trials; 12 summary + 9 answer; 21 settled dispatches; new Provider calls 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    replay(parser.parse_args().out)
