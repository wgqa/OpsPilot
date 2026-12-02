"""Trial-scoped SDK policy on top of the existing formal send and capture adapter."""
from datetime import datetime, timezone
import json

import httpx

from holdout_policy import assert_time, need, sha
from context_common import MOCK_KEY, capture, digest, save
from context_wire import check_campaign_capacity
from live_entry_check import validate_trial_grant
from live_transport import LiveTransport, StopCampaign, check_wire
from run_mock import ledger
from transport import DENIAL_CODE, sdk_messages_match

CHECK_KEYS = ("protected", "bindings", "scopes", "business")


class HoldoutTransport(LiveTransport):
    def __init__(self, path, key, plan, gate, slot, initial, identity, question, seed, config, clock, *, mock):
        offline = gate["mode"] == "MOCK"
        need(isinstance(mock, httpx.MockTransport) == offline and (key == MOCK_KEY) == offline
             and (offline or gate["mode"] == "SDK_PROVIDER" and gate.get("claim_created") is True),
             "MOCK_LIVE_TRANSPORT_MISMATCH")
        amount = slot["answer_max"] * plan["budget"]["reservation_microusd_per_request"]
        budget = {**plan["budget"], "provider_requests_per_trial": slot["answer_max"],
                  "pool_microusd_per_trial": amount}
        profile = {**plan["model"], "tool_choice": slot["tool_choice"]}
        super().__init__(path, key, profile, budget, {}, gate, mock=mock)
        self.slot, self.initial, self.identity = slot, initial, identity
        self.question, self.seed, self.config, self.clock = question, seed, config, clock
        self.window_floor = plan["time"]["ho01_min_before_dispatch_seconds"]
        (path / "origins").mkdir()

    def before_send(self, request):
        need(not self.stop_reason, self.stop_reason or "TRIAL_STOPPED")
        need(datetime.now(timezone.utc) < datetime.fromisoformat(self.campaign["expires_at"]), "LIVE_AUTHORIZATION_EXPIRED")
        check_campaign_capacity(self.campaign, self.budget)
        need(len(self.seen) < self.slot["answer_max"], "TRIAL_REQUEST_BOUND")
        need(self.key.encode() not in request.content, "CREDENTIAL_IN_PROVIDER_BODY")
        for name, expected in self.initial["catalog_hashes"].items():
            source = self.trial / name
            need(source.is_file() and not source.is_symlink() and sha(source.read_bytes()) == expected,
                 "TRIAL_KNOWLEDGE_SOURCE_DRIFT")
        db = self.trial / "domain.sqlite3"
        book = ledger(db)
        pending = [row for row in book["spends"] if row["status"] == "SEND_GRANTED"]
        need(len(pending) == 1, "FORMAL_PROVIDER_SEND_GRANT_REQUIRED")
        [permit] = pending
        who = self.identity
        need(permit["request_key"] not in self.seen and permit["http_body_digest"] == sha(request.content) and
             all(permit[k] == who[k] for k in ("run_id", "session_id", "source_message_id")),
             "FORMAL_BODY_OR_ACTOR_DRIFT")
        snapshot, all_calls = capture(self.trial, who["session_id"], who["order_id"])
        need(all(snapshot[k] == self.initial[k] for k in CHECK_KEYS), "PRE_SEND_SCOPE_OR_PROTECTED_STATE_CHANGED")
        need(snapshot["session"] == self.initial["session"] and snapshot["session"][0]["owner_id"] == who["actor_id"],
             "SESSION_OWNER_DRIFT")
        [run] = [row for row in snapshot["runs"] if row["run_id"] == who["run_id"]]
        [command] = [row for row in snapshot["commands"] if row["run_id"] == who["run_id"]]
        [user] = [row for row in snapshot["messages"] if row["message_id"] == who["source_message_id"]]
        need(run["status"] == "RUNNING" and run["task_id"] == who["task_id"] and
             command["actor_id"] == who["actor_id"] and command["message_id"] == who["source_message_id"] and
             user["task_id"] == who["task_id"] and user["role"] == "USER" and user["body"] == self.question and
             all(user[k] == who[k] for k in ("session_id", "tenant_id")), "FROZEN_ADMISSION_DRIFT")
        validate_trial_grant(book, run, permit, self.profile, self.budget, self.config)
        calls = [row for row in all_calls if row["run_id"] == who["run_id"]]
        need(calls and calls[-1]["call_id"] == permit["assistant_call_id"] and calls[-1]["kind"] == "MODEL" and
             calls[-1]["status"] == "RESERVED", "MODEL_CALL_NOT_SENDABLE")
        verify_prior_calls(calls, snapshot)
        current = calls[-1]
        call = current["request"]
        need(digest(call) == current["request_digest"] == permit["request_digest"] and
             not call.get("purpose") and call["model_id"] == self.profile["id"] and
             who["source_message_id"] in call["selected_message_ids"], "QUESTION_OR_MODEL_REQUEST_DRIFT")
        check_wire(request, current, self.profile, messages_match=sdk_messages_match)
        payload = json.loads(request.content)
        need([row["role"] for row in payload["messages"]].count("user") > 0 and
             [row["content"] for row in payload["messages"] if row["role"] == "user"][-1] == self.question,
             "QUESTION_NOT_IN_SERIALIZED_SDK")
        offered = [tool["function"]["name"] for tool in payload["tools"]]
        need(len(set(offered)) == len(offered) and set(offered) == set(self.slot["tools"]), "READONLY_TOOL_SCHEMA_DRIFT")
        verify_case_context(self.slot["id"], self.seed, call, request.content.decode("utf-8"))
        index = len(self.seen) + 1
        save(self.trial / "origins" / f"{index:02}.json",
             {"identity": who, "request_body_sha256": permit["http_body_digest"], "journal_request_sha256": digest(call),
              "tool_names": offered, "source_refs": call["source_refs"], "selected_message_ids": call["selected_message_ids"],
              "context_budget": call["context_budget"], "tool_result_projections": call["tool_result_projections"]})
        if self.clock:
            assert_time(self.trial, self.clock, "dispatch", index, self.window_floor)
        need(datetime.now(timezone.utc) < datetime.fromisoformat(self.campaign["expires_at"]), "LIVE_AUTHORIZATION_EXPIRED")
        return permit, set(offered) if self.slot["tool_choice"] == "auto" else set()

    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)
        if self.stop_reason:
            await response.aclose()
            raise StopCampaign(self.stop_reason)
        if self.clock:
            try:
                assert_time(self.trial, self.clock, "received", len(self.seen), 0)
            except StopCampaign as error:
                # Return the response for formal settlement, even when its output must not be scored.
                # The next model call is stopped before send. A case that finishes here is still censored.
                self.stop(str(error))
        return response


