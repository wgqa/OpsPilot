"""Frozen inputs and reused Runtime setup for this nine-trial study."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STAGE = HERE.relative_to(ROOT).as_posix()
BASE = "d1ec7ee248e6debcc3541289ef9b05db311c265c"
FREEZE = "7f401c7783f262b849cce3ebba6c6173c8f2364d"
CAMPAIGN = "OPS-EVAL-04-A-LIVE-01"
MOCK_KEY = "ctx-live-prep-placeholder-never-send"

for folder in ("ops-eval-04-a", "ops-eval-03-b-live-01", "ops-eval-03-b-preflight-hf01",
               "ops-eval-03-b-preflight", "ops-eval-03-a-live-01", "ops-eval-03-a-preflight", "ops-eval-02-a"):
    sys.path.append(str(HERE.parent / folder))

from assets import RUNTIME, frozen, git, history_for
from evidence import capture as capture_domain, digest, read_json, save, text_digest
from live_transport import ENDPOINT, StopCampaign
from validate_context import _setup_harness
from opspilot.domain.assistant_runtime_grant import bind_run, provision_default_grant, runtime_config_from_env


def need(condition, reason):
    if not condition:
        raise StopCampaign(reason)


def check_fence():
    import sitecustomize

    need(getattr(sitecustomize, "AUDIT_FENCE_ACTIVE", False) and
         bool(os.environ.get("OPSPILOT_AUDIT_DENIED_LOG")), "NETWORK_FENCE_REQUIRED")
    need(not (ROOT / ".env").exists(), "EXPERIMENT_WORKTREE_MUST_NOT_HAVE_DOTENV")


def load_inputs():
    """Never load Gold into the execution process. Its object ID is checked like other sources."""
    prefix = f"{FREEZE}:{STAGE}"
    hashes = json.loads(git("show", prefix + "/FROZEN_HASHES.json"))
    need(git("merge-base", "HEAD", FREEZE).decode().strip() == FREEZE, "EXECUTION_FREEZE_NOT_ANCESTOR")
    for path, oid in hashes["source_blobs"].items():
        need(git("rev-parse", f"HEAD:{path}").decode().strip() == oid, "UPSTREAM_FROZEN_BLOB_CHANGED")
    for name, value in hashes["stage_sha256"].items():
        raw = git("show", f"HEAD:{STAGE}/{name}")
        need(sha256(raw).hexdigest() == value, "STAGE_FROZEN_ASSET_CHANGED")
    raw = git("show", prefix + "/LIVE_MANIFEST.json")
    plan = json.loads(raw)
    cases = frozen("CASES.json")
    budget, model = plan["budget"], plan["model"]
    actual = plan["trials"]
    expected = [(case["id"], strategy, 0 if strategy == "RECENT_WINDOW" else 2, 1)
                for case in cases["cases"] for strategy in cases["strategies"]]
    need([(row["case_id"], row["strategy"], row["summary_max"], row["answer_max"]) for row in actual] == expected
         and plan["cases"] == [r["case_id"] + "-" + r["strategy"] for r in actual] == [r["id"] for r in actual]
         and plan["trials_per_case"] == 1 and plan["runtime_sha"] == RUNTIME and plan["development_base"] == BASE
         and cases["model"] == plan["fixed_profile"] and cases["fixture"] == plan["fixture"],
         "FROZEN_TRIAL_MATRIX_DRIFT")
    need((budget["campaign_requests"], budget["reservation_microusd_per_request"],
          budget["campaign_reservation_microusd"]) == (21, 4829, 101409)
         and sum(r["summary_max"] + r["answer_max"] for r in actual) == 21
         and (model["id"], model["endpoint"], model["request_timeout_seconds"], model["sdk_retries"],
              model["manual_retries"], model["transport_retries"], model["input_tokens_per_request"],
              model["output_tokens_per_request"], model["tool_choice"]) == ("deepseek-flash", ENDPOINT, 30, 0, 0, 0, 12000, 1024, "none"),
         "FROZEN_MODEL_OR_BUDGET_DRIFT")
    return plan, cases, sha256(raw).hexdigest()


@contextmanager
def settings(plan, strategy, key):
    profile = plan["fixed_profile"]
    configured = {
        "OPSPILOT_MODEL_API_KEY": key, "OPSPILOT_MODEL_NAME": profile["id"],
        "OPSPILOT_MODEL_BASE_URL": ENDPOINT.removesuffix("/chat/completions"),
        "OPSPILOT_MODEL_CONFIG_VERSION": plan["version"], "OPSPILOT_MODEL_PRICE_VERSION": "DEEPSEEK_FLASH_PEAK_04A",
        "OPSPILOT_ASSISTANT_SERVICE_IDENTITY": CAMPAIGN, "OPSPILOT_ASSISTANT_PROVIDER_ENABLED": "1",
        "OPSPILOT_ASSISTANT_RUNTIME_ENABLED": "1", "OPSPILOT_LEGACY_PROVIDER_ENABLED": "0",
        "OPSPILOT_ASSISTANT_EXPERIMENT_ID": "", "OPSPILOT_CONTEXT_STRATEGY": strategy,
        "OPSPILOT_CONTEXT_WINDOW_TOKENS": str(profile["context_window"]),
        "OPSPILOT_CONTEXT_INPUT_BUDGET_TOKENS": str(profile["input_limit"]),
        "OPSPILOT_CONTEXT_OUTPUT_RESERVE_TOKENS": str(profile["output_reserve"]),
        "OPSPILOT_CONTEXT_SAFETY_MARGIN_TOKENS": str(profile["safety_margin"]),
        "LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false", "OTEL_SDK_DISABLED": "true",
    }
    prior = {name: os.environ.get(name) for name in configured}
    os.environ.update(configured)
    try:
        yield
    finally:
        for name, value in prior.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def capture(trial, session, order_id):
    snapshot = capture_domain(trial, session, order_id)
    return snapshot, snapshot.pop("calls")


def seed(db, owner, history, question, strategy):
    session, run, epoch, actor = _setup_harness()._seed_domain(db, owner, history, question)
    os.environ["OPSPILOT_CONTEXT_STRATEGY"] = strategy
    snapshot, _ = capture(db.parent, session, None)
    projected = [{"sequence": r["sequence"], "role": r["role"], "body": r["body"]} for r in snapshot["messages"]]
    need(projected == [*history, {"sequence": len(history) + 1, "role": "USER", "body": question}]
         and not snapshot["bindings"] and not snapshot["observations"] and not snapshot["evidence"],
         "FROZEN_HISTORY_OR_SCOPE_MISMATCH")
    return session, run, epoch, actor, snapshot


def provision(db, run, plan, slot, gate):
    config = runtime_config_from_env()
    budget, model = plan["budget"], plan["model"]
    peak = budget["rate_microusd_per_million"]["peak"]
    per_trial = slot["summary_max"] + slot["answer_max"]
    now = datetime.now(timezone.utc)
    expiry = datetime.fromisoformat(gate["expires_at"])
    provision_default_grant(
        db, grant_source=gate["mode"], operator_id=CAMPAIGN, **config,
        input_rate_micro_per_million=peak["cache_miss"], output_rate_micro_per_million=peak["output"],
        max_input_tokens=model["input_tokens_per_request"], max_output_tokens=model["output_tokens_per_request"],
        total_limit_usd_micro=per_trial * budget["reservation_microusd_per_request"],
        valid_from=(now - timedelta(seconds=1)).isoformat(), expires_at=expiry.isoformat(),
        evidence_ref=CAMPAIGN + "/" + slot["id"], evidence_digest=gate["manifest_sha256"],
        idempotency_key=CAMPAIGN + "/" + slot["id"],
    )
    return bind_run(db, run, config), config
