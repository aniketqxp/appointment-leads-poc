"""Pins the challenge-set baseline. It does NOT require the challenge cases to pass:
they are authored probes and many fail on the current detector on purpose.
When the detector changes, this test fails and tells you to re-record the baseline.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "challenge"))
sys.path.insert(0, ROOT)
import run_challenge  # noqa: E402


class ChallengeBaselineTest(unittest.TestCase):
    def test_baseline_matches_current_behaviour(self):
        with open(os.path.join(ROOT, "challenge", "baseline.json"), encoding="utf-8") as f:
            base = json.load(f)
        rows = run_challenge.run_all()
        self.assertEqual(len(rows), 18)
        self.assertEqual(len(base["cases"]), 18)
        for r, b in zip(rows, base["cases"]):
            self.assertEqual((r["id"], r["actual"], r["passed"]), (b["id"], b["actual"], b["passed"]),
                             f"{r['id']} changed: re-run `python challenge/run_challenge.py --record` and review the diff")


if __name__ == "__main__":
    unittest.main()
