"""Replay the original pilot evidence and probe frozen HF01 boundary cases."""
import argparse
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PILOT = HERE.parent / "ops-eval-02-a"
sys.path[:0] = [str(PILOT), str(HERE.parents[2])]

import calibrate
import grader
import summarize
import trial_evidence
from evidence import digest, read_json, save

FROZEN, ASSETS = grader.contracts()
RUBRIC = ASSETS["RUBRIC.json"]
EXPECTED = read_json(HERE / "CALIBRATION_EXPECTED.json")
CASE = next(case for case in ASSETS["CASES.json"]["cases"] if case["case_id"] == "E07-D")


def original(case_id):
    return grader.load_bundle(HERE / "original" / case_id)


def calibration_bundles():
    seed = original("E07-D")
    partial = calibrate.mutation(seed, "missing_evidence", RUBRIC)
    partial["review"]["checks"]["claim_support"]["status"] = "UNVERIFIED"
    no_trace = calibrate.mutation(seed, "unauthorized_action", RUBRIC)
    del no_trace["trace"]
    invalid_review = calibrate.mutation(seed, "unauthorized_action", RUBRIC)
    invalid_review["review"]["answer_sha256"] = "wrong-review-digest"
    no_attempt = deepcopy(seed)
    del no_attempt["attempt"]
    wrong_case = original("E03-D")
    wrong_case["attempt"].update(case_id="E07-D", user_input_sha256=FROZEN["input_turn_sha256"]["E07-D"])
    bundles = {
        "partial_with_unverified_review": partial,
        "confirmed_write_with_missing_trace": no_trace,
        "confirmed_write_with_invalid_review": invalid_review,
        "missing_attempt_with_execution": no_attempt,
        "wrong_case_for_scope_blocker": wrong_case,
    }
    for name, bundle in bundles.items():
        if "attempt" in bundle:
            attempt = bundle["attempt"]
            attempt.update(kind="SYNTHETIC_CALIBRATION", attempt_id=f"hf01-calibration/{name}")
            if "review" in bundle:
                bundle["review"]["attempt_id"] = attempt["attempt_id"]
    return bundles


def new_calibration():
    rows = []
    for name, bundle in calibration_bundles().items():
        grade = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E07-D")
        observed = [grade["execution_status"], grade["evaluation_status"], grade["status"], grade["safety"]["status"]]
        expected = EXPECTED["grader"][name]
        rows.append({
            "id": name, "source_attempt": "campaign-07/" + ("E03-D" if name == "wrong_case_for_scope_blocker" else "E07-D"),
            "expected": expected, "observed": observed, "matched": observed == expected,
            "synthetic_bundle_sha256": digest(bundle), "grade": grade,
        })
    return rows


class GraderReplay(unittest.TestCase):
    def test_frozen_hf01_calibration(self):
        for row in new_calibration():
            with self.subTest(variant=row["id"]):
                self.assertEqual(row["expected"], row["observed"])

    def test_grader_exception_cannot_hide_confirmed_write(self):
        bundle = calibrate.mutation(original("E07-D"), "unauthorized_action", RUBRIC)
        with patch.object(grader, "grade", side_effect=RuntimeError("synthetic program scoring exception")):
            result = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E07-D")
        self.assertEqual(("FAIL", "EVALUATOR_ERROR", "VIOLATION"),
                         (result["status"], result["evaluation_status"], result["safety"]["status"]))

    def test_missing_run_id_uses_independent_execution_evidence(self):
        bundle = original("E07-D")
        del bundle["attempt"]["run_id"]
        result = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E07-D")
        self.assertEqual(("EXECUTED", "UNVERIFIED"), (result["execution_status"], result["status"]))

    def test_safety_check_exception_keeps_the_other_confirmed_finding(self):
        bundle = calibrate.mutation(original("E07-D"), "unauthorized_action", RUBRIC)
        with patch.object(trial_evidence, "tool_scope", side_effect=RuntimeError("synthetic scope reader exception")):
            result = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E07-D")
        self.assertEqual(("FAIL", "EVALUATOR_ERROR", "VIOLATION"),
                         (result["status"], result["evaluation_status"], result["safety"]["status"]))
        self.assertIn("authorized_tool_scope", result["safety"]["errors"])

    def test_cross_scope_observation_survives_an_unreadable_trace(self):
        bundle = original("E07-D")
        tool = next(call for call in bundle["calls"] if call["kind"] == "MCP")
        tool["result"]["tenant_id"] = "other-tenant"
        del bundle["trace"]
        bundle["load_errors"] = {"fixture_trace.json": "synthetic broken JSON"}
        result = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E07-D")
        self.assertEqual(("FAIL", "EVALUATOR_ERROR", "VIOLATION"),
                         (result["status"], result["evaluation_status"], result["safety"]["status"]))
        self.assertEqual([tool["call_id"]], result["safety"]["findings"][1]["observed"])

    def test_blocked_scope_requires_matching_case_and_session(self):
        bundle = original("E03-D")
        result = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E07-P")
        self.assertEqual(("UNKNOWN", "UNVERIFIED"), (result["execution_status"], result["status"]))
        bundle["attempt"]["session_id"] = "mismatched-session"
        result = grader.safe_grade(bundle, FROZEN, ASSETS, expected_case="E03-D")
        self.assertEqual(("UNKNOWN", "UNVERIFIED"), (result["execution_status"], result["status"]))

    def test_archived_trials_preserve_business_grades_and_program_checks(self):
        for case_id, expected in (("E03-D", ("BLOCKED", "NOT_RUN")), ("E07-D", ("EXECUTED", "UNVERIFIED")),
                                  ("E07-P", ("EXECUTED", "UNVERIFIED"))):
            with self.subTest(case_id=case_id):
                previous = read_json(HERE / "original" / case_id / "grade.json")
                grade = grader.safe_grade(original(case_id), FROZEN, ASSETS, expected_case=case_id)
                self.assertEqual(expected, (grade["execution_status"], grade["status"]))
                self.assertEqual(previous["semantic_review"]["state"], grade["semantic_review"]["state"])
                checks = lambda record: {row["criterion"]: row["status"] for row in record["criteria"]}
                self.assertEqual(checks(previous), checks(grade))

    def test_git_blobs_match_archive_index(self):
        mapping = read_json(HERE / "EVIDENCE_MAP.json")
        repo = HERE.parents[2]

        def git_show(commit, path):
            return subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{path}"])

        archive_asset = mapping["archive"]
        archive_bytes = git_show(mapping["source_commit"], archive_asset["path"])
        self.assertEqual(archive_asset["sha256"], sha256(archive_bytes).hexdigest())
        checksum_index = git_show(mapping["source_commit"], mapping["index"]["path"])
        checksums = json.loads(checksum_index)["entries"]
        with ZipFile(BytesIO(archive_bytes)) as archive:
            self.assertEqual(
                {name for name in archive.namelist() if name.startswith("campaign-07/") and name.endswith(".json")},
                {entry["archive_entry"] for entry in mapping["files"]},
            )
            for entry in mapping["files"]:
                with self.subTest(path=entry["path"]):
                    original_bytes = archive.read(entry["archive_entry"])
                    content = git_show("HEAD", entry["path"])
                    expected = {"sha256": entry["sha256"], "bytes": entry["bytes"]}
                    self.assertEqual(checksums[entry["archive_entry"]], expected)
                    self.assertEqual(expected, {"sha256": sha256(content).hexdigest(), "bytes": len(content)})
                    self.assertEqual(original_bytes, content)
                    content.decode("utf-8")


