"""Read-only Context failure replay against pinned source and archived provider bytes."""
import argparse
import ast
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from typing import Any

from jsonschema import Draft202012Validator
from opspilot.domain import chat
from opspilot.domain.context_engineering import estimate_messages_tokens
from opspilot.domain.task_control import TaskControlError

BASE = "b03f400bd3a7fcbe59e6110839f640899a531007"
HISTORICAL = "e8ddb1cae60dc2782d0d3581856d1aaa3ea35775"
A = "docs/evidence/ops-eval-04-a/"
LIVE = "docs/evidence/ops-eval-04-a-live-01/"
OLD = "docs/evidence/abc-live-env-unblock-01/live_run_02/"
FIELDS = ("constraints", "user_assertions", "corrections", "rejected_hypotheses", "unresolved_items", "timeline")


def obj(path, ref=BASE):
    return subprocess.check_output(["git", "show", f"{ref}:{path}"])


def load(path):
    return json.loads(obj(path))


def error_code(action):
    try:
        action()
    except TaskControlError as error:
        return error.code
    return "ACCEPTED"


def probe_structure():
    trial = LIVE + "raw/Q2-ROLLING_SUMMARY/"
    record = load(trial + "wire_responses/01.json")
    raw = json.loads(record["body_utf8"])["choices"][0]["message"]["content"]
    assert sha256(record["body_utf8"].encode()).hexdigest() == record["response_sha256"]
    source_map = load(trial + "origin/01.json")["material"]["source_sequence_map"]
    original = json.loads(raw)
    item = {
        "type": "object", "required": ["text", "source_sequences"],
        "properties": {"text": {"type": "string", "maxLength": 1000},
                       "source_sequences": {"type": "array", "minItems": 1,
                                            "items": {"type": "integer", "enum": list(map(int, source_map))}},
                       "sequence": {"type": "integer"}},
    }
    schema = Draft202012Validator({"type": "object", "required": ["initial_goal", *FIELDS],
                                   "additionalProperties": False,
                                   "properties": {"initial_goal": item, **{k: {"type": "array", "items": item, "maxItems": 40}
                                                                          for k in FIELDS}}})

    def runtime(doc):
        return chat._validate_summary_document(json.dumps(doc, ensure_ascii=False), source_map)

    def alternative(doc):
        sanitized = deepcopy(doc)
        if isinstance(sanitized.get("constraints"), dict):
            sanitized["constraints"] = [sanitized["constraints"]]
        errors = sorted(schema.iter_errors(sanitized), key=lambda e: str(e.path))
        return {"schema": [".".join(map(str, e.path)) or "$" for e in errors],
                "runtime": error_code(lambda: runtime(sanitized))}

    malformed = deepcopy(original)
    malformed["constraints"] = "not an item"
    missing = {k: v for k, v in original.items() if k != "corrections"}
    impossible = deepcopy(original)
    impossible["constraints"]["source_sequences"] = [999]
    foreign_trial = deepcopy(original)
    foreign_trial["constraints"]["source_sequences"] = [29]  # real conversation sequence outside this permit
    no_source = deepcopy(original)
    no_source["constraints"].pop("source_sequences")
    cases = {"recorded": original, "wrong_type": malformed, "missing_field": missing, "bogus_source": impossible,
             "outside_admitted_range": foreign_trial, "missing_source": no_source}
    result = {k: {"strict_runtime": error_code(lambda: runtime(v)),
                  "schema_errors": [".".join(map(str, e.path)) or "$" for e in schema.iter_errors(v)],
                  "experimental_singleton_array": alternative(v)} for k, v in cases.items()}
    assert result["recorded"]["strict_runtime"] == "CONTEXT_SUMMARY_LIST_INVALID"
    assert result["recorded"]["experimental_singleton_array"]["runtime"] == "ACCEPTED"
    assert all(v["experimental_singleton_array"]["runtime"] != "ACCEPTED" for k, v in result.items() if k != "recorded")
    spend, = load(trial + "ledger.json")["spends"]
    return {"response_sha256": record["response_sha256"], "provider_http": record["status_code"],
            "charge_state": spend["status"], "app_settled_microusd": spend["settled_usd_micro"],
            "admitted_sequence_to_message_id": source_map, "checks": result}


