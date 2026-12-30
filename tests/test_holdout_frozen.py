"""Frozen-set integrity. Earlier evidence is pinned by hash and never regenerated:
results.json is the first run (6/16), dev_retest.json the first development retest (8/16).
dev_retest_2.json is the latest development retest and must match a fresh run.
None of this requires the cases to pass."""
import hashlib
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDOUT = os.path.join(ROOT, "holdout")
sys.path.insert(0, HOLDOUT)
import evaluate  # noqa: E402

PINNED = {
    "results.json": "524326bb6023a5ef709e1538691ad23ba3855a3dfb7a772a32afe94cf0614b6b",
    "dev_retest.json": "f1c46a42adbe3bae143d63f006a2405cf980e71aaac3b8bcd44945e5a570d663",
}


class FrozenSetTest(unittest.TestCase):
    def test_earlier_results_preserved(self):
        for name, want in PINNED.items():
            with self.subTest(name=name), open(os.path.join(HOLDOUT, name), "rb") as f:
                lines = f.read().splitlines()          # hash with LF endings, whatever the checkout used
                self.assertEqual(hashlib.sha256(b"".join(x + bytes([10]) for x in lines)).hexdigest(), want)

    def test_latest_dev_retest_matches_current_run(self):
        fresh = json.loads(json.dumps(evaluate.evaluate()))   # raises if the fixtures hash differs
        with open(os.path.join(HOLDOUT, "dev_retest_2.json"), encoding="utf-8") as f:
            recorded = json.load(f)
        self.assertTrue(recorded.pop("label").startswith("DEVELOPMENT"))
        self.assertEqual(fresh, recorded)


if __name__ == "__main__":
    unittest.main()
