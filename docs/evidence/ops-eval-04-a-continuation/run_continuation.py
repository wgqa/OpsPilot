"""Exact-SHA entry for only the four never-started Context trials."""
import argparse
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ops-eval-04-a-live-prep"))
import context_common as common
import run_context as original
from context_common import ROOT, RUNTIME, check_fence, git, history_for, need, save
from live_transport import StopCampaign, scrub

BASE = "b03f400bd3a7fcbe59e6110839f640899a531007"
FREEZE = "f959c288bb2e1735565cc3e9d5c458d9dd3e5f48"
CAMPAIGN = "OPS-EVAL-04-A-CONTINUATION-LIVE-01"
OLD_CAMPAIGN = "OPS-EVAL-04-A-LIVE-01"
STAGE = HERE.relative_to(ROOT).as_posix()
ARCHIVE = "docs/evidence/ops-eval-04-a-live-01"
ALLOWED = ("Q2-HYBRID", "Q3-RECENT_WINDOW", "Q3-ROLLING_SUMMARY", "Q3-HYBRID")


def original_asset(name):
    return json.loads(git("show", f"{BASE}:{ARCHIVE}/{name}"))


def validate_scope(plan, prior, attempts):
    intended = [slot for slot in prior["trials"] if attempts[slot["id"]]["status"] == "NOT_RUN"]
    need(tuple(row["id"] for row in intended) == ALLOWED
         and plan["trials"] == intended and tuple(plan["cases"]) == ALLOWED
         and plan["declared_previous_status"] == {case: a["status"] for case, a in attempts.items()},
         "TRIAL_MUST_BE_ORIGINAL_NOT_RUN_IN_FROZEN_ORDER")
    need(plan["campaign_id"] == CAMPAIGN and plan["parent_campaign_id"] == OLD_CAMPAIGN
         and plan["development_base"] == BASE and plan["runtime_sha"] == RUNTIME
         and plan["trials_per_case"] == 1 and plan["authorization_in_repo"] is False
         and plan["after_completion"] == "CLOSE_CONTEXT_EXPERIMENT_WITHOUT_THIRD_CAMPAIGN"
         and plan["scope"] == prior["scope"]
         and all(plan[k] == prior[k] for k in ("model", "fixed_profile", "fixture", "stop_on", "pricing_url")),
         "CONTINUATION_IDENTITY_OR_INHERITED_PROTOCOL_DRIFT")
    budget = plan["budget"]
    need(budget == {**prior["budget"], "campaign_requests": 10, "campaign_reservation_microusd": 48290}
         and sum(row["summary_max"] for row in intended) == 6 and sum(row["answer_max"] for row in intended) == 4,
         "CONTINUATION_BUDGET_DRIFT")


def load_inputs():
    prior, cases, _ = original.load_inputs()
    prefix = f"{FREEZE}:{STAGE}"
    frozen = json.loads(git("show", prefix + "/FROZEN_HASHES.json"))
    need(git("merge-base", "HEAD", FREEZE).decode().strip() == FREEZE, "CONTINUATION_FREEZE_NOT_ANCESTOR")
    for path, oid in frozen["upstream_blobs"].items():
        need(git("rev-parse", f"HEAD:{path}").decode().strip() == oid, "CONTINUATION_UPSTREAM_BLOB_CHANGED")
    for name, digest in frozen["stage_sha256"].items():
        need(sha256(git("show", f"HEAD:{STAGE}/{name}")).hexdigest() == digest, "CONTINUATION_FROZEN_ASSET_CHANGED")
    content = git("show", prefix + "/LIVE_MANIFEST.json")
    plan = json.loads(content)
    attempts = {case: original_asset(f"raw/{case}/attempt.json") for case in prior["cases"]}
    validate_scope(plan, prior, attempts)
    prior_outcome = original_asset("raw/campaign_outcome.json")
    need(prior_outcome["stop_reason"] == "SUMMARY_INVALID_OR_INCOMPLETE"
         and prior_outcome["attempted_transport_requests"] == 9
         and plan["parent_campaign_terminal"] == "STOPPED", "ORIGINAL_CAMPAIGN_STOP_EVIDENCE_REQUIRED")
    return plan, cases, sha256(content).hexdigest()


def require_original_claim(common_git):
    path = common_git / (OLD_CAMPAIGN + ".claim.json")
    need(path.is_file() and sha256(path.read_bytes()).hexdigest() ==
         original_asset("EXECUTION_CHECK.json")["one_shot_claim"]["sha256"], "ORIGINAL_CLAIM_MISSING_OR_CHANGED")
    return path


@contextmanager
def namespace():
    # Keep the original module files pinned. In this dedicated serial process these
    # constants name the identity, the exclusive Claim, and the per-Run Grant evidence.
    with patch.object(original, "CAMPAIGN", CAMPAIGN), patch.object(common, "CAMPAIGN", CAMPAIGN):
        yield