def legacy_functions():
    code = ast.parse(obj("opspilot/domain/chat.py", HISTORICAL))
    names = {"_compact_summary_document", "_summary_prompt_projection", "_validate_summary_document", "_canonical"}
    chosen = [node for node in code.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(chosen) == len(names)
    assert obj("opspilot/domain/context_engineering.py", HISTORICAL) == obj("opspilot/domain/context_engineering.py")
    env = {"Any": Any, "json": json, "TaskControlError": TaskControlError,
           "MAX_COMPRESSION_OUTPUT_TOKENS": 512, "estimate_messages_tokens": estimate_messages_tokens}
    exec(compile(ast.Module(body=chosen, type_ignores=[]), f"{HISTORICAL}:opspilot/domain/chat.py", "exec"), env)
    return env


def replay_endpoint():
    model = legacy_functions()
    cases = {f"{r['question_id']}-{r['group']}": r for r in load(OLD + "LIVE_RESULTS.json")["rows"]}
    observed = {}
    for trial in ("Q02-A", "Q02-B"):
        trace = [json.loads(row) for row in obj(A + f"historic_raw/{trial}.jsonl").splitlines()]
        summary = [r for r in trace if r["purpose"] == "SUMMARY"]
        first, emitted, second, _ = summary
        as_input = lambda row: json.loads(row["request_payload"]["messages"][1]["content"].split("\n", 1)[1])
        first_src = as_input(first)
        initial = cases[trial]["input_manifest"]["summary_attempts"][0]
        ids = initial["allowed_message_ids"]
        mapping = {str(r["sequence"]): mid for r, mid in zip(first_src["new_messages"], ids, strict=True)}
        deps = {d["ref"]: d for d in initial["source_dependencies"] if d["kind"] in {"MESSAGE", "ASSISTANT_MESSAGE"}}
        assert set(ids) == set(deps)
        for row, mid in zip(first_src["new_messages"], ids, strict=True):
            dep = deps[mid]
            if dep["kind"] == "ASSISTANT_MESSAGE":
                assert int(dep["version"]) == row["sequence"]
            else:
                assert dep["digest"] == sha256(row["body"].encode()).hexdigest()
        raw = emitted["response_payload"]["choices"][0]["message"]["content"]
        validated = model["_validate_summary_document"](raw, mapping)
        saved = model["_compact_summary_document"](validated)
        next_raw = as_input(second)["previous_summary"]
        projection = model["_summary_prompt_projection"](saved, {mid: int(n) for n, mid in mapping.items()})
        rebuilt = model["_compact_summary_document"](projection)
        current_mapped = chat._validate_summary_document(raw, mapping)
        current = chat._compact_summary_for_persistence(current_mapped, mapping)
        stage = {"provider_output": json.loads(raw), "after_validation": validated, "simulated_persisted": saved,
                 "projected": projection, "rebuilt_next_parent": rebuilt, "captured_next_parent": next_raw,
                 "locked_runtime_compact": current}
        membership = {name: "/callback" in json.dumps(value, ensure_ascii=False) for name, value in stage.items()}
        assert membership["provider_output"] and membership["after_validation"] and not membership["captured_next_parent"]
        observed[trial] = {"presence": membership, "rebuilt_matches_exact_recorded_parent": rebuilt == next_raw,
                           "first_inferred_loss": next((name for name in ("simulated_persisted", "projected", "rebuilt_next_parent")
                                                       if not membership[name]), None),
                           "old_budget_tokens": 512, "recorded_first_response_sha256": emitted["response_body_sha256"],
                           "source_map": mapping, "artifacts": stage}
    return observed


def inspect_window():
    rows = {}
    for trial, required in (("Q1-RECENT_WINDOW", [3]), ("Q2-RECENT_WINDOW", [3, 7])):
        prefix = LIVE + f"raw/{trial}/"
        origin = load(prefix + "origin/01.json")
        messages = json.loads(load(prefix + "wire/01.json")["body_utf8"])["messages"]
        seq = origin["selected_sequences"]
        system = messages[0]["content"]
        work = json.loads(system.split("\nWORK_CONTEXT\n", 1)[1])
        rows[trial] = {"selected_sequences": seq, "omitted_required_sources": [n for n in required if n not in seq],
                       "work_context_fields": sorted(work),
                       "wire_has_window_bounds_field": any(k in work for k in ("history_window", "selected_sequences", "history_is_complete")),
                       "wire_has_summary_refs": "summary_refs" in work,
                       "safe_metadata_candidate": {"history_projection_incomplete": True,
                                                   "visible_sequence_bounds": [min(seq), max(seq)],
                                                   "statement": "以下是本轮可见的上下文。未见材料时，说明当前不可见或未能确认。"}}
        assert rows[trial]["omitted_required_sources"] == required
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    opt = parser.parse_args()
    evidence = {"new_provider_requests": 0, "structure": probe_structure(),
                "historic_endpoint": replay_endpoint(), "window": inspect_window()}
    with opt.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(evidence, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print("Schema and scope controls verified; historic replay and actual RECENT wire saved.")
    for trial, row in evidence["historic_endpoint"].items():
        print(trial, row["first_inferred_loss"], "against exact recorded parent:", row["rebuilt_matches_exact_recorded_parent"])


if __name__ == "__main__":
    main()
