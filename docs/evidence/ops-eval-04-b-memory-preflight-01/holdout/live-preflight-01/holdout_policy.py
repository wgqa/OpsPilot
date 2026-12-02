"""Frozen input projection and guardrails for this holdout campaign."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
STAGE = HERE.relative_to(ROOT).as_posix()
EVIDENCE = ROOT / "docs" / "evidence"
BASE = "c29777179c51f4f38aeeb51aad7113c858776ce0"
FREEZE = "c83d69dea392e1740051a7d42637695f08e0cb17"
GENERATOR = "946e959fd8e358791d1d8e8e691d820af7ce2283"
CAMPAIGN = "OPS-EVAL-04-B-HOLDOUT-LIVE-01"
SLOTS = tuple(f"HO{i:02d}" for i in range(1, 11))
sys.path[:0] = [str(EVIDENCE / "ops-eval-04-a-live-prep"), str(HERE.parent / "prep-02")]

from context_common import RUNTIME, git, need, save
from live_transport import StopCampaign
from opspilot.domain import s3
from opspilot.domain.s3_history import get_transport_history_fact


def sha(raw):
    return sha256(raw).hexdigest()


def load():
    need(git("merge-base", "HEAD", FREEZE).decode().strip() == FREEZE, "WRONG_FREEZE_ANCESTOR")
    for name in ("QUESTIONS.json", "LIVE_MANIFEST.json", "SCORING_CONTRACT.md"):
        need(git("rev-parse", f"HEAD:{STAGE}/{name}") == git("rev-parse", f"{FREEZE}:{STAGE}/{name}"),
             "FROZEN_INPUT_DRIFT")
    fixture = (HERE.parent / "prep-02").relative_to(ROOT).as_posix()
    need(not git("diff", "--name-only", GENERATOR, "HEAD", "--", f"{fixture}/*.py", f"{fixture}/SEED_INPUTS.json"),
         "FIXTURE_GENERATOR_DRIFT")
    seed = git("show", f"{GENERATOR}:{fixture}/SEED_INPUTS.json")
    need(sha(seed) == "31aa2779234382e46018f450a7da91827a721a10611e9535f88be5350584803f",
         "FROZEN_SEED_DRIFT")
    raw = git("show", f"{FREEZE}:{STAGE}/LIVE_MANIFEST.json")
    plan = json.loads(raw)
    questions = json.loads(git("show", f"{FREEZE}:{STAGE}/QUESTIONS.json"))
    seeds = json.loads(seed)["cases"]
    limits = plan["budget"]
    need(tuple(questions) == tuple(seeds) == tuple(plan["cases"]) == SLOTS
         and tuple(row["id"] for row in plan["trials"]) == SLOTS
         and plan["runtime_sha"] == RUNTIME and plan["fixture_generator_sha"] == GENERATOR
         and plan["development_base"] == BASE and plan["campaign_id"] == CAMPAIGN
         and plan["trials_per_case"] == 1
         and not any(row["summary_max"] for row in plan["trials"])
         and sum(row["answer_max"] for row in plan["trials"]) == limits["campaign_requests"]
         and limits["campaign_requests"] * limits["reservation_microusd_per_request"]
             == limits["campaign_reservation_microusd"], "FROZEN_TRIAL_MATRIX_DRIFT")
    return plan, questions, seeds, sha(raw)


def question_for(case, questions, seeds):
    question = questions[case]
    return question + "\n\n" + seeds[case]["current"] if case == "HO08" else question


def ho01_facts(db, task, seed):
    target, sibling = seed["target"], seed["sibling"]
    rows = get_transport_history_fact(db, task, target)["facts"]["attempts"]
    [peer] = get_transport_history_fact(db, task, sibling)["facts"]["attempts"]
    delivery = s3.get_callback_delivery_fact(db, task)["facts"]
    receiver = s3.get_receiver_processing_fact(db, task)["facts"]
    response = json.loads(peer["response_json"])
    retry = datetime.fromisoformat(response["retry_at"])
    need([row["http_status"] for row in rows] == [503, 202]
         and all(row["event_id"] == target for row in rows)
         and delivery["event_id"] == receiver["event_id"] == target
         and delivery["receiver_http_status"] == 202 and receiver["status"] == "PROCESSED"
         and peer["event_id"] == sibling and peer["http_status"] == 503
         and response["retry_state"] == "SCHEDULED"
         and 0 < (retry - datetime.fromisoformat(peer["observed_at"])).total_seconds() <= seed["delay_seconds"],
         "HO01_FIXTURE_EVENT_OR_RETRY_DRIFT")
    return {"target": target, "sibling": sibling, "target_attempts": [r["http_status"] for r in rows],
            "delivery": delivery["receiver_http_status"], "receiver": receiver["status"],
            "scheduled_observed_at": peer["observed_at"], "retry_at": retry.isoformat(),
            "source_digests": [r["content_digest"] for r in [*rows, peer]]}


def time_sample(facts, now, minimum):
    remaining = (datetime.fromisoformat(facts["retry_at"]) - now).total_seconds()
    return {"now": now.isoformat(), "remaining_seconds": remaining, "minimum_seconds": minimum,
            "outcome": ("HO01_TIME_WINDOW_CROSSED" if remaining <= 0 else
                        "HO01_TIME_WINDOW_INSUFFICIENT" if remaining < minimum else "WITHIN_WINDOW")}


def assert_time(trial, facts, phase, number, minimum, *, now=None):
    observation = time_sample(facts, now or datetime.now(timezone.utc), minimum)
    save(trial / f"clock-{phase}-{number:02}.json", {**facts, **observation, "phase": phase})
    if observation["outcome"] != "WITHIN_WINDOW":
        raise StopCampaign(observation["outcome"])


def same_tree():
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()).resolve()


def guard_cli(args, *, root=ROOT):
    roots = (root, same_tree().parent)
    external = [p.resolve() for p in (args.authorization_record, args.readiness_record, args.local_precheck,
                                       args.credential_config) if p is not None]
    out = args.out.resolve()
    need(out.parent.exists() and not out.exists() and
         not any(path.is_relative_to(parent) for path in [out, *external] for parent in roots),
         "USE_NEW_EXTERNAL_OUTPUT_AND_EXTERNAL_APPROVALS")
    need(not args.mock or not (external or args.execute_sha or args.readiness_sha256), "MOCK_LIVE_ARGUMENT_CONFLICT")
    need(not (args.prepare_local and args.execute_sha), "PREPARE_EXECUTE_ARGUMENT_CONFLICT")
    if not args.mock:
        need(not git("status", "--porcelain", "--untracked-files=all"), "CLEAN_WORKTREE_REQUIRED")
    need(not git("diff", "--name-only", BASE, "HEAD", "--", ".", ":(exclude)" + STAGE),
         "PRODUCTION_OR_FROZEN_ASSET_DRIFT")
    return out
