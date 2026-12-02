"""Audit dataset inventory, exact overlap, and frozen holdout structure without a runner."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import unicodedata

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREFIX = HERE.relative_to(ROOT).as_posix()
HOLDOUT_FREEZE = "1e990032bab7dfef803217e7ba86b790a31601dd"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def read(relative):
    return json.loads(git("show", f"HEAD:{relative}"))


def key(question):
    return "".join(c for c in unicodedata.normalize("NFKC", question).casefold() if c.isalnum())


def audit():
    holdout_path = PREFIX + "/holdout"
    freeze = json.loads(git("show", f"{HOLDOUT_FREEZE}:{holdout_path}/FROZEN_HASHES.json"))
    assert git("merge-base", "HEAD", HOLDOUT_FREEZE).decode().strip() == HOLDOUT_FREEZE
    for name, digest in freeze.items():
        assert sha256(git("show", f"HEAD:{holdout_path}/{name}")).hexdigest() == digest
    sources = [
        ("R2_business", "r2-ar06-eval-01/CASES.json", "user_turns"),
        ("02B_development", "ops-eval-02-b/CASES.json", "turns"),
        ("04A_context", "ops-eval-04-a/CASES.json", "question"),
        ("Memory_development", "ops-eval-autonomous-overnight-01/MEMORY_CASES.json", "question"),
        ("prior_holdout_drafts", "ops-eval-02-b/holdout/CASES_DRAFT.json", "prompt"),
    ]
    seen, counts = defaultdict(list), {}
    for group, name, field in sources:
        rows = read("docs/evidence/" + name)["cases"]
        counts[group] = len(rows)
        for row in rows:
            parts = row[field]
            text = parts if isinstance(parts, str) else "\n".join(parts)
            seen[key(text)].append({"group": group, "id": row.get("id") or row["case_id"]})
    holdout = read(holdout_path + "/CASES.json")
    cases = holdout["cases"]
    normalized = [key(row["question"]) for row in cases]
    assert holdout["runner_visible"] is False and len(cases) == len(set(normalized)) == 10
    assert all(token not in seen for token in normalized)
    assert len({row["dimension"] for row in cases}) == 10
    assert all(row["fixture_recipe"] and len(row["required_checks"]) >= 2 and row["gold_intent"]
               and row["execution"] == "NOT_RUN" for row in cases)
    for name in ("run_memory.py", "grade_memory.py", "test_memory_preflight.py", "LIVE_MANIFEST.json"):
        assert b"holdout" not in git("show", f"HEAD:{PREFIX}/{name}").lower()
    reused = read("docs/evidence/ops-eval-02-a/CASES.json")["cases"]
    e07_input = [entry for entry in reused if entry["input_case_id"] == "E07-D"]
    assert {item["fixture"] for item in e07_input} == {"queued", "processed"}
    old = read("docs/evidence/ops-eval-autonomous-overnight-01/HISTORICAL_CONTROLS.json")["cases"]
    checked = {entry["id"]: entry for entry in old}
    reviewed = {
        "different_event_rejected": not checked["event/receiver_wrong_event"]["actual"],
        "order_only_event_support_rejected": not checked["event/order_unsupported_event_id"]["actual"],
        "authorized_compare_excerpt_accepted": checked["protocol/comparison_excerpts_verifiable"]["actual"],
        "tampered_excerpt_rejected": not checked["protocol/compare_excerpt_tampered"]["actual"],
        "legal_wire_key_order_accepted": checked["wire/keys_reordered"]["actual"],
        "modified_wire_arguments_rejected": not checked["wire/value_changed"]["actual"],
    }
    assert all(reviewed.values())
    return {
        "scope": "SOURCE_AND_ARCHIVED_CONTROL_AUDIT_NO_RUNTIME_REPLAY", "audited_prompt_counts": counts,
        "r2_security_negatives": len(read("docs/evidence/r2-ar06-eval-01/CASES.json")["security_negatives"]),
        "exact_normalized_duplicates": [rows for rows in seen.values() if len(rows) > 1],
        "same_prompt_different_approved_fixture": e07_input,
        "holdout_freeze": HOLDOUT_FREEZE, "holdout_hashes": freeze,
        "holdout_question_overlap": 0, "holdout_runner_or_grader_import": False,
        "holdout_families": dict(Counter(r["family"] for r in cases)), "holdout_items_executed": 0,
        "historical_grader_positive_negative_controls": reviewed,
        "old_control_note": "Archive readings, not new Runtime or grader invocations.",
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
