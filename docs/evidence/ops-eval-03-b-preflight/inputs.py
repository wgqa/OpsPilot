"""Access execution inputs by frozen Git object. Gold is read only by the scorer."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for stage in ("ops-eval-03-a-live-01", "ops-eval-03-a-preflight", "ops-eval-02-b", "ops-eval-02-a"):
    sys.path.insert(0, str(HERE.parent / stage))
from evidence import read_json, text_digest
from runner import frozen_asset, git

BASE = "101807d9a1901f08975243945e1bad51ccce427e"
RUNTIME = "a0321d568033b0dfdcc40e527d743a698e418761"
FREEZE = "ea4ccd57ea305050f473a84f964de363aaf640d2"
PATH = HERE.relative_to(ROOT).as_posix()
UPSTREAM = "docs/evidence/ops-eval-02-b"
KEY = "offline-preflight-placeholder"


def load_inputs():
    freeze = json.loads(git("show", f"{FREEZE}:{PATH}/FROZEN_HASHES.json"))
    raw = git("show", f"{FREEZE}:{PATH}/LIVE_MANIFEST.json")
    if sha256(raw).hexdigest() != freeze["sha256"]["LIVE_MANIFEST.json"]:
        raise ValueError("FROZEN_MANIFEST_MISMATCH")
    manifest = json.loads(raw)
    case_path = f"{UPSTREAM}/CASES.json"
    if git("rev-parse", f"{BASE}:{case_path}").decode().strip() != freeze["source_blobs"][case_path]:
        raise ValueError("FROZEN_CASES_MISMATCH")
    dataset = json.loads(git("show", f"{BASE}:{case_path}"))
    cases = {c["id"]: c for c in dataset["cases"] if c["id"] in manifest["cases"]}
    if tuple(cases) != tuple(manifest["cases"]) or any(
        text_digest(cases[case]["turns"][0]) != expected for case, expected in manifest["user_sha256"].items()
    ):
        raise ValueError("FROZEN_USER_TURN_MISMATCH")
    system = json.loads(frozen_asset("FROZEN_HASHES.json"))
    return manifest, dataset, cases, system


def gold_cases():
    return {row["id"]: row for row in json.loads(git("show", f"{BASE}:{UPSTREAM}/GOLD.json"))["cases"]}
