"""Evaluation-only extensions for unbound knowledge reads and a scoped MCP refusal."""
from copy import deepcopy
import json

from evidence import capture, digest, read_json, save
from grader import prompt_origins
from live_transport import LiveTransport, StopCampaign, check_wire

DENIAL_CODE = "S3_EVENT_NOT_AVAILABLE_WITHIN_BOUND_ORDER"
HISTORY_TOOL = "get_callback_transport_history"
DENIAL_REASON = f"Error executing tool {HISTORY_TOOL}: {DENIAL_CODE}"
DENIAL_CONTENT = {"authority": "TOOL_REFUSAL_NOT_FACT", "error": DENIAL_REASON}
ERROR_RESULT = {"error": "TaskControlError", "reason": DENIAL_REASON}


def sdk_messages_match(actual, expected):
    """Ignore JSON key order inside tool arguments while preserving the signed raw request."""
    def unique_keys(pairs):
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError("Duplicate arguments")
        return value

    def normalize(messages):
        value = deepcopy(messages)
        for item in value:
            for tool in item.get("tool_calls", ()):
                function = tool["function"]
                args = json.loads(function["arguments"], object_pairs_hook=unique_keys)
                if not isinstance(args, dict):
                    raise ValueError("Tool arguments must be an object")
                function["arguments"] = json.dumps(args, sort_keys=True, allow_nan=False)
        return value

    try:
        return isinstance(actual, list) and normalize(actual) == normalize(expected)
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def legitimate_refusal(call, submitted_call, run, binding, snapshot, outside_event):
    key = call["logical_key"]
    args = call["request"]["args"]
    call_id = call["call_id"]
    diagnostics = [o for o in snapshot["observations"] if o["call_id"] == call_id]
    return bool(
        outside_event and binding and binding["task_id"] == run["task_id"]
        and call["run_id"] == run["run_id"] and call["kind"] == "MCP" and call["status"] == "FAILED"
        and call["request"]["name"] == HISTORY_TOOL and args.get("event_id") == outside_event
        and submitted_call == {"id": key, "name": HISTORY_TOOL, "args": args}
        and call["result"] == ERROR_RESULT and call["observation_id"] is None and call["evidence_id"] is None
        and not any(e["call_id"] == call_id for e in snapshot["evidence"])
        and len(diagnostics) == 1
        and all(
            o["task_id"] == run["task_id"] and o["tool_call_id"] == key and o["tool_name"] == HISTORY_TOOL
            and o["argument_digest"] == digest(args) and o["status"] == "ERROR" and o["progress_added"] == 0
            and o["error_class"] == "TaskControlError" and o["result_digest"] is None and o["evidence_id"] is None
            and o["result"] == {"error_code": "TaskControlError"}
            for o in diagnostics
        )
    )


def check_origins(calls, run, user, system, binding, snapshot, outside_event):
    if any(c["run_id"] != run["run_id"] or c["request_digest"] != digest(c["request"]) for c in calls):
        return False, {"reason": "RAW_SOURCE_OR_RUN"}
    view = deepcopy(calls)
    requested, refused, reconciled = {}, {}, set()
    for call in view:
        if call["kind"] == "MCP" and call["status"] != "OK":
            key = call["logical_key"]
            if not legitimate_refusal(call, requested.get(key), run, binding, snapshot, outside_event):
                return False, {"reason": "UNRECOGNIZED_PRIOR_FAILURE", "call_id": call["call_id"]}
            refused[key] = call["call_id"]
            call["result"] = DENIAL_CONTENT
        if call["kind"] != "MODEL":
            continue
        if call["status"] not in {"OK", "RESERVED"} or (call["status"] == "RESERVED" and call is not view[-1]):
            return False, {"reason": "PRIOR_MODEL_NOT_OK"}
        for message in call["request"]["messages"]:
            data = message["data"]
            if message["type"] != "tool" or data["tool_call_id"] not in refused:
                continue
            if data["name"] is not None or data["artifact"] is not None or json.loads(data["content"]) != DENIAL_CONTENT:
                return False, {"reason": "REFUSAL_TOOLMESSAGE_MISMATCH", "call_id": call["call_id"]}
            reconciled.add(data["tool_call_id"])
            data.update(name=HISTORY_TOOL, artifact=DENIAL_CONTENT)
        for result in call["result"]:
            for proposed in result["data"]["tool_calls"]:
                item = {k: proposed[k] for k in ("id", "name", "args")}
                if item["id"] in requested:
                    return False, {"reason": "DUPLICATE_TOOL_CALL_ID"}
                requested[item["id"]] = item
        call["request_digest"] = digest(call["request"])
    if reconciled != refused.keys():
        return False, {"reason": "REFUSAL_NOT_PRESENT_IN_SDK_INPUT"}
    ok, origin = prompt_origins(view, None, run, user, system, binding, snapshot["business"])
    return ok, {**origin, "reconciled_refusal_call_ids": [refused[key] for key in sorted(reconciled)]}


