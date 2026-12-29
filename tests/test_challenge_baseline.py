"""Challenge set guards.

- baseline.json is the historical pre-fix record (5/18). It must stay as recorded.
- postfix_results.json is the current behaviour and must match a fresh run.
- The expected fields in both files must be identical, so scores cannot be raised by editing expectations.
- Every case must now pass.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "challenge"))
sys.path.insert(0, ROOT)
import run_challenge  # noqa: E402


def load(name):
    with open(os.path.join(ROOT, "challenge", name), encoding="utf-8") as f:
        return json.load(f)


class ChallengeTest(unittest.TestCase):
    def test_historical_baseline_is_preserved(self):
        base = load("baseline.json")
        self.assertEqual((base["passed"], base["total"]), (5, 18))

    def test_expectations_not_weakened(self):
        base, post = load("baseline.json"), load("postfix_results.json")
        self.assertEqual([(c["id"], c["expected"]) for c in base["cases"]], [(c["id"], c["expected"]) for c in post["cases"]])

    def test_postfix_record_matches_current_run_and_all_pass(self):
        rows = run_challenge.run_all()
        post = load("postfix_results.json")
        self.assertEqual([(r["id"], r["actual"], r["passed"]) for r in rows], [(c["id"], c["actual"], c["passed"]) for c in post["cases"]])
        self.assertEqual([r["id"] for r in rows if not r["passed"]], [])


if __name__ == "__main__":
    unittest.main()
