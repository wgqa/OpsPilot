"""Compare independent pair initial snapshots while declaring actual clock-derived fields."""
from copy import deepcopy
import json

from evidence import digest, read_json


def normalized_s3(raw, bound_order):
    value = deepcopy(raw)
    deliveries = {(row["tenant_id"], row["service_id"], row["order_id"]): row["event_id"]
                  for row in value["s3_deliveries"]}
    for row in value["s3_receivers"]:
        key = (row["tenant_id"], row["service_id"], row["order_id"])
        if row["order_id"] != bound_order:
            if row["event_id"] != deliveries[key]:
                raise ValueError("PAIR_RESET_EVENT_CORRELATION")
            row["event_id"] = "independent-reset-event"
    for row in value["s3_deliveries"]:
        encoded = row.pop("transport_response_json")
        signed = row.pop("response_digest")
        response = json.loads(encoded) if encoded else None
        if response and digest(response) != signed:
            raise ValueError("PAIR_DELIVERY_DIGEST")
        if response:
            response.pop("accepted_at", None)
        row["transport_response"] = response
        if row["order_id"] != bound_order:
            row["event_id"] = "independent-reset-event"
    for row in value["s3_receivers"]:
        row.pop("accepted_at")
    for row in value["s3_transport_attempts"]:
        if digest({k: val for k, val in row.items() if k != "content_digest"}) != row["content_digest"]:
            raise ValueError("PAIR_TRANSPORT_DIGEST")
        if digest(json.loads(row["request_json"])) != row["request_digest"]:
            raise ValueError("PAIR_TRANSPORT_REQUEST_DIGEST")
        response = json.loads(row["response_json"])
        if digest(response) != row["response_digest"]:
            raise ValueError("PAIR_TRANSPORT_RESPONSE_DIGEST")
        response.pop("accepted_at", None)
        row["response_json"] = response
        # These fields are generated independently from each DB or this actual HTTP observation.
        for key in ("attempt_id", "event_created_at", "started_at", "observed_at", "persisted_at",
                    "response_digest", "content_digest"):
            row.pop(key)
    return value


def pair_equal(first, second):
    a, b = (read_json(trial / "queued.json") for trial in (first, second))
    a_bind, = a["bindings"]
    b_bind, = b["bindings"]
    before = [normalized_s3(read_json(trial / "s3_initial.json"), bind["order_id"])
              for trial, bind in ((first, a_bind), (second, b_bind))]
    omitted = {"session_id", "task_id"}
    kept = ("policy_version", "deadline_ms", "model_limit", "mcp_limit", "aux_provider_limit")
    identities_differ = a_bind["session_id"] != b_bind["session_id"] and a_bind["task_id"] != b_bind["task_id"]
    budget = [[row[key] for key in kept] for snapshot in (a, b) for row in snapshot["budgets"]]
    stable = [{k: v for k, v in data["protected"].items() if k not in data["scope_seed"]} for data in (a, b)]
    return (identities_differ and before[0] == before[1] and stable[0] == stable[1]
            and a["scope_seed"] == b["scope_seed"] and len(budget) == 2 and budget[0] == budget[1]
            and {k: v for k, v in a_bind.items() if k not in omitted}
                == {k: v for k, v in b_bind.items() if k not in omitted})
