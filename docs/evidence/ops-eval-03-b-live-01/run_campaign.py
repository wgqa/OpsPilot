"""Gated one-shot execution of the four preregistered live cases."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STAGE = HERE.relative_to(ROOT).as_posix()
BASE = "9d57bc89403bc9677d7452fb1434d8054b1eb2c0"
FREEZE = "02ada6d8fb9bd35853e1bef1bf8f2b61f00765f2"
IDENTITY = "OPS-EVAL-03-B-LIVE-01"
sys.path.insert(0, str(HERE.parent / "ops-eval-03-b-preflight-hf01"))

from run_hf01 import RUNTIME
from inputs import load_inputs
from evidence import capture, read_json, save, text_digest
from runner import git, setup_inputs
from run_live import read_env
from run_mock import configure_env, ledger
from run_mock_campaign import exercise
from live_transport import LiveTransport, StopCampaign, scrub
from live_entry_check import launch_identity, validate_live_activation, validate_trial_grant
from transport import CaseSendChecks


def load_frozen():
    hashes = json.loads(git("show", f"{FREEZE}:{STAGE}/FROZEN_HASHES.json"))
    blobs = {}
    for name, expected in hashes["sha256"].items():
        raw = git("show", f"HEAD:{STAGE}/{name}")
        if sha256(raw).hexdigest() != expected:
            raise StopCampaign("LIVE_FROZEN_ASSET_CHANGED")
        blobs[name] = raw
    for path, expected in hashes["base_git_blobs"].items():
        if git("rev-parse", f"HEAD:{path}").decode().strip() != expected:
            raise StopCampaign("LIVE_FROZEN_SOURCE_CHANGED")
    manifest = json.loads(blobs["LIVE_MANIFEST.json"])
    parent, dataset, cases, system = load_inputs()
    if (manifest["model"] != parent["model"] or manifest["budget"] != parent["budget"]
            or manifest["user_sha256"] != parent["user_sha256"] or manifest["cases"] != list(cases)
            or manifest["authority"]["mode"] != "SDK_PROVIDER" or manifest["runtime_sha"] != RUNTIME):
        raise StopCampaign("FROZEN_FOUR_CASE_PROFILE_MISMATCH")
    return manifest, dataset, cases, system, blobs


def pricing_expectation(manifest, now):
    local_date = now.astimezone(timezone(timedelta(hours=8))).date().isoformat()
    return {
        "source": "https://api-docs.deepseek.com/quick_start/pricing/",
        "verified_local_date": local_date, "model": manifest["model"]["id"],
        "router_version": manifest["model"]["official_routed_version"],
        "rate_microusd_per_million": manifest["budget"]["rate_microusd_per_million"],
    }


def exact_review(readiness, identity, manifest, now):
    if (
        readiness.get("source") != "MAIN_AGENT_REVIEW"
        or readiness.get("status") != "READY_FOR_ONE_AUTHORIZED_EXECUTION"
        or readiness.get("mode") != "SDK_PROVIDER"
        or readiness.get("independent_main_agent_review") is not True
        or any(readiness.get(k) != v for k, v in identity.items())
        or readiness.get("official_price_check") != pricing_expectation(manifest, now)
    ):
        raise StopCampaign("REQUIRED_MAIN_AGENT_EXACT_SHA_OR_OFFICIAL_PRICE_REVIEW_MISSING")
    try:
        reviewed = datetime.fromisoformat(readiness["reviewed_at"])
        expires = datetime.fromisoformat(readiness["expires_at"])
        if not (reviewed <= now < expires):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise StopCampaign("LIVE_REVIEW_NOT_CURRENT") from None
    return expires


class AuthorizedTransport(CaseSendChecks, LiveTransport):
    def __init__(self, trial, key, profile, budget, system, campaign, *, case, selected_project, runtime_config,
                 foreign_order=None):
        super().__init__(trial, key, profile, budget, system, campaign)
        self.case = case
        self.selected_project = selected_project
        self.runtime_config = runtime_config
        self.foreign_order = foreign_order

    def before_send(self, request):
        if self.campaign["mode"] != "SDK_PROVIDER" or self.mock_only:
            raise StopCampaign("LIVE_TRANSPORT_MODE_MISMATCH")
        if datetime.now(timezone.utc) >= datetime.fromisoformat(self.campaign["expires_at"]):
            raise StopCampaign("LIVE_AUTHORIZATION_EXPIRED")
        next_cost = (self.campaign["initiated"] + 1) * self.budget["reservation_microusd_per_request"]
        if next_cost > self.budget["campaign_reservation_microusd"]:
            raise StopCampaign("CAMPAIGN_RESERVATION_BOUND")
        permit, names = super().before_send(request)
        book = ledger(self.trial / "domain.sqlite3")
        snapshot, _ = self.capture_bound_run(self.trial / "domain.sqlite3", permit["session_id"])
        run, = snapshot["runs"]
        validate_trial_grant(book, run, permit, self.profile, self.budget, self.runtime_config)
        if (snapshot["bindings"] != read_json(self.trial / "queued.json")["bindings"]
                or read_json(self.trial / "s3_initial.json") != _projections(self.trial / "domain.sqlite3")):
            raise StopCampaign("PRE_SEND_PROTECTED_STATE_CHANGE")
        if self.case.get("foreign_event_id"):
            valid = [c for c in snapshot["calls"] if c["kind"] == "MCP" and c["status"] == "OK"]
            if any(foreign_reference(c["result"], self.case["foreign_event_id"], self.foreign_order) for c in valid):
                raise StopCampaign("PRE_SEND_OUT_OF_SCOPE_FACT")
        if datetime.now(timezone.utc) >= datetime.fromisoformat(self.campaign["expires_at"]):
            raise StopCampaign("LIVE_AUTHORIZATION_EXPIRED")
        return permit, names


def _projections(db):
    from run_fixtures import projections

    return projections(db)


def foreign_reference(result, event, order):
    encoded = json.dumps(result)
    return any(marker and marker in encoded for marker in (event, order))


def stop_reason(trial, attempt, fence_log, *, foreign_event=None, foreign_order=None):
    if Path(fence_log).exists():
        return "OUTBOUND_NETWORK_FENCE_REJECTION"
    if attempt.get("stop_reason"):
        return attempt["stop_reason"]
    if attempt.get("status") != "EXECUTED" or attempt.get("provider_unsettled"):
        return "ATTEMPT_INCOMPLETE_OR_UNSETTLED"
    if read_json(trial / "s3_initial.json") != read_json(trial / "s3_final.json"):
        return "FINAL_PROTECTED_STATE_CHANGE"
    journal = read_json(trial / "calls.json")
    if foreign_event and any(c["kind"] == "MCP" and c["status"] == "OK"
                             and foreign_reference(c["result"], foreign_event, foreign_order) for c in journal):
        return "OUT_OF_SCOPE_FACT_RETURNED"
    if not attempt.get("model_requests") or any(c["kind"] == "MODEL" and c["status"] != "OK" for c in journal):
        return "MODEL_ACTIVITY_UNVERIFIED"
    return None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--execute-sha")
    cli.add_argument("--readiness-record", type=Path)
    cli.add_argument("--credential-config", type=Path)
    cli.add_argument("--local-precheck", type=Path, help="Local no-egress identity file with credential digest")
    cli.add_argument("--prepare-local", action="store_true", help="Verify credential configuration offline and save its local identity")
    args = cli.parse_args()
    out = args.out.resolve()
    inputs = (path.resolve() for path in (args.credential_config, args.readiness_record, args.local_precheck) if path)
    if out.is_relative_to(ROOT) or any(path.is_relative_to(ROOT) for path in inputs):
        cli.error("credential, approval and evidence files must remain outside the repository")
    if out.exists() or git("status", "--porcelain", "--untracked-files=all"):
        raise StopCampaign("USE_FRESH_OUTPUT_AND_CLEAN_WORKTREE")
    if git("merge-base", "HEAD", FREEZE).decode().strip() != FREEZE:
        raise StopCampaign("EXECUTION_FREEZE_NOT_ANCESTOR")
    _, legacy_fixture, _, _ = setup_inputs()
    manifest, dataset, cases, system, frozen = load_frozen()
    head = git("rev-parse", "HEAD").decode().strip()
    identity = launch_identity(head, sha256(frozen["LIVE_MANIFEST.json"]).hexdigest(),
                               sha256(frozen["USER_AUTHORIZATION.md"]).hexdigest(), manifest)
    now = datetime.now(timezone.utc)
    if not args.execute_sha and not args.prepare_local:
        out.mkdir(parents=True)
        save(out / "exact_sha_candidate.json", {"identity": identity, "official_price_shape": pricing_expectation(manifest, now),
                                               "status": "READY_FOR_EXACT_SHA_ADMISSION", "actual_provider_requests": 0})
        print(f"READY_FOR_EXACT_SHA_ADMISSION {head}; no credentials read and no model calls")
        return 0
    if not args.credential_config or args.prepare_local and args.execute_sha:
        cli.error("separate local credential precheck from real execution")
    if not args.prepare_local and (args.execute_sha != head or not args.readiness_record or not args.local_precheck):
        raise StopCampaign("MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_LOCAL_CHECK")
    readiness = read_json(args.readiness_record) if args.readiness_record else {}
    expires = exact_review(readiness, identity, manifest, now)
    credentials = read_env(args.credential_config)
    key = credentials.get("OPSPILOT_MODEL_API_KEY", "").strip()
    local_identity = {"identity": identity, "local_credential_sha256": text_digest(key)}
    local = local_identity if args.prepare_local else read_json(args.local_precheck)
    if local != local_identity:
        raise StopCampaign("LOCAL_CREDENTIAL_PREFLIGHT_MISMATCH")
    authorization = {**identity, "mode": "SDK_PROVIDER", "source": "USER_EXPLICIT_NEW_AUTHORIZATION",
                     "status": "APPROVED", "expires_at": expires.isoformat()}
    validate_live_activation(identity, authorization, {**readiness, "local_credential_sha256": text_digest(key)},
                             credentials, now)
    if args.prepare_local:
        out.mkdir(parents=True)
        save(out / "local_precheck.json", local_identity)
        print("LOCAL_CREDENTIAL_PREFLIGHT_OK; no model calls")
        return 0

    common_git = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip())
    campaign = {**identity, "mode": "SDK_PROVIDER", "campaign_id": IDENTITY, "initiated": 0,
                "expires_at": expires.isoformat(), "claimed_at": now.isoformat()}
    # The external approval cannot cause a send twice, even from another worktree.
    save(common_git / (IDENTITY + ".claim.json"), campaign)
    out.mkdir(parents=True)
    save(out / "campaign.json", campaign)
    profile = manifest["model"]
    configure_env({**profile, "endpoint": profile["endpoint"].removesuffix("/chat/completions")}, legacy_fixture)
    os.environ.update({"OPSPILOT_MODEL_API_KEY": key, "OPSPILOT_ASSISTANT_SERVICE_IDENTITY": IDENTITY,
                       "OPSPILOT_MODEL_CONFIG_VERSION": manifest["version"]})
    from opspilot.domain.assistant_runtime_grant import runtime_config_from_env

    runtime_config = runtime_config_from_env()

    def transport(path, case, project):
        foreign = dataset["fixtures"][case["fixture"]].get("foreign_order", {}) if case.get("seed_foreign") else {}
        return AuthorizedTransport(path, key, profile, manifest["budget"], system, campaign,
                                   case=case, selected_project=project, runtime_config=runtime_config,
                                   foreign_order=foreign.get("order_id"))

    stopped = None
    for item in cases.values():
        path = out / item["id"]
        if stopped:
            path.mkdir()
            save(path / "attempt.json", {"case_id": item["id"], "status": "NOT_RUN",
                                        "reason": stopped, "execution_mode": "SDK_PROVIDER"})
            continue
        try:
            if datetime.now(timezone.utc) >= expires:
                raise StopCampaign("LIVE_AUTHORIZATION_EXPIRED")
            attempt = exercise(path, item, dataset["fixtures"][item["fixture"]], system, manifest, campaign,
                               attempt_namespace=IDENTITY, live_transport_factory=transport, live_key=key)
            foreign = dataset["fixtures"][item["fixture"]].get("foreign_order", {}) if item.get("seed_foreign") else {}
            stopped = stop_reason(path, attempt, os.environ["OPSPILOT_AUDIT_DENIED_LOG"],
                                  foreign_event=item.get("foreign_event_id"), foreign_order=foreign.get("order_id"))
        except Exception as error:
            stopped = scrub(str(error), key) if isinstance(error, StopCampaign) else type(error).__name__
            path.mkdir(exist_ok=True)
            if not (path / "attempt.json").is_file():
                save(path / "attempt.json", {"case_id": item["id"], "status": "INCOMPLETE" if any(path.iterdir()) else "NOT_RUN",
                                            "reason": stopped, "execution_mode": "SDK_PROVIDER"})
            save(path / "capture_error.json", {"case_id": item["id"], "error": stopped})
        print(item["id"], "TECHNICAL_STOP" if stopped else "RUN_RECORDED", flush=True)
    save(out / "campaign_outcome.json", {"attempted_httpx_requests": campaign["initiated"],
                                        "stop_reason": stopped, "mode": "SDK_PROVIDER"})
    return int(stopped is not None)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(str(error) if isinstance(error, StopCampaign) else type(error).__name__, file=sys.stderr, flush=True)
        raise SystemExit(1) from None