def execute_slots(out, plan, cases, gate, key):
    need(gate["mode"] == "SDK_PROVIDER" and gate["campaign_id"] == CAMPAIGN and gate["claim_created"] is True,
         "CONTINUATION_LIVE_CLAIM_REQUIRED")
    slots = plan["trials"]
    need(tuple(slot["id"] for slot in slots) == ALLOWED
         and all(plan["declared_previous_status"][slot["id"]] == "NOT_RUN" for slot in slots),
         "CONTINUATION_TRIAL_NOT_IN_FROZEN_SCOPE")
    expires = datetime.fromisoformat(gate["expires_at"])
    indexed = {c["id"]: c for c in cases["cases"]}
    stop = None
    with namespace():
        for slot in slots:
            path = out / slot["id"]
            if stop:
                path.mkdir()
                save(path / "attempt.json", {"trial_id": slot["id"], "execution_mode": gate["mode"],
                                             "status": "NOT_RUN", "reason": stop})
                continue
            try:
                need(datetime.now(timezone.utc) < expires, "LIVE_AUTHORIZATION_EXPIRED")
                case = indexed[slot["case_id"]]
                result = asyncio.run(original.run_trial(path, plan, gate, slot, history_for(cases, case), case, key))
                stop = result["stop_reason"]
            except Exception as error:
                stop = scrub(str(error), key) if isinstance(error, StopCampaign) else type(error).__name__
                path.mkdir(exist_ok=True)
                save(path / "capture_error.json", {"trial_id": slot["id"], "reason": stop})
                if not (path / "attempt.json").exists():
                    save(path / "attempt.json", {"trial_id": slot["id"], "execution_mode": gate["mode"],
                                                 "status": "INCOMPLETE", "reason": stop})
            print(slot["id"], "STOPPED" if stop else "EXECUTED", flush=True)
    save(out / "campaign_outcome.json", {"execution_mode": gate["mode"], "execution_sha": gate["execution_sha"],
                                         "attempted_transport_requests": gate["initiated"], "stop_reason": stop})
    return int(stop is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute-sha")
    parser.add_argument("--authorization-record", type=Path)
    parser.add_argument("--readiness-record", type=Path)
    parser.add_argument("--local-precheck", type=Path)
    parser.add_argument("--credential-config", type=Path)
    parser.add_argument("--prepare-local", action="store_true")
    args = parser.parse_args()
    check_fence()
    out = args.out.resolve()
    shared_git = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve()
    external_files = (args.authorization_record, args.readiness_record, args.local_precheck, args.credential_config)
    roots = (ROOT, shared_git.parent)
    need(not out.exists() and not any(out.is_relative_to(r) for r in roots) and
         not any(path.resolve().is_relative_to(r) for path in external_files if path for r in roots),
         "USE_NEW_EXTERNAL_OUTPUT_AND_EXTERNAL_APPROVALS")
    need(not git("status", "--porcelain", "--untracked-files=all")
         and not git("diff", "--name-only", BASE, "HEAD", "--", ".", ":(exclude)" + STAGE),
         "CLEAN_EXACT_WORKTREE_AND_LOCKED_RUNTIME_REQUIRED")
    require_original_claim(shared_git)
    need(not (shared_git / (CAMPAIGN + ".claim.json")).exists(), "CONTINUATION_ALREADY_CLAIMED")
    plan, cases, manifest_hash = load_inputs()
    now = datetime.now(timezone.utc)
    with namespace():
        identity = original.launch_identity(git("rev-parse", "HEAD").decode().strip(), plan, manifest_hash)
        if not args.prepare_local and not args.execute_sha:
            need(not any(external_files), "USE_EXPLICIT_EXECUTE_OR_PREPARE_LOCAL")
            out.mkdir(parents=True)
            save(out / "candidate.json", {"identity": identity, "official_price_shape": original.pricing_expectation(plan, now),
                                          "status": "READY_FOR_EXACT_SHA_ADMISSION", "actual_provider_requests": 0})
            return 0
        need(not (args.prepare_local and args.execute_sha), "PREPARE_LOCAL_AND_EXECUTION_ARE_SEPARATE")
        bound, expiry, local, key = original.external_admission(identity, plan, args, now)
        if args.prepare_local:
            out.mkdir(parents=True)
            save(out / "local_precheck.json", local)
            print("LOCAL_CREDENTIAL_PREFLIGHT_OK (no network or sends)")
            return 0
        gate = {**bound, "mode": "SDK_PROVIDER", "initiated": 0, "expires_at": expiry.isoformat(),
                "claimed_at": now.isoformat(), "readiness_sha256": sha256(args.readiness_record.read_bytes()).hexdigest()}
        original.claim_once(shared_git, gate)
    gate["claim_created"] = True
    out.mkdir(parents=True)
    save(out / "campaign.json", gate)
    return execute_slots(out, plan, cases, gate, key)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(str(error) if isinstance(error, StopCampaign) else type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
