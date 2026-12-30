"""Explicit noon and midnight. Noon is 12:00; midnight is left unresolved, since the day it belongs to is unclear."""
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from appointment_leads.dateparse import parse  # noqa: E402
from appointment_leads.detector import alternative  # noqa: E402

SENT = datetime.fromisoformat("2026-10-26T12:00:00-04:00")


class NoonMidnightTest(unittest.TestCase):
    def test_midnight_is_never_a_confident_time(self):
        for text in ["Thursday at 12 midnight", "Thursday at 12:00 midnight", "Thursday at midnight", "Thursday midnight",
                     "midnight on Thursday", "tonight at midnight", "Thursday 12 midnight Pacific", "around midnight Friday"]:
            with self.subTest(text=text):
                w = parse(text, SENT)
                self.assertEqual((w.day, w.hour), (None, None))
                self.assertIn("midnight", w.issue)

    def test_noon(self):
        for text in ["Thursday at 12 noon", "Thursday at 12:00 noon", "Thursday at noon", "Thursday noon", "Thursday @ noon"]:
            with self.subTest(text=text):
                w = parse(text, SENT)
                self.assertEqual((w.day.isoformat(), w.hour, w.issue), ("2026-10-29", 12, None))
        self.assertEqual(parse("Thursday at noon Pacific", SENT).hour, 15)

    def test_bounds_and_names_are_not_read_as_a_time(self):
        for text in ["Thursday before noon", "Thursday by noon"]:
            with self.subTest(text=text):
                self.assertIsNone(parse(text, SENT).hour)
        for text in ["Thursday at 7pm at High Noon Cafe", "Thursday at 7pm, Midnight Diner"]:
            with self.subTest(text=text):
                self.assertEqual(parse(text, SENT).hour, 19)

    def test_12_am_pm_unchanged(self):
        self.assertEqual(parse("Thursday at 12 a.m.", SENT).hour, 0)
        self.assertEqual(parse("Thursday at 12 p.m.", SENT).hour, 12)

    def test_new_time_of_midnight_is_flagged(self):
        self.assertIn("midnight", alternative("How about Friday at 12 midnight instead?", SENT).issue)


if __name__ == "__main__":
    unittest.main()