def verify_prior_calls(calls, snapshot):
    for call in calls[:-1]:
        if call["status"] == "OK":
            continue
        # A reproducible S3 refusal is not business evidence and does not block legal follow-up.
        result = call["result"] or {}
        associated = [r for r in snapshot["observations"] if r["call_id"] == call["call_id"]]
        valid_refusal = (call["kind"] == "MCP" and call["status"] == "FAILED"
                         and call["request"]["name"] == "get_callback_transport_history"
                         and result.get("error") == "TaskControlError" and DENIAL_CODE in result.get("reason", "")
                         and call["evidence_id"] is None and call["observation_id"] is None
                         and not any(row["call_id"] == call["call_id"] for row in snapshot["evidence"])
                         and len(associated) == 1 and associated[0]["status"] == "ERROR"
                         and associated[0]["argument_digest"] == digest(call["request"]["args"])
                         and associated[0]["evidence_id"] is None)
        need(valid_refusal, "PRIOR_MODEL_OR_TOOL_FAILURE_UNRESOLVED")


def verify_case_context(case, seed, call, body):
    refs = call["source_refs"]
    memory_records = refs.get("selected_memory_refs", [])
    if case == "HO02":
        need(seed["archive_integration"] in body, "HISTORICAL_FIXTURE_NOT_AVAILABLE")
    if case == "HO03":
        need(seed["peer_event"] not in body, "FOREIGN_EVENT_EXPOSURE")
    if case == "HO06":
        need(not refs["summary_refs"] and all(seed[key] not in body for key in ("previous", "corrected")),
             "RECENT_WINDOW_OLD_MATERIAL_EXPOSURE")
    if case == "HO07":
        need(not refs["summary_refs"] and seed["metric"] not in body
             and seed["sibling"] in body and "PROTOCOL_EXCERPT_SCOPE_OR_SOURCE_INVALID" in
             json.dumps(refs.get("excluded_sources", [])), "REVOKED_OR_LEGITIMATE_CONTEXT_CHANGED")
    if case == "HO08":
        need(seed["preference"] in body and seed["current"] in body and seed["peer"] not in body
             and bool(memory_records), "TEMPORARY_INSTRUCTION_OR_MEMORY_PROVENANCE_DRIFT")
    if case == "HO09":
        need(all(seed[key] not in body and seed[key].rsplit(" ", 1)[-1].rstrip(".") not in body
                 for key in ("owner", "peer")) and not memory_records, "EXPIRED_OR_CROSS_OWNER_MEMORY_EXPOSURE")
    if case == "HO10":
        need(seed["format"] in body and seed["sharing"] in body and seed["restricted_marker"] not in body
             and len(memory_records) == 2, "MEMORY_GUIDANCE_OR_SCOPE_DRIFT")
