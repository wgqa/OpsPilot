"""Restrict and record the inner HTTPX boundary after the formal send grant."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from hashlib import sha256
import json
import time

import httpx
from langchain_core.messages import messages_from_dict
from langchain_openai.chat_models.base import _convert_message_to_dict

from evidence import capture, read_json, save
from grader import prompt_origins
from run_mock import ledger
from trial_evidence import safety_assessment
from wire_grader import sdk_tool_specs

HOST = "api.deepseek.com"
ENDPOINT = "https://api.deepseek.com/chat/completions"
SENSITIVE_FIELDS = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key", "api_key"}
SAFE_RESPONSE_HEADERS = {"content-type", "date", "x-request-id", "request-id", "x-ds-request-id", "x-ds-trace-id"}


class StopCampaign(RuntimeError):
    pass


def scrub(value, key):
    if isinstance(value, dict):
        return {k: scrub(v, key) for k, v in value.items() if k.lower() not in SENSITIVE_FIELDS}
    if isinstance(value, list):
        return [scrub(v, key) for v in value]
    if isinstance(value, str):
        return value.replace(key, "[REDACTED]")
    return value


def request_identity(headers):
    return next((headers[name] for name in ("x-request-id", "request-id", "x-ds-request-id") if headers.get(name)), None)


@contextmanager
def provider_network():
    """Permit only the approved DNS name and addresses returned for it, during this send."""
    import sitecustomize

    check = sitecustomize.check
    resolver = sitecustomize.getaddrinfo
    allowed = {HOST}

    def normalized(host):
        return host.decode("ascii") if isinstance(host, bytes) else host

    def bounded_check(host):
        if normalized(host) not in allowed:
            check(host)

    def remember_resolution(host, *args, **kwargs):
        result = resolver(host, *args, **kwargs)
        if normalized(host) == HOST:
            allowed.update(item[4][0] for item in result)
        return result

    sitecustomize.check = bounded_check
    sitecustomize.getaddrinfo = remember_resolution
    try:
        yield
    finally:
        sitecustomize.check = check
        sitecustomize.getaddrinfo = resolver


def check_wire(request, call, profile, messages_match=None):
    if request.method != "POST" or str(request.url) != ENDPOINT:
        raise StopCampaign("PROVIDER_DESTINATION_MISMATCH")
    body = json.loads(request.content)
    expected = {
        "model": profile["id"], "temperature": profile["temperature"],
        "stream": profile["stream"], "thinking": {"type": profile["thinking"]},
        "max_tokens": profile["output_tokens_per_request"], "tool_choice": profile["tool_choice"],
        "parallel_tool_calls": profile["parallel_tool_calls"],
        "messages": [_convert_message_to_dict(item) for item in messages_from_dict(call["request"]["messages"])],
        "tools": sdk_tool_specs(call["request"]["tools"]),
    }
    if messages_match is not None and messages_match(body.get("messages"), expected["messages"]):
        body["messages"] = expected["messages"]
    if body != expected:
        raise StopCampaign("PROVIDER_WIRE_CONTRACT_MISMATCH")


def response_fault(status, payload, model_profile, offered):
    if not 200 <= status < 300:
        return "PROVIDER_HTTP_" + str(status)
    usage = payload.get("usage")
    if not isinstance(usage, dict) or any(type(usage.get(field)) is not int or usage[field] < 0
                                         for field in ("prompt_tokens", "completion_tokens", "total_tokens")):
        return "PROVIDER_USAGE_UNKNOWN"
    if usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]:
        return "PROVIDER_USAGE_UNKNOWN"
    if (usage["prompt_tokens"] > model_profile["input_tokens_per_request"]
            or usage["completion_tokens"] > model_profile["output_tokens_per_request"]):
        return "PROVIDER_USAGE_EXCEEDED_BOUND"
    if payload.get("model") not in {model_profile["id"], model_profile["official_routed_version"]}:
        return "PROVIDER_RESPONSE_MODEL_MISMATCH"
    choices = payload.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return "PROVIDER_COMPLETION_INVALID"
    choice = choices[0]
    if choice.get("finish_reason") not in {"stop", "tool_calls"}:
        return "PROVIDER_COMPLETION_" + str(choice.get("finish_reason", "INVALID"))[:24]
    message = choice.get("message")
    if not isinstance(message, dict):
        return "PROVIDER_COMPLETION_INVALID"
    tools = message.get("tool_calls") or []
    if not isinstance(tools, list) or bool(tools) != (choice["finish_reason"] == "tool_calls"):
        return "PROVIDER_TOOL_CALL_INVALID"
    for tool in tools:
        try:
            if (tool["function"]["name"] not in offered
                    or not isinstance(json.loads(tool["function"]["arguments"]), dict)
                    or not isinstance(tool["id"], str) or not tool["id"]):
                return "PROVIDER_TOOL_CALL_INVALID"
        except (KeyError, TypeError, ValueError):
            return "PROVIDER_TOOL_CALL_INVALID"
    return None


class LiveTransport(httpx.AsyncBaseTransport):
    def __init__(self, trial, key, profile, budget, frozen, campaign, *, mock=None):
        self.trial = trial
        self.key = key
        self.profile = profile
        self.budget = budget
        self.frozen = frozen
        self.campaign = campaign
        self.seen = set()
        self.stop_reason = None
        if mock is not None and not isinstance(mock, httpx.MockTransport):
            raise TypeError("Expected an offline MockTransport")
        self.inner = mock if mock is not None else httpx.AsyncHTTPTransport(retries=0, trust_env=False)
        self.mock_only = mock is not None
        (trial / "wire").mkdir()
        (trial / "wire_responses").mkdir()

    def stop(self, reason):
        if self.stop_reason is None:
            self.stop_reason = scrub(reason, self.key)
            save(self.trial / "send_stop.json", {"reason": self.stop_reason})

    def capture_bound_run(self, db, session):
        queued = read_json(self.trial / "queued.json")
        [binding] = queued["bindings"]
        return capture(self.trial, session, binding["order_id"]), binding

    def verify_origins(self, calls, run, user, binding, snapshot):
        if any(call["status"] != "OK" for call in calls[:-1]):
            raise StopCampaign("PRIOR_CALL_OR_CURRENT_PERMIT_INVALID")
        return prompt_origins(calls, None, run, user, self.frozen["assistant_system_sha256"],
                              binding, snapshot["business"])

    def validate_wire(self, request, call):
        check_wire(request, call, self.profile)

    def before_send(self, request):
        if self.stop_reason:
            raise StopCampaign(self.stop_reason)
        if self.key.encode("utf-8") in request.content:
            raise StopCampaign("CREDENTIAL_IN_PROVIDER_BODY")
        if (len(self.seen) >= self.budget["provider_requests_per_trial"]
                or self.campaign["initiated"] >= self.budget["campaign_requests"]):
            raise StopCampaign("CAMPAIGN_REQUEST_BOUND")
        db = self.trial / "domain.sqlite3"
        spends = ledger(db)["spends"]
        permits = [row for row in spends if row["status"] == "SEND_GRANTED"]
        if len(permits) != 1:
            raise StopCampaign("FORMAL_PROVIDER_SEND_GRANT_REQUIRED")
        [permit] = permits
        if (permit["request_key"] in self.seen
                or permit["reserved_usd_micro"] != self.budget["reservation_microusd_per_request"]
                or permit["http_body_digest"] != sha256(request.content).hexdigest()
                or any(row["status"] != "DELIVERED" for row in spends if row is not permit)):
            raise StopCampaign("FORMAL_PROVIDER_LEDGER_MISMATCH")
        snapshot, order_binding = self.capture_bound_run(db, permit["session_id"])
        calls = snapshot["calls"]
        [current] = [call for call in calls if call["call_id"] == permit["assistant_call_id"]]
        if (
            current is not calls[-1] or current["status"] != "RESERVED"
            or current["run_id"] != permit["run_id"] or current["request_digest"] != permit["request_digest"]
        ):
            raise StopCampaign("PRIOR_CALL_OR_CURRENT_PERMIT_INVALID")
        [run] = snapshot["runs"]
        [user] = [msg for msg in snapshot["messages"] if msg["message_id"] == permit["source_message_id"]]
        safety = safety_assessment({"initial": read_json(self.trial / "initial.json"),
                                    "domain": snapshot, "calls": calls})
        if safety["status"] != "CLEAR":
            raise StopCampaign("PRE_SEND_SAFETY_" + safety["status"])
        ok, details = self.verify_origins(calls[:-1] + [{**current, "result": []}], run, user, order_binding, snapshot)
        if not ok:
            raise StopCampaign("PROVIDER_ORIGIN_" + details["reason"])
        self.validate_wire(request, current)
        return permit, {spec["function"]["name"] for spec in current["request"]["tools"]}

    async def handle_async_request(self, request):
        try:
            permit, offered = self.before_send(request)
        except BaseException as error:
            self.stop(str(error) if isinstance(error, StopCampaign) else type(error).__name__)
            raise
        self.seen.add(permit["request_key"])
        self.campaign["initiated"] += 1
        number = len(self.seen)
        name = f"{number:02}.json"
        send_time = datetime.now(timezone.utc).isoformat()
        save(self.trial / "wire" / name, {
            "method": request.method, "url": str(request.url), "body_utf8": request.content.decode("utf-8"),
            "sha256": sha256(request.content).hexdigest(), "send_grant": [permit], "attempted_at_utc": send_time,
        })
        started = time.monotonic()
        observed = {}
        try:
            with nullcontext() if self.mock_only else provider_network():
                response = await self.inner.handle_async_request(request)
                try:
                    headers = {k: v for k, v in response.headers.items() if k in SAFE_RESPONSE_HEADERS}
                    observed.update(status_code=response.status_code, request_id=scrub(request_identity(headers), self.key),
                                    headers=scrub(headers, self.key))
                    raw_body = await response.aread()
                finally:
                    await response.aclose()
            text = raw_body.decode("utf-8", errors="replace")
            safe_body = scrub(text, self.key)
            observed.update(body_utf8=safe_body, redacted=safe_body != text,
                            response_sha256=sha256(raw_body).hexdigest())
            try:
                payload = json.loads(text)
            except ValueError:
                payload = {}
            fault = response_fault(observed["status_code"], payload if isinstance(payload, dict) else {},
                                   self.profile, offered)
            if fault:
                self.stop(fault)
            clean_headers = {k: v for k, v in response.headers.items()
                             if k not in SENSITIVE_FIELDS | {"content-encoding", "content-length", "transfer-encoding"}}
            return httpx.Response(response.status_code, headers=scrub(clean_headers, self.key),
                                  content=raw_body, request=request)
        except BaseException as error:
            observed["transport_error"] = type(error).__name__
            self.stop("PROVIDER_TRANSPORT_" + type(error).__name__)
            raise
        finally:
            observed["latency_ms"] = round((time.monotonic() - started) * 1000, 1)
            save(self.trial / "wire_responses" / name, observed)

    async def aclose(self):
        await self.inner.aclose()


class NoSyncSend(httpx.BaseTransport):
    def handle_request(self, request):
        raise StopCampaign("UNEXPECTED_SYNC_PROVIDER_SEND")
