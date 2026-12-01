"""Frozen inputs for the offline Context study."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = "6dac10f11aef1de6e5d0b8418b32a5fa7a6af75b"
RUNTIME = "a0321d568033b0dfdcc40e527d743a698e418761"
FREEZE = "92d4e868919832b16071ce16cbaa755b9f2de2a0"
ASSETS = HERE.relative_to(ROOT).as_posix()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def git_bytes(path, commit=BASE):
    return git("show", f"{commit}:{path}")


def hashes():
    return json.loads(git_bytes(f"{ASSETS}/FROZEN_HASHES.json", FREEZE))


def source(path):
    if git("rev-parse", f"{BASE}:{path}").decode().strip() != hashes()["source_blobs"][path]:
        raise ValueError(f"Source blob mismatch: {path}")
    return git_bytes(path)


def frozen(name):
    raw = git_bytes(f"{ASSETS}/{name}", FREEZE)
    if sha256(raw).hexdigest() != hashes()["sha256"][name]:
        raise ValueError(f"Frozen hash mismatch: {name}")
    return json.loads(raw)


def write_json(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def history_for(cases, case):
    rule = cases["history_recipe"]
    return [
        {"sequence": seq, "role": "USER" if seq % 2 else "ASSISTANT",
         "body": case["turn_overrides"].get(str(seq), rule["prefix"].format(seq=seq))
         + "\n" + "".join(rule["template"].format(seq=seq, i=i) for i in range(1, rule["filler_cells"] + 1)).rstrip()}
        for seq in range(1, rule["count"] + 1)
    ]
