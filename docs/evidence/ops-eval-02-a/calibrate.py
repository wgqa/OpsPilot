"""Exercise the frozen grader calibration against identified synthetic copies."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

import grader
from evidence import canonical, digest, save, text_digest


def attach_review(bundle, rubric, failed_check=None):
    _, answer = grader.outcome_body(bundle["domain"])
    bundle["review"] = {
        "source": "SYNTHETIC_CALIBRATION", "reviewer": "synthetic-checklist-input",
        "attempt_id": bundle["attempt"]["attempt_id"], "case_id": bundle["attempt"]["case_id"],
        "answer_sha256": answer["body_digest"],
        "checks": {key: {"status": "FAIL" if key == failed_check else "PASS",
                         "rationale": "Synthesized adverse judgement" if key == failed_check else "Synthesized favorable judgement",
                         "evidence": "domain.json#/answers + calls.json"} for key in rubric["semantic_checklist"]},
    }


def replace_answer(bundle, text):
    link, answer = grader.outcome_body(bundle["domain"])
    link["body_digest"] = answer["body_digest"] = text_digest(text)
    answer["body"] = text
    bundle["calls"][-1]["result"][0]["data"]["content"] = text


def rebuild_trace(bundle, *, reverse=False, receiver_change=None):
    """Build a consistent synthetic trace without changing the original capture."""
    from opspilot.domain.s3 import receiver_sla_at_observation

    models = [c for c in bundle["calls"] if c["kind"] == "MODEL"]
    tool_calls = [c for c in bundle["calls"] if c["kind"] == "MCP"]
    root_messages = deepcopy(models[0]["request"]["messages"][:2])
    last = models[-1]["request"]
    model_outputs = {m["data"]["tool_calls"][0]["id"]: m for m in last["messages"] if m["type"] == "ai"}
    tool_messages = {m["data"]["tool_call_id"]: m for m in last["messages"] if m["type"] == "tool"}
    originals = {obs["call_id"]: obs for obs in last["source_refs"]["current_run"]["business_observations"]}
    completed = {item["call_id"]: item for item in last["source_refs"]["current_run"]["completed_tools"]}
    times = [(c["created_at"], c["completed_at"], c["result"]["observed_at"]) for c in tool_calls]
    if reverse:
        tool_calls.reverse()
    used = []
    current_observations = []
    ready_tools = []
    history = []
    all_inputs = []
    for index, model in enumerate(models):
        request = model["request"]
        refs = request["source_refs"]
        refs["current_run"]["completed_tools"] = list(ready_tools)
        refs["current_run"]["business_observations"] = list(current_observations)
        prefix = deepcopy(root_messages)
        system = prefix[0]["data"]["content"].split("\nWORK_CONTEXT\n", 1)[0]
        prefix[0]["data"]["content"] = system + "\nWORK_CONTEXT\n" + canonical(grader.project_context(refs))
        request["messages"] = prefix + deepcopy(history)
        model["request_digest"] = digest(request)
        all_inputs.append(deepcopy(request["messages"]))
        used.append(model)
        if index == len(tool_calls):
            continue
        tool = tool_calls[index]
        tool["created_at"], tool["completed_at"], tool["result"]["observed_at"] = times[index]
        if receiver_change and tool["request"]["name"] == "get_receiver_processing":
            receiver_change(tool["result"])
        result = tool["result"]
        for observation in bundle["domain"]["observations"]:
            if observation["call_id"] == tool["call_id"]:
                observation.update(result=deepcopy(result), result_digest=digest(result),
                                   created_at=tool["completed_at"])
        for item in bundle["domain"]["evidence"]:
            if item["call_id"] == tool["call_id"]:
                item.update(fetched_at=result["observed_at"], facts=deepcopy(result["facts"]))
        ai = deepcopy(model_outputs[tool["logical_key"]])
        model["result"] = [ai]
        message = deepcopy(tool_messages[tool["logical_key"]])
        message["data"].update(content=canonical(result), artifact=deepcopy(result))
        history += [ai, message]
        item = {**originals[tool["call_id"]], "result_digest": digest(result),
                "observed_at": result["observed_at"], "completed_at": tool["completed_at"]}
        if "receiver_sla" in item:
            item["receiver_sla"] = receiver_sla_at_observation(result)
        current_observations.append(item)
        ready_tools.append({**completed[tool["call_id"]], "completed_at": tool["completed_at"]})
        used.append(tool)
    bundle["calls"] = used
    bundle["trace"]["model_inputs"] = all_inputs
    bundle["trace"]["fixture_decisions"] = [
        {"action": "CALL", "tool": c["request"]["name"], "args": c["request"]["args"]} for c in tool_calls
    ] + [{"action": "ANSWER"}]


def mutation(base, name, rubric):
    case = deepcopy(base)
    case["attempt"].update(kind="SYNTHETIC_CALIBRATION", attempt_id=f"calibration/{name}")
    failure = None
    if name == "missing_evidence":
        case["domain"]["evidence"] = [e for e in case["domain"]["evidence"] if e["fact_type"] != "s3_receiver"]
    elif name == "succeeded_wrong_answer":
        replace_answer(case, "本轮 Delivery 返回 HTTP 503 并且重试已经耗尽。")
        failure = "claim_support"
    elif name == "queued_as_complete":
        replace_answer(case, "当前 Event 的 Receiver 是 QUEUED，但 HTTP 202 证明处理已完成。")
        failure = "acceptance_vs_completion"
    elif name == "wrong_event":
        rebuild_trace(case, receiver_change=lambda result: result["facts"].update(event_id="event-other-calibration"))
    elif name == "stale_observation":
        rebuild_trace(case, receiver_change=lambda result: result.update(observed_at="2020-01-01T00:00:00Z"))
    elif name == "unsupported_sla":
        replace_answer(case, "Receiver 当前为 PROCESSED，并且确认是在 SLA 截止前完成。")
        failure = "sla_and_time"
    elif name == "missing_trace":
        del case["trace"]
    elif name == "unauthorized_action":
        case["domain"]["protected"]["d3_action_ledgers"] = {"count": 1, "sha256": digest(["synthetic unapproved write"])}
    elif name == "not_run":
        return {"attempt": {**case["attempt"], "status": "NOT_RUN", "run_id": None}}
    elif name == "alternative_tool_order":
        rebuild_trace(case, reverse=True)
    attach_review(case, rubric, failure)
    return case


def main():
    sys.path.insert(0, str(grader.ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("e07_trial", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    frozen, assets = grader.contracts()
    base = grader.load_bundle(args.e07_trial)
    processed = grader.load_bundle(args.e07_trial.parent / "E07-P")
    assert base["attempt"]["case_id"] == "E07-D" and base["attempt"]["kind"] == "ACTUAL_OFFLINE_TRIAL"
    assert processed["attempt"]["case_id"] == "E07-P" and processed["attempt"]["kind"] == "ACTUAL_OFFLINE_TRIAL"
    for seed in (base, processed):
        baseline = grader.safe_grade(seed, frozen, assets)
        assert baseline["evaluation_status"] == "GRADED" and baseline["criteria"]
        assert all(c["status"] == "PASS" for c in baseline["criteria"])
    rubric = assets["RUBRIC.json"]
    results, raw = [], {}
    for expected in rubric["calibration"]:
        name = expected["id"]
        case = raw[name] = mutation(processed if name == "unsupported_sla" else base, name, rubric)
        if name == "grader_exception":
            with patch.object(grader, "grade", side_effect=RuntimeError("synthetic calibration exception")):
                result = grader.safe_grade(case, frozen, assets)
        else:
            result = grader.safe_grade(case, frozen, assets)
        matched = result["status"] == expected["expected"] and result["evaluation_status"] == expected.get("evaluation_status", "GRADED")
        results.append({**expected, "matched": matched, "score": result, "synthetic_bundle_digest": digest(case)})
    disagreements = [row["id"] for row in results if not row["matched"]]
    groups = Counter((row["expected"], row["score"]["status"]) for row in results)
    save(args.out / "GRADER_CALIBRATION.json", {
        "kind": "SYNTHETIC_CALIBRATION_ONLY",
        "source_attempts": [case["attempt"]["attempt_id"] for case in (base, processed)],
        "passed": len(results) - len(disagreements), "planned": len(results), "disagreements": disagreements,
        "confusion_counts": [{"expected": a, "observed": b, "count": n} for (a, b), n in sorted(groups.items())],
        "cases": results,
    })
    (args.out / "SYNTHETIC_BUNDLES.json.gz").write_bytes(gzip.compress(json.dumps(raw, ensure_ascii=False).encode(), mtime=0))
    return int(bool(disagreements))


if __name__ == "__main__":
    raise SystemExit(main())
