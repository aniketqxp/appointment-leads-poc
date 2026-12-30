"""Punctuated "a.m." / "p.m." must read like "am" / "pm". Invented messages only."""
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from appointment_leads.dateparse import parse  # noqa: E402
from appointment_leads.detector import alternative  # noqa: E402

SENT = datetime.fromisoformat("2026-10-26T12:00:00-04:00")


def hour(text):
    return parse(text, SENT).hour


class MeridiemTest(unittest.TestCase):
    def test_punctuated_forms(self):
        for text, want in [("10:20 a.m.", 10 + 20 / 60), ("10:20 p.m.", 22 + 20 / 60), ("9 a.m.", 9), ("9 p.m.", 21),
                           ("9 A.M.", 9), ("9 a. m.", 9), ("9a.m.", 9), ("9:15 a.m", 9.25)]:
            with self.subTest(text=text):
                self.assertAlmostEqual(hour(f"Thursday at {text}"), want)

    def test_noon_and_midnight(self):
        for text, want in [("12 p.m.", 12), ("12:00 p.m.", 12), ("12:30 p.m.", 12.5),
                           ("12 a.m.", 0), ("12:00 a.m.", 0), ("12:30 a.m.", 0.5)]:
            with self.subTest(text=text):
                self.assertEqual(hour(f"Thursday at {text}"), want)

    def test_zone_after_punctuated_time_still_converts(self):
        self.assertEqual(hour("Thursday at 9 a.m. Pacific"), 12)
        self.assertEqual(hour("Thursday at 9 a.m. PT"), 12)
        self.assertIsNotNone(parse("Thursday at 3 p.m. Tokyo time", SENT).issue)

    def test_new_time_proposal(self):
        w = alternative("Can't make it. How about Friday at 10 a.m. instead?", SENT)
        self.assertEqual((w.day.isoformat(), w.hour), ("2026-10-30", 10))
        w = alternative("How about 10 a.m. Friday?", SENT)
        self.assertEqual((w.day.isoformat(), w.hour), ("2026-10-30", 10))

    def test_sentence_after_the_time_stays_separate(self):
        w = alternative("How about Friday at 4 p.m. I am away Monday.", SENT)
        self.assertEqual((w.day.isoformat(), w.hour), ("2026-10-30", 16))


if __name__ == "__main__":
    unittest.main()
