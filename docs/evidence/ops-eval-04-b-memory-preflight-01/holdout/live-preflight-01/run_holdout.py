"""Zero-fee technical preflight or admitted, exact-commit holdout execution."""
import argparse
import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import traceback
from unittest.mock import patch
from types import SimpleNamespace

import httpx

from holdout_policy import CAMPAIGN, guard_cli, load, need, question_for, same_tree, save, sha
from holdout_trial import trial
from context_common import MOCK_KEY, check_fence, git
import context_common as common
import run_context as admission
from live_transport import StopCampaign, scrub
from mock_sdk import answer


class ReadinessBytes:
    def __init__(self, value):
        self.value = value

    def read_text(self, *, encoding):
        return self.value.decode(encoding)


def record_admission(identity, plan, args, now):
    need(args.authorization_record and args.readiness_record and args.credential_config and args.readiness_sha256,
         "MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_USER_AUTHORIZATION")
    need(args.prepare_local or (args.execute_sha == identity["execution_sha"] and args.local_precheck),
         "MISSING_EXACT_SHA_OR_LOCAL_PRECHECK")
    raw = args.readiness_record.read_bytes()
    need(sha(raw) == args.readiness_sha256, "RAW_READINESS_SHA256_MISMATCH")
    fields = {**vars(args), "readiness_record": ReadinessBytes(raw)}
    if not args.prepare_local:
        local = json.loads(args.local_precheck.read_bytes())
        need(local.pop("readiness_sha256", None) == args.readiness_sha256, "LOCAL_PRECHECK_READINESS_DRIFT")
        fields["local_precheck"] = ReadinessBytes(json.dumps(local).encode("utf-8"))
    checked = SimpleNamespace(**fields)
    bound, expiry, local, key = admission.external_admission(identity, plan, checked, now)
    return bound, expiry, local, key


def execute(out, plan, questions, seeds, gate, key):
    out.mkdir()
    save(out / "campaign.json", gate)
    offline = gate["mode"] == "MOCK"
    need(offline and key == MOCK_KEY or not offline and gate["mode"] == "SDK_PROVIDER"
         and gate.get("claim_created") is True and key != MOCK_KEY, "UNCLAIMED_EXECUTION")
    statuses = {}
    stop_status = None
    for slot in plan["trials"]:
        case = slot["id"]
        path = out / case
        if stop_status:
            path.mkdir()
            save(path / "attempt.json", {"trial_id": case, "status": "NOT_RUN", "prior_stop": stop_status})
            statuses[case] = "NOT_RUN"
            continue
        mock = httpx.MockTransport(lambda request: answer(case, request)) if offline else None
        try:
            status = asyncio.run(trial(path, plan, gate, slot, question_for(case, questions, seeds), seeds[case],
                                       key, mock=mock))
        except Exception as error:
            path.mkdir(exist_ok=True)
            reason = str(error) if isinstance(error, StopCampaign) else type(error).__name__
            failure = {"trial_id": case, "status": "INCOMPLETE", "reason": scrub(reason, key),
                       "traceback": scrub(traceback.format_exc(), key)}
            save(path / "failure.json", failure)
            if not (path / "attempt.json").exists():
                save(path / "attempt.json", failure)
            status = "INCOMPLETE"
        statuses[case] = status
        if status != "EXECUTED" and not (offline and status == "BLOCKED"):
            stop_status = case + "/" + status
        print(case, status, flush=True)
    save(out / "campaign_outcome.json", {"status_by_slot": statuses, "campaign_mode": gate["mode"],
                                         "transport_attempts": gate["initiated"], "stop": stop_status,
                                         "actual_provider_requests": 0 if offline else gate["initiated"],
                                         "semantic_grade": "NOT_RUN" if offline else "PENDING_INDEPENDENT_REVIEW"})
    return int(stop_status is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute-sha")
    parser.add_argument("--readiness-sha256")
    for name in ("authorization-record", "readiness-record", "local-precheck", "credential-config"):
        parser.add_argument("--" + name, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare-local", action="store_true")
    modes.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    check_fence()
    out = guard_cli(args)
    plan, questions, seeds, manifest_sha = load()
    head = git("rev-parse", "HEAD").decode().strip()
    now = datetime.now(timezone.utc)
    with patch.object(admission, "CAMPAIGN", CAMPAIGN), patch.object(common, "CAMPAIGN", CAMPAIGN):
        identity = admission.launch_identity(head, plan, manifest_sha)
        if args.mock:
            gate = {**identity, "mode": "MOCK", "initiated": 0, "expires_at": (now + timedelta(minutes=20)).isoformat()}
            return execute(out, plan, questions, seeds, gate, MOCK_KEY)
        need(git("rev-parse", "--abbrev-ref", "HEAD").decode().strip() == "HEAD", "DETACHED_EXECUTION_WORKTREE_REQUIRED")
        common_git = same_tree()
        need(not (common_git / (CAMPAIGN + ".claim.json")).exists(), "CAMPAIGN_ALREADY_CLAIMED")
        need(args.authorization_record and args.readiness_record and args.credential_config and args.readiness_sha256,
             "MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_USER_AUTHORIZATION")
        need(args.prepare_local or args.execute_sha == head and args.local_precheck,
             "MISSING_EXACT_SHA_OR_LOCAL_PRECHECK")
        need(not plan["potential_technical_blocks"], "FROZEN_TEN_SLOT_ADMISSION_BLOCKED")
        bound, expiry, local, key = record_admission(identity, plan, args, now)
        local = {**local, "readiness_sha256": args.readiness_sha256}
        if args.prepare_local:
            out.mkdir()
            save(out / "local_precheck.json", local)
            return 0
        gate = {**bound, "mode": "SDK_PROVIDER", "initiated": 0, "expires_at": expiry.isoformat(),
                "readiness_sha256": args.readiness_sha256, "claimed_at": now.isoformat()}
        admission.claim_once(common_git, gate)
        gate["claim_created"] = True
        return execute(out, plan, questions, seeds, gate, key)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except StopCampaign as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None
