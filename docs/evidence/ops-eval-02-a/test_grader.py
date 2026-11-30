"""Focused checks for review provenance and the blocked E03 scoring branch."""
from copy import deepcopy
import gzip
import json
import unittest

import grader
from evidence import text_digest


class GraderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.assets = grader.contracts()

    def test_review_does_not_override_checklist(self):
        rubric = self.assets["RUBRIC.json"]
        attempt = {"attempt_id": "synthetic/review-provenance", "case_id": "E07-D"}
        answer = {"body_digest": text_digest("Synthetic test answer")}
        review = {
            **attempt, "source": "INDEPENDENT_HUMAN", "reviewer": "unit-test",
            "answer_sha256": answer["body_digest"], "state": "PENDING", "verdict": "PASS",
            "checks": {
                key: {"status": "FAIL" if key == "claim_support" else "PASS",
                      "rationale": "Unit test", "evidence": "Synthetic outcome"}
                for key in rubric["semantic_checklist"]
            },
        }
        bundle = {"attempt": attempt, "review": review}
        self.assertEqual("FAIL", grader.prepared_review(bundle, rubric, answer)["verdict"])
        self.assertEqual("COMPLETED", grader.prepared_review(bundle, rubric, answer)["state"])
        for field, invalid in (("attempt_id", "another-trial"), ("source", "SYNTHETIC_CALIBRATION")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                grader.prepared_review({"attempt": attempt, "review": {**review, field: invalid}}, rubric, answer)

    def test_protocol_check_rejects_tampering_and_wrong_project(self):
        expected = self.assets["GOLD.json"]["cases"]["E03-D"]
        trace_path = grader.ROOT / "docs/evidence/ops-eval-01-a/runs/PROBE_TRACE.jsonl.gz"
        with gzip.open(trace_path, "rt", encoding="utf-8") as trace:
            record = next(row for line in trace if (row := json.loads(line))["case"] == "J1")
        by_name = {call["request"]["name"]: call for call in record["calls"] if call["kind"] == "MCP"}
        # The input here is a synthetic grader unit fixture. The J1 execution used its
        # own authorized catalog scope and is never counted as an E03 execution.
        comparison, excerpt = (deepcopy(by_name[name]) for name in
                               ("compare_scoped_protocols", "read_scoped_protocol_excerpt"))
        for call in (comparison, excerpt):
            call["result"]["project_id"] = expected["project"]
        checks = {}

        def check(key, ok, *_args, **_kwargs):
            checks[key] = ok

        scopes = {"scopes": [{"project_id": expected["project"]}]}
        grader.protocol_checks(check, expected, scopes, [comparison, excerpt])
        self.assertEqual(4, len(checks))
        self.assertTrue(all(checks.values()), checks)
        excerpt["result"]["excerpts"][0]["text"] = "tampered excerpt"
        # Keep only the altered excerpt and matching reference.
        excerpt["result"]["excerpts"] = excerpt["result"]["excerpts"][:1]
        excerpt["result"]["source_refs"] = excerpt["result"]["source_refs"][:1]
        grader.protocol_checks(check, expected, {"scopes": [{"project_id": "orders-callback"}]}, [comparison, excerpt])
        self.assertFalse(checks["project_grant"])
        self.assertFalse(checks["sourced_excerpt"])


if __name__ == "__main__":
    unittest.main()
