import json
import os
import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from appointment_leads.adapters import load_raw_dir  # noqa: E402
from appointment_leads.context import Context  # noqa: E402
from appointment_leads.dateparse import parse  # noqa: E402
from appointment_leads.page import embedded_block, page_data, ts_block  # noqa: E402
from appointment_leads.phrasing import clock  # noqa: E402
from appointment_leads.pipeline import Pipeline, evaluate  # noqa: E402

DATA = os.path.join(ROOT, "data")
TZ = ZoneInfo("America/Toronto")


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = Pipeline(DATA).run()
        with open(os.path.join(DATA, "ground_truth.json"), encoding="utf-8") as f:
            cls.truth = json.load(f)

    def test_counts(self):
        labels = [m["label"] for m in self.result["messages"]]
        self.assertEqual(len(labels), 16)
        self.assertEqual(labels.count("not_a_lead"), 6)
        self.assertEqual(labels.count("cancellation"), 1)
        self.assertEqual(len(self.result["leads"]), 9)
        self.assertEqual(len(self.result["calendar"]), 8)

    def test_ground_truth(self):
        self.assertEqual(evaluate(self.result, self.truth), [])

    def test_page_source_in_sync(self):
        with open(os.path.join(ROOT, "web", "demo_page.tsx"), encoding="utf-8") as f:
            self.assertEqual(embedded_block(f.read()), ts_block(page_data(self.result)))

    def test_max_three_items_per_day_when_everything_is_yes(self):
        pd = page_data(self.result)
        moved = {l["move"] for l in pd["leads"] if l["move"]}
        per_day: dict[str, int] = {}
        for e in pd["cal"]:
            if e["title"] not in moved:
                per_day[e["date"]] = per_day.get(e["date"], 0) + 1
        for l in pd["leads"]:
            if l["date"]:
                per_day[l["date"]] = per_day.get(l["date"], 0) + 1
        self.assertLessEqual(max(per_day.values()), 3)

    def test_context_folded_into_questions(self):
        q = {l["id"]: l["question"] for l in self.result["leads"]}
        self.assertIn("rushing over from soccer", q["L13"])
        self.assertIn("right after spin", q["L07"])
        self.assertIn("You already have the vet and lunch that day", q["L22"])
        self.assertIn("no day picked yet", q["L20"])
        self.assertTrue(q["L04"].startswith("The dentist needs to move your cleaning"))

    def test_cancellation_marks_lead(self):
        luna = next(l for l in self.result["leads"] if l["id"] == "L08")
        self.assertEqual(luna["status"], "cancelled")

    def test_no_escaped_unicode_in_page(self):
        with open(os.path.join(ROOT, "web", "demo_page.tsx"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("\\u", src)
        self.assertNotIn("\u202f", src)


class UnitTest(unittest.TestCase):
    def test_outgoing_imessage_dropped(self):
        ctx = Context(DATA)
        msgs = load_raw_dir(os.path.join(DATA, "raw"), ctx.adapter_ctx())
        self.assertFalse(any(m.source == "imessage" for m in msgs))

    def test_weekend_weekday_points_at_coming_week(self):
        sat = datetime(2026, 10, 24, 14, 30, tzinfo=TZ)
        w = parse("climb sunday around 3??", sat)
        self.assertEqual((str(w.day), w.hour), ("2026-11-01", 15.0))

    def test_explicit_date_after_move(self):
        mon = datetime(2026, 10, 26, 8, 5, tzinfo=TZ)
        w = parse("Dr. Lam is out Wednesday morning. Could we move your cleaning to Tuesday, October 27 at 4:00 PM?", mon)
        self.assertEqual((str(w.day), w.hour), ("2026-10-27", 16.0))

    def test_clock_format(self):
        self.assertEqual(clock(19.5), "7:30 PM")
        self.assertEqual(clock(9.0), "9:00 AM")


if __name__ == "__main__":
    unittest.main()