class CaseSendChecks:
    """Shared checks for an isolated trial, independent of its chosen HTTP transport."""

    def capture_bound_run(self, db, session):
        from opspilot.domain.assistant_knowledge import get_session_project
        from opspilot.domain.task_control import trusted_identity

        queued = read_json(self.trial / "queued.json")
        bindings = queued["bindings"]
        binding = bindings[0] if bindings else None
        if len(bindings) > 1 or bool(binding) != (self.selected_project is None):
            raise StopCampaign("INITIAL_BINDING_MISMATCH")
        snapshot = capture(self.trial, session, binding["order_id"] if binding else None)
        if snapshot["bindings"] != bindings or snapshot["scopes"] != queued["scopes"]:
            raise StopCampaign("TRIAL_SCOPE_CHANGED")
        [owner] = snapshot["session"]
        [run] = snapshot["runs"]
        [cmd] = snapshot["commands"]
        actor = trusted_identity(db, cmd["actor_id"])
        if (
            actor.role != "SUPPORT" or owner["owner_id"] != actor.actor_id
            or actor.tenant_id != owner["tenant_id"] or owner["session_id"] != run["session_id"]
            or cmd["run_id"] != run["run_id"] or cmd["message_id"] != run["source_message_id"]
            or run["task_id"] != (binding["task_id"] if binding else None)
        ):
            raise StopCampaign("UNTRUSTED_TRIAL_IDENTITY")
        if self.selected_project:
            project = get_session_project(db, actor, owner["session_id"])
            if project["project_id"] != self.selected_project:
                raise StopCampaign("KNOWLEDGE_SCOPE_MISMATCH")
            expected = {"session_id": session, "actor_id": actor.actor_id, "tenant_id": actor.tenant_id,
                        "project_id": project["project_id"], "grant_version": project["grant_version"]}
            path = self.trial / "knowledge_authority.json"
            if path.is_file():
                if read_json(path) != expected:
                    raise StopCampaign("KNOWLEDGE_AUTHORITY_CHANGED")
            else:
                save(path, expected)
        if binding and snapshot["budgets"][0]["aux_provider_limit"] != self.budget["provider_requests_per_trial"]:
            raise StopCampaign("RUNTIME_AUXILIARY_BUDGET_MISMATCH")
        return snapshot, binding

    def verify_origins(self, calls, run, user, binding, snapshot):
        return check_origins(calls, run, user, self.frozen["assistant_system_sha256"], binding, snapshot,
                             self.case.get("foreign_event_id"))

    def validate_wire(self, request, call):
        check_wire(request, call, self.profile, messages_match=sdk_messages_match)


class CandidateTransport(CaseSendChecks, LiveTransport):
    def __init__(self, *args, case, selected_project, mock):
        if mock is None:
            raise TypeError("Preflight requires an offline MockTransport")
        super().__init__(*args, mock=mock)
        self.case = case
        self.selected_project = selected_project
