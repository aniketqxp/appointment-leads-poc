"""Frozen-set integrity. results.json is the first run (6/16) and must never change.
dev_retest.json is a development retest after rule changes and must match a fresh run.
Neither requires the cases to pass."""
import hashlib
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDOUT = os.path.join(ROOT, "holdout")
sys.path.insert(0, HOLDOUT)
import evaluate  # noqa: E402

FIRST_RUN_SHA256 = "524326bb6023a5ef709e1538691ad23ba3855a3dfb7a772a32afe94cf0614b6b"


class FrozenSetTest(unittest.TestCase):
    def test_first_run_results_preserved(self):
        with open(os.path.join(HOLDOUT, "results.json"), "rb") as f:
            lines = f.read().splitlines()          # hash with LF endings, whatever the checkout used
        self.assertEqual(hashlib.sha256(b"".join(x + bytes([10]) for x in lines)).hexdigest(), FIRST_RUN_SHA256)

    def test_dev_retest_matches_current_run(self):
        fresh = json.loads(json.dumps(evaluate.evaluate()))   # raises if the fixtures hash differs
        with open(os.path.join(HOLDOUT, "dev_retest.json"), encoding="utf-8") as f:
            recorded = json.load(f)
        self.assertTrue(recorded.pop("label").startswith("DEVELOPMENT"))
        self.assertEqual(fresh, recorded)


if __name__ == "__main__":
    unittest.main()
