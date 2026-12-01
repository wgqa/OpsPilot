"""Run the single new HF01 A trial on the existing SDK Mock path."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "ops-eval-03-b-preflight"))

from inputs import FREEZE as PARENT_FREEZE, PATH as PARENT_STAGE, RUNTIME, load_inputs
from evidence import save
from runner import git, setup_inputs
from run_mock import configure_env
from run_mock_campaign import exercise

IDENTITY = "OPS-EVAL-03-B-PREFLIGHT-HF01"
CASE = "A-PROTOCOL"
BASE = "a1afbf5b3d0c80c9a2f5df4193b267363436ebd5"
FREEZE = "5d8aa0dff4635a0896cd19d19eb53db2a0fecdb3"
STAGE = HERE.relative_to(ROOT).as_posix()


def hf_contract(name, *, binary=False):
    hashes = json.loads(git("show", f"{FREEZE}:{STAGE}/FROZEN_HASHES.json"))
    raw = git("show", f"{FREEZE}:{STAGE}/{name}")
    if sha256(raw).hexdigest() != hashes["sha256"][name]:
        raise ValueError("HF01 contract digest mismatch")
    return raw if binary else json.loads(raw)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    out = args.out.resolve()
    original = hf_contract("PARENT_A_FAILURE.json")
    protocol = hf_contract("HF01_PROTOCOL.md", binary=True)
    if out.is_relative_to(ROOT) or out.exists():
        cli.error("use a fresh output directory outside the repository")
    if git("branch", "--show-current").decode().strip() != "codex/ops-eval-03-b-preflight-hf01":
        cli.error("use the isolated HF01 candidate branch")
    if (git("merge-base", "HEAD", FREEZE).decode().strip() != FREEZE
            or git("status", "--porcelain", "--untracked-files=all")):
        cli.error("use a clean execution commit descending from the HF01 freeze")
    _, old_fixture, _, _ = setup_inputs()
    manifest, dataset, cases, system = load_inputs()
    model = manifest["model"]
    configure_env({**model, "endpoint": model["endpoint"].removesuffix("/chat/completions")}, old_fixture)
    case = cases[CASE]
    common_git = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip())
    campaign = {
        "name": IDENTITY, "execution_sha": git("rev-parse", "HEAD").decode().strip(), "runtime_sha": RUNTIME,
        "manifest_sha256": sha256(git("show", f"{PARENT_FREEZE}:{PARENT_STAGE}/LIVE_MANIFEST.json")).hexdigest(),
        "hf01_protocol_sha256": sha256(protocol).hexdigest(),
        "mode": "MOCKTRANSPORT_ONLY", "cases": [CASE], "planned_trials": 1, "initiated": 0,
        "prior_immutable_attempt_id": original["attempt_id"], "actual_provider_requests": 0,
    }
    # Claim the single authorized trial globally across this repository's worktrees.
    save(common_git / (IDENTITY + ".mock-claim.json"), campaign)
    out.mkdir(parents=True)
    save(out / "campaign.json", campaign)
    attempt = exercise(out / CASE, case, dataset["fixtures"][case["fixture"]], system, manifest, campaign,
                       attempt_namespace=IDENTITY)
    save(out / "campaign_outcome.json", {**campaign, "terminal_attempt_status": attempt["status"],
                                         "stop_reason": attempt["stop_reason"]})
    print(CASE, attempt["attempt_id"], attempt["status"], attempt["model_requests"], attempt["stop_reason"] or "")
    return int(attempt["status"] != "EXECUTED" or bool(attempt["stop_reason"]))


if __name__ == "__main__":
    raise SystemExit(main())
