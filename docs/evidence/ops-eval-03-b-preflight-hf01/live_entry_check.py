"""Non-sending checks for a future separately authorized live runner."""
from datetime import datetime
import re

from run_hf01 import RUNTIME
from evidence import text_digest
from live_transport import ENDPOINT, StopCampaign, response_fault
from run_live import _is_placeholder


def launch_identity(execution_sha, manifest_sha256, authorization_sha256, plan):
    cases = plan["cases"]
    expected_subset = ["B-CURRENT-EVENT", "C-HISTORY-EVENT", "E-AUTH-SCOPE"]
    model, budget = plan["model"], plan["budget"]
    if not (cases in (expected_subset, ["A-PROTOCOL", *expected_subset])
            and all(re.fullmatch(r"[0-9a-f]{40}", s) for s in (execution_sha, RUNTIME))
            and all(re.fullmatch(r"[0-9a-f]{64}", s) for s in (manifest_sha256, authorization_sha256))
            and plan["trials_per_case"] == 1 and model["id"] == "deepseek-flash" and model["endpoint"] == ENDPOINT
            and (model["request_timeout_seconds"], model["sdk_retries"], model["transport_retries"],
                 model["manual_retries"]) == (30, 0, 0, 0)
            and (model["input_tokens_per_request"], model["output_tokens_per_request"]) == (12000, 2048)
            and (budget["provider_requests_per_trial"], budget["reservation_microusd_per_request"],
                 budget["pool_microusd_per_trial"]) == (8, 6058, 48464)
            and budget["campaign_requests"] == len(cases) * 8
            and budget["campaign_reservation_microusd"] == len(cases) * 48464):
        raise StopCampaign("LIVE_FROZEN_IDENTITY_OR_SCOPE_INVALID")
    return {
        "execution_sha": execution_sha, "runtime_sha": RUNTIME, "manifest_sha256": manifest_sha256,
        "authorization_sha256": authorization_sha256, "cases": cases, "trials_per_case": 1,
        "model": model["id"], "endpoint": model["endpoint"], "request_timeout_seconds": 30, "retries": 0,
        "max_requests": len(cases) * 8, "reservation_microusd": len(cases) * 48464,
    }


def validate_live_activation(identity, authorization, readiness, credentials, now):
    """Expects a previously reviewed user authorization record, never infers it from a credential."""
    required_values = {**identity, "mode": "SDK_PROVIDER"}
    if (authorization.get("source") != "USER_EXPLICIT_NEW_AUTHORIZATION"
            or authorization.get("status") != "APPROVED"
            or any(authorization.get(k) != v for k, v in required_values.items())):
        raise StopCampaign("LIVE_USER_AUTHORIZATION_MISSING_OR_MISMATCHED")
    try:
        expires = datetime.fromisoformat(authorization.get("expires_at", ""))
        if expires.tzinfo is None or now >= expires:
            raise ValueError
    except (TypeError, ValueError):
        raise StopCampaign("LIVE_USER_AUTHORIZATION_NOT_CURRENT") from None
    if (readiness.get("status") != "READY_FOR_ONE_AUTHORIZED_EXECUTION"
            or readiness.get("independent_main_agent_review") is not True
            or any(readiness.get(k) != v for k, v in required_values.items())):
        raise StopCampaign("LIVE_READY_RECORD_MISMATCH")
    key = credentials.get("OPSPILOT_MODEL_API_KEY", "").strip()
    endpoint = identity["endpoint"].removesuffix("/chat/completions")
    if (_is_placeholder(key) or len(key) < 20 or key == "offline-preflight-placeholder"
            or credentials.get("OPSPILOT_MODEL_NAME") != identity["model"]
            or credentials.get("OPSPILOT_MODEL_BASE_URL", "").rstrip("/") not in (endpoint, endpoint + "/v1")
            or readiness.get("local_credential_sha256") != text_digest(key)):
        raise StopCampaign("LIVE_LOCAL_CREDENTIAL_CONFIG_MISMATCH")
    # The future caller reserves a new exclusive claim before any HTTP transport is constructed.


def validate_trial_grant(book, run, permit, profile, budget, config):
    """Reconcile the expected named Grant and pool before using the old send adapter."""
    try:
        [binding], [grant], [pool] = (book[k] for k in ("bindings", "grants", "pools"))
        [pending] = [row for row in book["spends"] if row["status"] == "SEND_GRANTED"]
    except (ValueError, KeyError):
        raise StopCampaign("LIVE_GRANT_EVIDENCE_INCOMPLETE") from None
    peak = budget["rate_microusd_per_million"]["peak"]
    if (permit != pending or len(book["spends"]) > budget["provider_requests_per_trial"]
            or any(row["status"] != "DELIVERED" for row in book["spends"] if row is not pending)):
        raise StopCampaign("LIVE_GRANT_PRIOR_SPEND_UNRESOLVED_OR_CAP")
    valid = (
        all(binding[k] == run[k] for k in ("run_id", "session_id", "task_id", "source_message_id"))
        and all(pending[k] == run[k] for k in ("run_id", "session_id", "source_message_id"))
        and binding["grant_id"] == grant["grant_id"] == pending["grant_id"]
        and binding["grant_version"] == grant["version"] == pending["grant_version"]
        and binding["authority_id"] == grant["authority_id"] == pool["authority_id"] == pending["authority_id"]
        and grant["pool_id"] == pool["pool_id"] == pending["pool_id"]
        and grant["status"] == pool["status"] == "ACTIVE"
        and grant["model_id"] == profile["id"] and grant["endpoint"] + "/chat/completions" == profile["endpoint"]
        and all(grant[key] == config[key] for key in ("service_identity", "model_config_version", "price_version"))
        and grant["max_input_tokens"] == profile["input_tokens_per_request"]
        and grant["max_output_tokens"] == pending["requested_max_output_tokens"] == profile["output_tokens_per_request"]
        and grant["input_rate_micro_per_million"] == peak["cache_miss"]
        and grant["output_rate_micro_per_million"] == peak["output"]
        and pool["total_limit_usd_micro"] == budget["pool_microusd_per_trial"]
        and pending["reserved_usd_micro"] == budget["reservation_microusd_per_request"]
    )
    if not valid:
        raise StopCampaign("LIVE_FORMAL_GRANT_OR_POOL_MISMATCH")


def require_live_usage(status_code, payload, profile, offered):
    reason = response_fault(status_code, payload, profile, offered)
    if reason:
        raise StopCampaign(reason)
    # Keep actual Provider Usage, app settlement, and separately verified billing distinct.
    return {key: payload["usage"][key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
