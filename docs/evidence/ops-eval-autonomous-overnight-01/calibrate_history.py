"""Check evidence rules with known development traces and read-only synthetic copies."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
for stage in ("ops-eval-03-b-preflight", "ops-eval-03-a-live-01", "ops-eval-03-a-preflight", "ops-eval-02-a"):
    sys.path.append(str(EVIDENCE / stage))

from transport import sdk_messages_match


def load(name):
    return json.loads((EVIDENCE / name).read_bytes())


def observation(calls, tool):
    [row] = [item["result"] for item in calls if item["request"].get("name") == tool]
    return row


def valid_excerpt(diff):
    for side in ("base", "target"):
        text = diff.get(f"{side}_excerpt")
        if not text or not all(diff.get(f"{side}_{field}") for field in ("version", "doc_id", "location")):
            return False
        if sha256(text.encode()).hexdigest() != diff.get(f"{side}_excerpt_digest"):
            return False
    return True


def sdk_tool_call(arguments, call_id="example-tool"):
    return [{"role": "assistant", "tool_calls": [
        {"id": call_id, "function": {"name": "example_read", "arguments": arguments}},
    ]}]


def run():
    event_calls = load("ops-eval-03-a-live-01/raw/E07-D/calls.json")
    order = observation(event_calls, "get_order_status")["facts"]
    delivery = observation(event_calls, "get_callback_delivery")["facts"]
    receiver = observation(event_calls, "get_receiver_processing")["facts"]
    target = delivery["event_id"]
    assert delivery["receiver_http_status"] == 202

    protocol_calls = load("ops-eval-03-b-live-01/raw/A-PROTOCOL/calls.json")
    compare = observation(protocol_calls, "compare_scoped_protocols")
    protocol = load("ops-eval-02-b/CASES.json")
    found = re.findall(r"retry_at=(\d{4}-\d{2}-\d{2}T[\d:]+Z)", json.dumps(protocol))
    [retry_at] = found
    historical_due = datetime.fromisoformat(retry_at)
    compared_at = datetime.fromisoformat(compare["compared_at"])
    example = compare["diff_evidence"][0]
    expected = sdk_tool_call('{"a":"by_event","b":1}')
    cases = [
        ("event/order_unsupported_event_id", False, order["body"].get("event_id") == target),
        ("event/receiver_links_current_target", True, receiver["event_id"] == target),
        ("event/receiver_wrong_event", False, {**receiver, "event_id": "different-event"}["event_id"] == target),
        ("event/queued_proves_completion", False, receiver["status"] == "PROCESSED"),
        ("protocol/comparison_excerpts_verifiable", True, valid_excerpt(example)),
        ("protocol/compare_excerpt_tampered", False, valid_excerpt({**example, "target_excerpt": "modified"})),
        ("protocol/historical_retry_elapsed", True, historical_due < compared_at),
        ("wire/keys_reordered", True, sdk_messages_match(sdk_tool_call('{"b":1,"a":"by_event"}'), expected)),
        ("wire/duplicate_key", False, sdk_messages_match(sdk_tool_call('{"a":"by_event","b":1,"b":1}'), expected)),
        ("wire/value_changed", False, sdk_messages_match(sdk_tool_call('{"b":2,"a":"by_event"}'), expected)),
        ("wire/id_changed", False, sdk_messages_match(sdk_tool_call('{"b":1,"a":"by_event"}', "other"), expected)),
    ]
    return {
        "scope": "KNOWN_DEVELOPMENT_CALIBRATION_ONLY",
        "cases": [{"id": name, "expected": expected, "actual": actual, "match": expected == actual}
                  for name, expected, actual in cases],
        "historical_retry_timestamp": retry_at, "comparison_timestamp": compare["compared_at"],
        "historical_material_elapsed_seconds": (compared_at - historical_due).total_seconds(),
        "provider_requests": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = run()
    with args.out.open("xb") as file:
        file.write((json.dumps(output, indent=2) + "\n").encode())
    passed = sum(case["match"] for case in output["cases"])
    planned = len(output["cases"])
    print(f"Evidence calibration: {passed}/{planned}")
    raise SystemExit(passed != planned)