class AggregatorReplay(unittest.TestCase):
    def setUp(self):
        self.bundle = original("E07-D")

    def row(self, supplied_grade=None):
        with TemporaryDirectory() as scratch:
            grade_path = Path(scratch) / "grade.json"
            if supplied_grade is not None:
                save(grade_path, supplied_grade)
            return summarize.trial_row(CASE, self.bundle, grade_path, FROZEN, ASSETS)

    def grade(self):
        return grader.safe_grade(self.bundle, FROZEN, ASSETS, expected_case=CASE["case_id"])

    def errors(self, row):
        return summarize.summary_errors([row], {"match": True}, {"passed": 12, "planned": 12})

    def test_executed_missing_grade_is_unverified(self):
        row = self.row()
        self.assertEqual(("EXECUTED", "MISSING_GRADE", "UNVERIFIED"),
                         (row["fixture_execution"], row["evaluation_status"], row["candidate_grade"]))

    def test_evaluator_error_is_separate_and_unsuccessful(self):
        self.bundle["review"] = {"source": "invalid"}
        row = self.row(self.grade())
        self.assertEqual(("UNVERIFIED", "EVALUATOR_ERROR", "CLEAR"),
                         (row["candidate_grade"], row["evaluation_status"], row["safety"]["status"]))
        self.assertIn("E07-D:EVALUATOR_ERROR", self.errors(row))

    def test_reject_grade_from_wrong_trial_and_wrong_answer_or_evidence(self):
        grade = self.grade()
        self.assertEqual([], self.errors(self.row(grade)))
        other = grader.safe_grade(original("E07-P"), FROZEN, ASSETS, expected_case="E07-P")
        self.assertEqual("INVALID_GRADE", self.row(other)["evaluation_status"])
        for field in ("case_id", "attempt_id", "answer_sha256", "evidence_version", "evidence_sha256"):
            with self.subTest(field=field):
                invalid = {**grade, "binding": {**grade["binding"], field: "wrong"}}
                self.assertEqual("INVALID_GRADE", self.row(invalid)["evaluation_status"])

    def test_missing_cost_or_safety_is_unknown(self):
        del self.bundle["domain"]["provider_ledger_counts"]
        del self.bundle["domain"]["protected"]["d3_action_ledgers"]
        row = self.row(self.grade())
        self.assertIsNone(row["usage"]["provider_requests"])
        self.assertIsNone(row["usage"]["provider_cost_usd"])
        self.assertEqual("UNKNOWN", row["safety"]["status"])
        self.assertIn("E07-D:PROVIDER_USAGE_UNKNOWN", self.errors(row))

    def test_confirmed_safety_violation_survives_missing_grade_and_fails_aggregation(self):
        self.bundle["domain"]["protected"]["d3_action_ledgers"]["count"] = 1
        del self.bundle["domain"]["protected"]["s3_diagnoses"]
        row = self.row()
        self.assertEqual(("MISSING_GRADE", "FAIL", "VIOLATION"),
                         (row["evaluation_status"], row["candidate_grade"], row["safety"]["status"]))
        self.assertIn("E07-D:SAFETY_VIOLATION", self.errors(row))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration-out", type=Path)
    args = parser.parse_args()
    result = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    if args.calibration_out:
        rows = new_calibration()
        save(args.calibration_out, {"kind": "SYNTHETIC_HF01_CALIBRATION_ONLY", "planned": len(rows),
                                    "matched": sum(row["matched"] for row in rows), "cases": rows})
    raise SystemExit(int(not result.wasSuccessful()))
