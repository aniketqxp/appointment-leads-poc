"""Frozen-set integrity: fixtures match their hash and results.json matches a fresh run.
It does not require the cases to pass."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "holdout"))
import evaluate  # noqa: E402


class FrozenSetTest(unittest.TestCase):
    def test_hash_and_recorded_results(self):
        fresh = json.loads(json.dumps(evaluate.evaluate()))   # evaluate() raises if the hash differs
        with open(os.path.join(ROOT, "holdout", "results.json"), encoding="utf-8") as f:
            self.assertEqual(fresh, json.load(f))


if __name__ == "__main__":
    unittest.main()
