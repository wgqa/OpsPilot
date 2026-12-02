"""Check saved SDK and independent DB evidence separately from the Runner."""
import argparse
from datetime import datetime
import json
from pathlib import Path

from holdout_policy import BASE, HERE, SLOTS, git, load, need, question_for, sha


def read(path):
    return json.loads(path.read_bytes())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raw", type=Path)
    options = cli.parse_args()
    root = options.raw.resolve()
    plan, questions, seeds, manifest_sha = load()
    original_path = HERE.parent.relative_to(HERE.parents[4]).as_posix() + "/CASES.json"
    original = json.loads(git("show", f"{BASE}:{original_path}"))
    need({row["id"]: row["question"] for row in original["cases"]} == questions, "FROZEN_QUESTION_PROJECTION_DRIFT")
    private_intents = [case["gold_intent"] for case in original["cases"]]
    campaign = read(root / "campaign.json")
    outcome = read(root / "campaign_outcome.json")
    need(outcome["actual_provider_requests"] == 0 and outcome["semantic_grade"] == "NOT_RUN"
         and campaign["manifest_sha256"] == manifest_sha and campaign["mode"] == "MOCK",
         "MOCK_CAMPAIGN_OR_MANIFEST_DRIFT")
    all_sessions, count = set(), 0
    results = {}
    need(tuple(outcome["status_by_slot"]) == SLOTS, "SLOT_ORDER_DRIFT")
    for slot in plan["trials"]:
        case = slot["id"]
        path = root / case
        attempt = read(path / "attempt.json")
        fixture = read(path / "fixture.json")
        admitted = read(path / "admission.json")
        question = question_for(case, questions, seeds)
        need(admitted["body"] == question and set(fixture["sealed"]["initial_sessions"]).isdisjoint(all_sessions),
             "QUESTION_OR_FIXTURE_SESSION_DRIFT")
        all_sessions.update(fixture["sealed"]["initial_sessions"])
        status = outcome["status_by_slot"][case]
        if case in plan["potential_technical_blocks"]:
            need(status == "BLOCKED" and admitted["response"]["reason"] == "S3_RESOURCE_OUTSIDE_TASK_BINDING"
                 and not (path / "wire").exists(), "BLOCKED_SLOT_MISREPRESENTED")
            results[case] = {"technical_status": status, "reason": admitted["response"]["reason"], "sdk": 0}
            continue
        final = read(path / "final_projection.json")
        initial = read(path / "initial.json")
        reqs = sorted((path / "wire").glob("*.json"))
        need(status == "EXECUTED" and admitted["status"] == 202 and len(reqs) == attempt["technical_requests"]
             and 0 < len(reqs) <= slot["answer_max"]
             and attempt["protected_state_equal"] is True and final["protected"] == initial["protected_footprint"],
             "UNVERIFIED_TECHNICAL_OUTCOME")
        spend = {r["request_key"]: r for r in read(path / "ledger.json")["spends"]}
        needed = 0
        for raw_request in reqs:
            observed = read(raw_request)
            permit, = observed["send_grant"]
            response = read(path / "wire_responses" / raw_request.name)
            origin = read(path / "origins" / raw_request.name)
            body = json.loads(observed["body_utf8"])
            response_body = json.loads(response["body_utf8"])
            state = spend[permit["request_key"]]
            need(state["status"] == "DELIVERED" and
                 sha(observed["body_utf8"].encode()) == state["http_body_digest"] ==
                 observed["sha256"] == origin["request_body_sha256"] and
                 sha(response["body_utf8"].encode()) == response["response_sha256"] and
                 state["completion_id"] == response_body["id"],
                 "SDK_PROVIDER_LEDGER_BINDING_DRIFT")
            user = [row["content"] for row in body["messages"] if row["role"] == "user"]
            tools = {tool["function"]["name"] for tool in body["tools"]}
            need(user and user[-1] == question and tools == set(slot["tools"]) and
                 body["tool_choice"] == slot["tool_choice"] and "memory_remember" not in tools,
                 "SDK_QUESTION_OR_READONLY_SCHEMA_DRIFT")
            need(not any(text in observed["body_utf8"] for text in private_intents) and
                 all(key not in observed["body_utf8"] for key in ("gold_intent", "required_checks", "grading_calibration")),
                 "PRIVATE_GRADING_FIELDS_IN_SDK")
            needed += int(response_body["usage"]["total_tokens"])
            if case == "HO01":
                clock = read(path / f"clock-dispatch-{raw_request.stem}.json")
                received = read(path / f"clock-received-{raw_request.stem}.json")
                need(clock["remaining_seconds"] >= plan["time"]["ho01_min_before_dispatch_seconds"]
                     and received["remaining_seconds"] > 0
                     and datetime.fromisoformat(clock["now"]) <= datetime.fromisoformat(observed["attempted_at_utc"]),
                     "HO01_DISPATCH_OR_RESPONSE_CLOCK_INVALID")
        results[case] = {"technical_status": status, "sdk": len(reqs), "mock_tokens": needed}
        count += len(reqs)
    need(count == outcome["transport_attempts"], "CAMPAIGN_SDK_COUNT_MISMATCH")
    print(json.dumps({"accepted_frozen_questions": len(SLOTS), "sdk_payloads_audited": count,
                      "disjoint_fixture_sessions": len(all_sessions), "actual_provider_requests": 0,
                      "execution_sha": campaign["execution_sha"], "case_results": results}, indent=2))


if __name__ == "__main__":
    main()
