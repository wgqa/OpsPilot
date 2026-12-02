"""Use the sealed holdout runner with a separately frozen eight-trial identity."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.with_name("live-preflight-01")
sys.path.insert(0, str(PREVIOUS))

import holdout_policy as prior
import run_holdout as runner

BASE = "15f60f27a0460001a0cb8b74ed3016391aeec645"
PREVIOUS_EXECUTION = "d24cc105e2bc7d4e9be2df8e47277045e2d35a3f"
FREEZE = "be900ba05b49e343e89a76ce56b5d4efcd9fae32"
STAGE = HERE.relative_to(prior.ROOT).as_posix()
CAMPAIGN = "OPS-EVAL-04-B-HOLDOUT-LIVE-08-01"
ORDER = ("HO03", "HO05", "HO06", "HO07", "HO08", "HO09", "HO10", "HO01")


def load():
    earlier, questions, seeds, prior_hash = prior.load()
    manifest = f"{STAGE}/LIVE_MANIFEST.json"
    git, need = prior.git, prior.need
    need(git("merge-base", "HEAD", FREEZE).decode().strip() == FREEZE, "EIGHT_CASE_FREEZE_NOT_ANCESTOR")
    raw = git("show", f"{FREEZE}:{manifest}")
    need(raw == git("show", f"HEAD:{manifest}"), "EIGHT_CASE_MANIFEST_DRIFT")
    plan = json.loads(raw)
    for path, expected in plan["original_design_assets"].items():
        need(git("rev-parse", f"HEAD:{path}").decode().strip() == expected, "ORIGINAL_HOLDOUT_ASSET_DRIFT")
    initial_cases = earlier["cases"]
    earlier_slots = {slot["id"]: slot for slot in earlier["trials"]}
    need(plan["development_base"] == BASE and plan["previous_execution_sha"] == PREVIOUS_EXECUTION and
         plan["campaign_id"] == CAMPAIGN and plan["cases"] == list(ORDER) and
         plan["trials"] == [earlier_slots[case] for case in ORDER] and
         plan["potential_technical_blocks"] == [] and
         set(plan["excluded_cases"]) == set(earlier["potential_technical_blocks"]) ==
         set(initial_cases) - set(ORDER) and
         set(plan["excluded_cases"].values()) == {"S3_RESOURCE_OUTSIDE_TASK_BINDING"} and
         plan["original_campaign"] == {"campaign_id": prior.CAMPAIGN, "status": "BLOCKED",
                                      "planned_cases": initial_cases, "manifest_sha256": prior_hash},
         "EIGHT_CASE_SCOPE_DRIFT")
    need(all(plan[k] == earlier[k] for k in ("runtime_sha", "fixture_generator_sha", "trials_per_case", "time",
                                             "budget", "model", "fixed_profile", "stop_on", "offline_mode"))
         and seeds["HO01"]["delay_seconds"] == 60, "EIGHT_CASE_CONTRACT_DRIFT")
    return plan, questions, seeds, prior.sha(raw)


def guard_cli(args):
    with patch.multiple(prior, BASE=BASE, STAGE=STAGE):
        out = prior.guard_cli(args)
    prior.need(not prior.git("status", "--porcelain", "--untracked-files=all"), "CLEAN_WORKTREE_REQUIRED")
    return out


def main():
    # Adapt only campaign inputs for this process. The previous entrypoint remains blocked.
    with patch.multiple(runner, CAMPAIGN=CAMPAIGN, load=load, guard_cli=guard_cli):
        return runner.main()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except prior.StopCampaign as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from None
