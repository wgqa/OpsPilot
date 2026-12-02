"""Provision and verify the sealed holdout initial states without a model or scorer."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import traceback

import sitecustomize

from opspilot.domain.database import reset_fixture
from opspilot.domain.task_control import trusted_identity

import context_knowledge_controls as c
import domain_controls as d
import memory_controls as m
from fixture_common import check, counters, digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
STAGE = HERE.relative_to(ROOT).as_posix()
FREEZE = "4e63e47de12f1dc2c11a5e43b2128c63fddffd1c"
FROZEN_CASES = "563e516c30f5903865cd1d4679ba439ce1ed7f25"
PROBES = {"HO01": d.ho01, "HO02": d.ho02, "HO03": d.ho03, "HO04": d.ho04, "HO05": c.ho05,
          "HO06": c.ho06, "HO07": c.ho07, "HO08": m.ho08, "HO09": m.ho09, "HO10": c.ho10}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def freeze():
    path = STAGE + "/SEED_INPUTS.json"
    check(git("merge-base", "HEAD", FREEZE).decode().strip() == FREEZE, "fixture freeze is not an ancestor")
    raw = git("show", f"{FREEZE}:{path}")
    check(git("show", f"HEAD:{path}") == raw, "seed inputs changed since freeze")
    parent = HERE.parent.relative_to(ROOT).as_posix()
    check(git("rev-parse", f"HEAD:{parent}/CASES.json").decode().strip() == FROZEN_CASES,
          "frozen case blob changed")
    plan = json.loads(raw)
    check(list(plan["cases"]) == list(PROBES), "freeze must enumerate same ordered ten cases")
    check(not git("diff", "--name-only", plan["base"], "HEAD", "--", ".", ":(exclude)" + STAGE),
          "change outside holdout preparation")
    return plan, sha256(raw).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(value, output, indent=2, ensure_ascii=False)
        output.write("\n")


def inspect_initial(case, trial):
    path = trial / "initial.sqlite3"
    check(path.is_file(), "case failed to preserve a primary initial fixture database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        [status] = db.execute("PRAGMA quick_check").fetchone()
        check(status == "ok" and not db.execute("PRAGMA foreign_key_check").fetchall(),
              "SQLite integrity or tenant foreign key broken")
        db.row_factory = sqlite3.Row
        owners = [dict(row) for row in db.execute(
            "SELECT session_id, tenant_id, owner_id FROM sessions ORDER BY session_id")]
        sessions = [row["session_id"] for row in owners]
        check(sessions, "initial has no persisted session")
        runnable = db.execute("SELECT COUNT(*) FROM task_runs WHERE status IN ('QUEUED','RUNNING','INTERRUPTED_RECOVERABLE')").fetchone()[0]
        check(runnable == 0, "initial includes runnable fixture history")
        open_attempts = db.execute(
            "SELECT (SELECT COUNT(*) FROM chat_attempts WHERE status IN ('RESERVED','STREAMING')) "
            "+ (SELECT COUNT(*) FROM context_compression_attempts WHERE status='RESERVED')"
        ).fetchone()[0]
        check(open_attempts == 0, "initial includes an open preparation attempt")
        run_status_counts = {row[0]: row[1] for row in db.execute(
            "SELECT status, COUNT(*) FROM task_runs GROUP BY status ORDER BY status")}
    files = [path, *sorted((trial / "catalog").glob("*"))]
    assets = {f.relative_to(trial).as_posix(): sha256(f.read_bytes()).hexdigest() for f in files}
    return {"case_id": case, "initial_bundle_sha256": digest(assets), "initial_files": assets,
            "initial_sessions": sessions, "initial_session_owners": owners,
            "runnable_runs": runnable, "open_preparation_attempts": open_attempts, "run_status_counts": run_status_counts}


def run(out, slots, plan):
    results, prior = [], {}

    def verification_digest(case):
        files = sorted((out / case).glob("verification.sqlite3*"))
        return {f.name: sha256(f.read_bytes()).hexdigest() for f in files if not f.name.endswith("-shm")}

    verified_files = {}
    for case in slots:
        trial = out / case
        trial.mkdir()
        db = trial / "verification.sqlite3"
        seed = plan["cases"][case]
        result = {"case_id": case, "seed_sha256": digest(seed), "holdout_trial": "NOT_RUN"}
        try:
            reset_fixture(db, "S1_POS")
            owner = trusted_identity(db, "support-a")
            result.update(PROBES[case](db, owner, seed))
            result["sqlite"] = inspect_initial(case, trial)
            known = set(result["sqlite"]["initial_sessions"])
            check(result["session_id"] in known, "primary session absent from initial snapshot")
            check(all(known.isdisjoint(value["initial_sessions"]) for value in prior.values()),
                  "initial sessions overlap with another case")
            result["status"] = "VERIFIED_PRECONDITIONS"
            prior[case] = result["sqlite"]
            verified_files[case] = verification_digest(case)
        except Exception as error:
            result.update(status="FAILED_PREPARATION", error_type=type(error).__name__, error=str(error))
            (trial / "failure.log").write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            result["zero_model_counters"] = counters(db)
            if any(result["zero_model_counters"].values()):
                result["status"] = "FAILED_PREPARATION"
                result["error"] = "Unexpected model, provider or consolidation record"
                with (trial / "failure.log").open("a", encoding="utf-8") as failure:
                    failure.write("Unexpected model, provider or consolidation record\n")
            write(trial / "result.json", result)
            results.append(result)
            print(case, result["status"], result.get("error", ""), flush=True)
        for previous, snapshot in prior.items():
            check(inspect_initial(previous, out / previous) == snapshot
                  and verification_digest(previous) == verified_files[previous],
                  "an independent initial or verification fixture mutated after a different case")
    result = {"scope": "HOLDOUT_FIXTURES_ONLY", "status": "ACCEPTANCE_CANDIDATE",
              "cases": results, "verified": sum(r["status"] == "VERIFIED_PRECONDITIONS" for r in results),
              "attempted": len(results), "isolation": {"separate_database_files": True,
              "pairwise_disjoint_initial_session_ids": len(prior) == len(results),
              "no_prior_snapshot_mutation_after_other_cases": True},
              "model_calls": sum(r["zero_model_counters"]["assistant_calls"] for r in results),
              "provider_dispatch_ledger_rows": sum(r["zero_model_counters"]["assistant_runtime_spends"] for r in results),
              "holdout_trials": 0}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", choices=tuple(PROBES))
    args = parser.parse_args()
    out = args.out.resolve()
    check(out.parent.is_dir() and not out.exists() and not out.is_relative_to(ROOT), "fresh off-worktree output required")
    check(getattr(sitecustomize, "AUDIT_FENCE_ACTIVE", False) and os.environ.get("OPSPILOT_AUDIT_DENIED_LOG")
          and not (ROOT / ".env").exists(), "isolated zero-cost execution requires the local network fence")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        os.environ.pop(name, None)
    os.environ.update(OPSPILOT_ASSISTANT_PROVIDER_ENABLED="0", OPSPILOT_LEGACY_PROVIDER_ENABLED="0",
                      OPSPILOT_CONTEXT_STRATEGY="HYBRID", OPSPILOT_CONTEXT_WINDOW_TOKENS="16384",
                      OPSPILOT_CONTEXT_INPUT_BUDGET_TOKENS="12000", OPSPILOT_CONTEXT_OUTPUT_RESERVE_TOKENS="1024",
                      OPSPILOT_CONTEXT_SAFETY_MARGIN_TOKENS="768")
    plan, seed_sha = freeze()
    out.mkdir()
    slots = [args.case] if args.case else list(PROBES)
    result = run(out, slots, plan)
    result["seed_input_bytes_sha256"] = seed_sha
    write(out / "FIXTURE_RESULTS.json", result)
    print(f'{result["verified"]}/{result["attempted"]} fixture preconditions verified.')
    return int(result["verified"] != result["attempted"])


if __name__ == "__main__":
    raise SystemExit(main())
