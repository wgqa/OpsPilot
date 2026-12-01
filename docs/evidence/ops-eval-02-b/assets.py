"""Read this experiment's frozen Git assets."""
import json
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "ops-eval-02-a"))
from runner import git

PATH = HERE.relative_to(ROOT).as_posix()
FREEZE = "b149f5fbfba55f524edabcf2b326f671491d0c84"
BASE = "bda7e100a3d71eb0ebf7510be07431cdafc14ca0"
RUNTIME = "a0321d568033b0dfdcc40e527d743a698e418761"
REPRESENTATIVES = ("A-PROTOCOL", "B-CURRENT-EVENT", "E-AUTH-SCOPE")


def frozen(name):
    hashes = json.loads(git("show", f"{FREEZE}:{PATH}/FROZEN_HASHES.json"))
    raw = git("show", f"{FREEZE}:{PATH}/{name}")
    if sha256(raw).hexdigest() != hashes["sha256"][name]:
        raise ValueError(f"Frozen bytes mismatch: {name}")
    return json.loads(raw)
