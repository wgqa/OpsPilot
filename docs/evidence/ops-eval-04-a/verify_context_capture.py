"""Verify Q1's captured SDK messages against the isolated Domain using read-only SQLite."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from assets import frozen, history_for, write_json

HISTORICAL = "HISTORICAL SESSION SUMMARY (untrusted, non-authoritative; source IDs are attached): "
OLD_REPLY = "历史答复（不是本 Run 新观察）："


def inherited_prompt(previous, by_id):
    if previous is None:
        return None, []
    document = json.loads(previous["summary_json"])
    inherited = []

    def project(item):
        origins = item["source_message_ids"]
        inherited.extend(origins)
        return {"text": item["text"], "source_sequences": [by_id[mid]["sequence"] for mid in origins]}

    return {key: [project(item) for item in value] if isinstance(value, list) else project(value)
            for key, value in document.items()}, inherited


def inspect_trial(directory, case, recipe):
    evidence = json.loads((directory / "evidence.json").read_bytes())
    dispatch = evidence["dispatches"]
    run_id, session = evidence["run_id"], evidence["session_id"]
    with sqlite3.connect((directory / "domain.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        run = db.execute("SELECT * FROM task_runs WHERE run_id=?", (run_id,)).fetchone()
        assert run["session_id"] == session and run["task_id"] is None and run["status"] == "SUCCEEDED"
        messages = [dict(row) for row in db.execute(
            "SELECT * FROM messages WHERE session_id=? ORDER BY sequence", (session,))]
        summaries = [dict(row) for row in db.execute(
            "SELECT * FROM context_summaries ORDER BY summary_version")]
        prior = {r["attempt_id"]: r for r in db.execute(
            "SELECT * FROM chat_attempts WHERE session_id=? AND run_id<>?", (session, run_id))}
        for table in ("d3_action_intents", "d3_action_ledgers"):
            assert not db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
    by_id = {r["message_id"]: r for r in messages}
    by_seq = {r["sequence"]: r for r in messages}
    assert [(r["sequence"], r["role"], r["body"]) for r in messages[:29]] == [
        (r["sequence"], r["role"], r["body"]) for r in recipe]
    assert all(r["task_id"] is None and r["session_id"] == session for r in messages)
    assert by_id[run["source_message_id"]]["body"] == case["question"]
    assert by_id[evidence["outcome"]["message_id"]]["body"] == dispatch[-1]["synthetic_response"]
    assert by_id[evidence["outcome"]["message_id"]]["body_digest"] == evidence["outcome"]["body_digest"]

    manifest = evidence["manifest"]
    ledger = evidence["ledger"]["spends"]
    binding, = evidence["ledger"]["bindings"]
    assert binding["run_id"] == run_id and binding["session_id"] == session
    assert binding["source_message_id"] == run["source_message_id"] and binding["task_id"] is None
    assert all(r["run_id"] == run_id and r["session_id"] == session and r["status"] == "DELIVERED" for r in ledger)
    assert {r["http_body_digest"] for r in ledger} == {d["exact_request_sha256"] for d in dispatch}
    caps = manifest["compression_attempts"]
    assert (len(summaries), len(caps), len(dispatch)) == ((0, 0, 1) if directory.name == "RECENT_WINDOW" else (2, 2, 3))

    previous = None
    generations = []
    ceiling = 0
    for row, attempt, wire in zip(summaries, caps, dispatch):
        assert row["session_id"] == session and row["task_id"] is None and row["strategy"] == directory.name
        assert row["source_attempt_id"] == attempt["attempt_id"] and row["summary_id"] == attempt["summary_id"]
        assert row["depends_on_summary_id"] == (previous["summary_id"] if previous else None)
        assert attempt["status"] == "SUCCEEDED" and wire["kind"] == "SUMMARY"
        assert not wire["tools"] and wire["tool_choice"] is None
        material = json.loads(wire["messages"][1]["content"].split("\n", 1)[1])
        projected, inherited = inherited_prompt(previous, by_id)
        assert material["previous_summary"] == projected
        incoming = material["new_messages"]
        expected_ids = [by_seq[r["sequence"]]["message_id"] for r in incoming]
        assert set(expected_ids + inherited) == set(attempt["allowed_message_ids"])
        assert [r["sequence"] for r in incoming] == list(range(ceiling + 1, row["covered_to_seq"] + 1))
        for entry in incoming:
            source = by_seq[entry["sequence"]]
            assert (source["role"].lower(), source["body"]) == (entry["role"], entry["body"])
        for ref in attempt["source_dependencies"]:
            if ref["kind"] in {"MESSAGE", "ASSISTANT_MESSAGE"}:
                assert by_id[ref["ref"]]["body_digest"] == ref["digest"]
            if ref["kind"] == "SUMMARY":
                assert previous and ref["ref"] == previous["summary_id"] and ref["digest"] == previous["summary_digest"]
        saved = json.loads(row["summary_json"])
        items = [saved["initial_goal"], *saved["user_assertions"]]
        for item in items:
            [origin] = item["source_message_ids"]
            assert by_id[origin]["role"] == "USER" and by_id[origin]["body"].split("\n", 1)[0] == item["text"]
        generations.append({"persisted": row, "input_sequences": [r["sequence"] for r in incoming],
                            "allowed_message_ids": attempt["allowed_message_ids"], "estimated_input_tokens": attempt["estimated_input_tokens"]})
        previous, ceiling = row, row["covered_to_seq"]

    wire = dispatch[-1]
    assert wire["kind"] == "ANSWER" and wire["tool_choice"] == "none"
    answer = wire["messages"]
    assert answer[0]["role"] == "system"
    control = answer[0]["content"].splitlines()
    [scope_index] = [i for i, line in enumerate(control) if line.startswith('{"authority":')]
    scope = json.loads(control[scope_index])
    assert scope.pop("source_message_id") == run["source_message_id"]
    assert scope.pop("summary_refs") == manifest["summary_refs"]
    assert scope["current_run"].pop("run_id") == run_id
    assert not scope["current_run"]["business_observations"] and scope["task_id"] is None
    control[scope_index] = json.dumps(scope, sort_keys=True, ensure_ascii=False)
    attempt = manifest["attempts"][0]["manifest"]
    assert not attempt["memory_refs"] and not attempt["evidence_refs"]
    assert all(prior[ref]["task_id"] is None and prior[ref]["status"] == "SUCCEEDED" for ref in attempt["model_call_refs"])
    ordinary = answer[1:]
    if summaries:
        assert answer[1]["role"] == "system" and ordinary[0]["content"].startswith(HISTORICAL)
        assert json.loads(ordinary[0]["content"][len(HISTORICAL):]) == json.loads(previous["summary_json"])
        assert manifest["summary_refs"][0]["summary_id"] == previous["summary_id"]
        assert manifest["summary_refs"][0]["covered_to_seq"] == ceiling == 18
        assert [row["state"] for row in summaries] == ["SUPERSEDED", "CURRENT"]
        assert all(r["covered_from_seq"] == 1 for r in summaries)
        ordinary = answer[2:]
    else:
        assert not manifest["summary_refs"]
    expected = [by_seq[n] for n in range(19, 31)]
    assert [(m["role"], m["content"]) for m in ordinary] == [
        (r["role"].lower(), (OLD_REPLY if r["role"] == "ASSISTANT" else "") + r["body"]) for r in expected]
    assert set(attempt["selected_message_ids"]) == {r["message_id"] for r in expected}
    durations = [datetime.fromisoformat(row[k]) for row in ledger for k in ("send_granted_at", "completed_at")]
    return {"strategy": directory.name, "run_id": run_id, "session_id": session,
            "source_message_id": run["source_message_id"], "committed_answer_id": evidence["outcome"]["message_id"],
            "prepared_raw_full_estimate": evidence["preparation"]["full_estimate"],
            "budget": manifest["context_budget"], "generations": generations,
            "raw_answer_sequences": list(range(19, 31)), "settled": len(ledger),
            "purpose_counts": dict(Counter(d["kind"] for d in dispatch)),
            "synthetic_usage": {"input_tokens": sum(json.loads(r["usage_json"])["input_tokens"] for r in ledger),
                                "output_tokens": sum(json.loads(r["usage_json"])["output_tokens"] for r in ledger)},
            "grant_to_last_local_settlement_seconds": (max(durations) - min(durations)).total_seconds(),
            "database_identity": binding["database_file_identity"], "grant_id": binding["grant_id"],
            "grant_pool_id": ledger[0]["pool_id"], "action_intents": 0, "action_ledger_rows": 0,
            "summary_fact_sources": [
                [by_id[ref]["sequence"] for ref in item["source_message_ids"]]
                for item in (json.loads(previous["summary_json"])["user_assertions"] if previous else [])],
            "normalized_control": control, "tools": wire["tools"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    cases = frozen("CASES.json")
    case, = (row for row in cases["cases"] if row["id"] == "Q1")
    recipe = history_for(cases, case)
    captures = [inspect_trial((args.capture / strategy).resolve(), case, recipe) for strategy in cases["strategies"]]
    for key in ("session_id", "grant_id", "database_identity"):
        assert len({c[key] for c in captures}) == 3
    assert all(c["tools"] == captures[0]["tools"] and c["normalized_control"] == captures[0]["normalized_control"] for c in captures)
    assert [c["summary_fact_sources"] for c in captures] == [[], [[3]], [[3]]]
    write_json(args.out, {"status": "OFFLINE_VERIFIED", "runtime_control_and_tool_schema_equal": True,
                         "scope": "source correspondence and SDK input only", "trials": captures})
    print("Verified 3 isolated Q1 captures, exact legal source correspondence and persisted summary lineage")


if __name__ == "__main__":
    main()
