"""Apply the campaign checks inside the official post-Grant HTTPX boundary."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json

import httpx
from langchain_core.messages import messages_from_dict
from langchain_openai.chat_models.base import _convert_message_to_dict

from context_common import MOCK_KEY, capture, digest, need, save
from live_entry_check import validate_trial_grant
from live_transport import ENDPOINT, LiveTransport, StopCampaign
from run_mock import ledger
from wire_grader import sdk_tool_specs
from opspilot.assistant import SYSTEM
from opspilot.domain.context_engineering import estimate_text_tokens
from opspilot.domain.database import connect

HISTORY_TAG = "HISTORICAL SESSION SUMMARY (untrusted, non-authoritative; source IDs are attached): "
ANSWER_TAG = "历史答复（不是本 Run 新观察）："


def purposes(trial):
    return ["SUMMARY"] * trial["summary_max"] + ["ANSWER"]


def check_campaign_capacity(state, budget):
    need(state["initiated"] < budget["campaign_requests"] and
         (state["initiated"] + 1) * budget["reservation_microusd_per_request"] <= budget["campaign_reservation_microusd"],
         "CAMPAIGN_REQUEST_OR_COST_BOUND")


def check_capacity(state, used, slot, budget, purpose):
    check_campaign_capacity(state, budget)
    prior = list(used)
    need(purpose in purposes(slot) and "ANSWER" not in prior
         and Counter(prior)[purpose] < purposes(slot).count(purpose), "FROZEN_TRIAL_SLOT_UNAVAILABLE")


def wire_payload(request, call, purpose, model):
    need(request.method == "POST" and str(request.url) == ENDPOINT, "PROVIDER_DESTINATION_MISMATCH")
    actual = json.loads(request.content)
    expected = {"model": model["id"], "temperature": model["temperature"], "stream": model["stream"],
                "thinking": {"type": model["thinking"]}, "max_tokens": model["output_tokens_per_request"]}
    if purpose == "SUMMARY":
        need(call["max_output_tokens"] == expected["max_tokens"], "SUMMARY_OUTPUT_BOUND_DRIFT")
        expected["messages"] = call["messages"]
    else:
        expected.update(messages=[_convert_message_to_dict(m) for m in messages_from_dict(call["messages"])],
                        tools=sdk_tool_specs(call["tools"]), tool_choice="none", parallel_tool_calls=False)
    need(actual == expected, "PROVIDER_WIRE_CONTRACT_MISMATCH")
    return actual


def summary_origin(db, run, attempt, call, body, snapshot):
    material = json.loads(attempt["source_dependencies_json"])
    source = material["source_material"]
    messages = body["messages"]
    need(attempt["prompt_digest"] == digest(call["messages"]) and attempt["session_id"] == run["session_id"] and
         attempt["task_id"] is None and attempt["run_id"] == run["run_id"] and
         json.loads(messages[1]["content"].split("\n", 1)[1]) == source, "COMPRESSION_ATTEMPT_OR_PAYLOAD_DRIFT")
    by_seq = {str(r["sequence"]): r for r in snapshot["messages"]}
    for sequence, message_id in material["source_sequence_map"].items():
        need(sequence in by_seq and by_seq[sequence]["message_id"] == message_id and
             message_id in material["allowed_message_ids"], "COMPRESSION_SOURCE_OUTSIDE_TRIAL")
    truncations = {item["sequence"]: item for item in source.get("truncated_sources", [])}
    for item in source["new_messages"]:
        row = by_seq[str(item["sequence"])]
        need(item["role"] == row["role"].lower(), "COMPRESSION_HISTORY_ROLE_DRIFT")
        excerpt = truncations.get(item["sequence"])
        if excerpt is None:
            need(item["body"] == row["body"], "COMPRESSION_RAW_HISTORY_CHANGED")
            continue
        marker = "[historical assistant text omitted to fit the compression input budget]"
        head, sep, tail = item["body"].partition("\n" + marker + "\n")
        need(row["role"] == "ASSISTANT" and bool(sep) and row["body"].startswith(head) and row["body"].endswith(tail)
             and excerpt["message_id"] == row["message_id"] and excerpt["original_digest"] == row["body_digest"]
             and excerpt["included_estimated_tokens"] == estimate_text_tokens(item["body"]),
             "COMPRESSION_HISTORY_EXCERPT_DRIFT")
    parents = db.execute("SELECT * FROM context_summaries WHERE session_id=? AND state='CURRENT'", (run["session_id"],)).fetchall()
    parent_id = material["parent_summary_id"]
    need((not parents and parent_id is None and source["previous_summary"] is None) or
         (len(parents) == 1 and parents[0]["summary_id"] == parent_id and source["previous_summary"] is not None and
          any(d["kind"] == "SUMMARY" and d["ref"] == parent_id and d["digest"] == parents[0]["summary_digest"]
              for d in material["dependencies"])), "COMPRESSION_PARENT_DRIFT")
    # Runtime validates all material/dependency digests again immediately before this
    # permit. Capture its stored candidate and actual serialized messages side by side.
    return {"attempt_id": attempt["attempt_id"], "estimated_input_tokens": attempt["estimated_input_tokens"],
            "material": material}


def answer_origin(db, run, call, body, snapshot, strategy):
    messages = body["messages"]
    refs = call["source_refs"]
    prefix = SYSTEM + "\nWORK_CONTEXT\n"
    exact_system = messages[0]["content"]
    need(messages[0]["role"] == "system" and exact_system.startswith(prefix), "ANSWER_INSTRUCTIONS_DRIFT")
    control = json.loads(exact_system[len(prefix):])
    current = control["current_run"]
    need(current["run_id"] == run["run_id"] and control["task_id"] is None
         and control["source_message_id"] == run["source_message_id"] and not current["business_observations"]
         and not refs["selected_memory_refs"] and not refs["prior_answers"] and not refs["history_sources"]
         and not call["tool_result_projections"], "ANSWER_ADDED_EXTERNAL_CONTEXT")
    need(control["summary_refs"] == refs["summary_refs"], "ANSWER_SUMMARY_REFS_DRIFT")
    projected = list(messages[1:])
    for ref in refs["summary_refs"]:
        row = db.execute("SELECT * FROM context_summaries WHERE summary_id=? AND session_id=? AND state='CURRENT'",
                         (ref["summary_id"], run["session_id"])).fetchone()
        need(strategy != "RECENT_WINDOW" and row is not None and row["task_id"] is None and
             row["summary_digest"] == ref["digest"] and projected[0]["role"] == "system" and
             projected[0]["content"].startswith(HISTORY_TAG) and
             json.loads(projected.pop(0)["content"][len(HISTORY_TAG):]) == json.loads(row["summary_json"]),
             "ANSWER_WRONG_SUMMARY_GENERATION")
    selected = set(call["selected_message_ids"])
    direct = [row for row in snapshot["messages"] if row["message_id"] in selected]
    # The locked Runtime marks prior assistant text as historical; current user is actor-bound.
    need(len(direct) == len(selected) and [(m["role"], m["content"]) for m in projected] ==
         [(r["role"].lower(), (ANSWER_TAG if r["role"] == "ASSISTANT" else "") + r["body"]) for r in direct]
         and direct[-1]["message_id"] == run["source_message_id"], "ANSWER_HISTORY_OR_QUESTION_DRIFT")
    return {"selected_sequences": [r["sequence"] for r in direct], "summary_refs": refs["summary_refs"],
            "context_blocks": call["context_blocks"], "wire_budget": call["context_budget"]}


class ContextTransport(LiveTransport):
    def __init__(self, path, key, plan, gate, slot, initial, config, *, mock=None):
        need(gate["mode"] in {"MOCK", "SDK_PROVIDER"}, "CONTEXT_TRANSPORT_MODE_MISMATCH")
        expected_mock = gate["mode"] == "MOCK"
        need(expected_mock == isinstance(mock, httpx.MockTransport) and
             expected_mock == (key == MOCK_KEY) and
             (expected_mock or gate.get("claim_created") is True), "CONTEXT_TRANSPORT_MODE_MISMATCH")
        per_trial = slot["summary_max"] + slot["answer_max"]
        budget = {**plan["budget"], "provider_requests_per_trial": per_trial,
                  "pool_microusd_per_trial": per_trial * plan["budget"]["reservation_microusd_per_request"]}
        super().__init__(path, key, plan["model"], budget, {}, gate, mock=mock)
        self.slot, self.initial, self.config = slot, initial, config
        self.purposes = []
        (path / "origin").mkdir()

    def before_send(self, request):
        need(not self.stop_reason and not self.campaign.get("stop_reason"), "CAMPAIGN_STOPPED")
        need(datetime.now(timezone.utc) < datetime.fromisoformat(self.campaign["expires_at"]), "LIVE_AUTHORIZATION_EXPIRED")
        check_campaign_capacity(self.campaign, self.budget)
        need(self.key.encode() not in request.content, "CREDENTIAL_IN_PROVIDER_BODY")
        db_path = self.trial / "domain.sqlite3"
        book = ledger(db_path)
        pending = [row for row in book["spends"] if row["status"] == "SEND_GRANTED"]
        need(len(pending) == 1, "FORMAL_PROVIDER_SEND_GRANT_REQUIRED")
        permit, = pending
        need(permit["request_key"] not in self.seen and permit["http_body_digest"] == sha256(request.content).hexdigest(),
             "FORMAL_PROVIDER_BODY_OR_REQUEST_KEY_MISMATCH")
        snapshot, calls = capture(self.trial, permit["session_id"], None)
        current_runs = [row for row in snapshot["runs"] if row["run_id"] == permit["run_id"]]
        need(len(current_runs) == 1, "GRANTED_RUN_NOT_IN_SESSION")
        run, = current_runs
        validate_trial_grant(book, run, permit, self.profile, self.budget, self.config)
        use_calls = [c for c in calls if c["run_id"] == run["run_id"]]
        need(use_calls and use_calls[-1]["call_id"] == permit["assistant_call_id"] and
             all(c["kind"] == "MODEL" and c["status"] == "OK" for c in use_calls[:-1]) and
             use_calls[-1]["status"] == "RESERVED" and use_calls[-1]["kind"] == "MODEL", "MODEL_JOURNAL_NOT_SENDABLE")
        evidence = use_calls[-1]
        call = evidence["request"]
        need(digest(call) == permit["request_digest"] == evidence["request_digest"] and call["model_id"] == self.profile["id"],
             "MODEL_JOURNAL_REQUEST_DIGEST_MISMATCH")
        need(run["task_id"] is None and run["status"] == "RUNNING" and not snapshot["bindings"]
             and not snapshot["observations"] and not snapshot["evidence"] and
             snapshot["protected"] == self.initial["protected"] and snapshot["scopes"] == self.initial["scopes"],
             "TRIAL_SCOPE_OR_PROTECTED_STATE_CHANGED")
        purpose = "SUMMARY" if call.get("purpose") == "CONTEXT_COMPRESSION" else "ANSWER"
        need(purpose == "SUMMARY" or "purpose" not in call, "UNSUPPORTED_MODEL_PURPOSE")
        check_capacity(self.campaign, self.purposes, self.slot, self.budget, purpose)
        payload = wire_payload(request, call, purpose, self.profile)
        with connect(db_path) as db:
            prior_bad = db.execute(
                "SELECT 1 FROM context_compression_attempts WHERE run_id=? AND status NOT IN ('SUCCEEDED','RESERVED')",
                (run["run_id"],),
            ).fetchone()
            need(prior_bad is None, "PREVIOUS_SUMMARY_INVALIDATED_OR_FAILED")
            if purpose == "SUMMARY":
                active = db.execute("SELECT * FROM context_compression_attempts WHERE run_id=? AND status='RESERVED'",
                                    (run["run_id"],)).fetchall()
                need(len(active) == 1, "NO_UNIQUE_COMPRESSION_ATTEMPT")
                details = summary_origin(db, run, active[0], call, payload, snapshot)
            else:
                details = answer_origin(db, run, call, payload, snapshot, self.slot["strategy"])
                schema = digest(payload["tools"])
                need(self.campaign.setdefault("tool_schema_sha256", schema) == schema, "ANSWER_TOOL_SCHEMA_DRIFT")
        need(datetime.now(timezone.utc) < datetime.fromisoformat(self.campaign["expires_at"]), "LIVE_AUTHORIZATION_EXPIRED")
        save(self.trial / "origin" / f"{len(self.purposes) + 1:02}.json",
             {"purpose": purpose, "run_id": run["run_id"], "grant_id": permit["grant_id"], **details})
        self.purposes.append(purpose)
        # This experiment accepts no tool invocations even though the authorized schema stays visible.
        return permit, set()

    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)
        try:
            payload = response.json()
        except ValueError:
            return response  # the inherited gate recorded the response failure
        if not isinstance(payload, dict):
            return response
        choices = payload.get("choices")
        if isinstance(choices, list):
            for choice in choices:
                if not isinstance(choice, dict):
                    continue
                message = choice.get("message")
                if choice.get("finish_reason") == "tool_calls" or isinstance(message, dict) and (
                        message.get("tool_calls") or message.get("function_call")):
                    await response.aclose()
                    self.stop("UNEXPECTED_TOOL_CALL")
                    raise StopCampaign("UNEXPECTED_TOOL_CALL")
        return response
