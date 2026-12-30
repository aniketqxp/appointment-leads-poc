"""Relative days, stated time zones and DST. All messages are invented; nothing is fetched."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from appointment_leads.dateparse import parse  # noqa: E402
from appointment_leads.pipeline import Pipeline  # noqa: E402

HOME = ZoneInfo("America/Toronto")


def at(text, sent="2026-10-26T12:00:00-04:00"):
    """(resolved local ISO minute or None, parsed result)"""
    w = parse(text, datetime.fromisoformat(sent).astimezone(HOME))
    if w.day is None or w.hour is None:
        return None, w
    return f"{w.day.isoformat()} {int(w.hour):02d}:{round(w.hour % 1 * 60):02d}", w


class RelativeDayTest(unittest.TestCase):
    def check(self, text, sent, want):
        self.assertEqual(at(text, sent)[0], want, f"{text!r} sent {sent}")

    def test_resolved_from_message_timestamp(self):
        sent = "2026-10-26T12:00:00-04:00"
        self.check("lunch today at 1pm?", sent, "2026-10-26 13:00")
        self.check("lunch tomorrow at 1pm?", sent, "2026-10-27 13:00")
        self.check("lunch tmrw at 1pm?", sent, "2026-10-27 13:00")
        self.check("lunch the day after tomorrow at 1pm?", sent, "2026-10-28 13:00")
        self.check("coffee tomorrow morning at 9?", sent, "2026-10-27 09:00")

    def test_day_rollover_uses_recipient_date_not_utc_date(self):
        # 03:30Z on the 27th is still 23:30 on the 26th in Toronto
        self.check("drinks tomorrow at 7pm?", "2026-10-27T03:30:00+00:00", "2026-10-27 19:00")

    def test_month_and_year_rollover(self):
        self.check("brunch tomorrow at 11am?", "2026-10-31T22:00:00-04:00", "2026-11-01 11:00")
        self.check("brunch tomorrow at 11am?", "2026-12-31T22:00:00-05:00", "2027-01-01 11:00")

    def test_tomorrow_just_after_midnight_is_unresolved(self):
        value, w = at("breakfast tomorrow at 9am?", "2026-10-27T00:30:00-04:00")
        self.assertIsNone(value)
        self.assertIsNone(w.day)
        self.assertIn("after midnight", w.issue)


class TimeZoneTest(unittest.TestCase):
    def check(self, text, want, sent="2026-10-26T12:00:00-04:00"):
        self.assertEqual(at(text, sent)[0], want, text)

    def unresolved(self, text, reason, sent="2026-10-26T12:00:00-04:00"):
        value, w = at(text, sent)
        self.assertIsNone(value, text)
        self.assertIsNone(w.hour, text)
        self.assertIn(reason, w.issue or "", text)

    def test_supported_zones_convert(self):
        self.check("call Thursday at 3pm Pacific?", "2026-10-29 18:00")
        self.check("call Thursday at 3pm PT?", "2026-10-29 18:00")
        self.check("call Thursday at 3 PT?", "2026-10-29 18:00")
        self.check("call Thursday at 3pm Chicago time?", "2026-10-29 16:00")

    def test_conversion_can_change_the_date(self):
        self.check("call Thursday at 10pm Pacific?", "2026-10-30 01:00")

    def test_london_and_toronto_change_clocks_on_different_weeks(self):
        self.check("call October 23 at 3pm London time?", "2026-10-23 10:00")   # both on summer time: 5 h
        self.check("call October 28 at 3pm London time?", "2026-10-28 11:00")   # only London has changed: 4 h
        self.check("call November 4 at 3pm London time?", "2026-11-04 10:00")    # both changed: 5 h

    def test_offset_follows_the_event_date_not_the_send_date(self):
        self.check("call November 3 at 3pm UTC?", "2026-11-03 10:00")
        self.check("call October 29 at 3pm UTC?", "2026-10-29 11:00")

    def test_dst_gap_and_repeat_are_unresolved(self):
        self.unresolved("meet November 1 at 1:30am ET?", "happens twice")
        self.unresolved("meet March 14 at 2:30am ET?", "skipped", "2027-03-01T12:00:00-05:00")

    def test_abbreviation_contradicting_dst_is_unresolved(self):
        self.unresolved("call Thursday at 3pm PST?", "does not match")
        self.check("call November 5 at 3pm PST?", "2026-11-05 18:00")

    def test_unsupported_or_ambiguous_zone_is_never_read_as_local(self):
        for text, reason in [
            ("call Thursday at 3pm IST?", "IST"),
            ("call Thursday at 3pm Tokyo time?", "tokyo"),
            ("call Thursday at 3pm Tokyo?", "tokyo"),
            ("call Thursday at 3pm Lisbon time?", "lisbon"),
            ("call Thursday at 3pm my time?", "unknown"),
            ("call Thursday at 3pm in Tokyo?", "whose clock"),
            ("call Thursday at 3pm UTC+2?", "offsets"),
            ("call Thursday at 3pm PT or ET?", "more than one"),
        ]:
            with self.subTest(text=text):
                self.unresolved(text, reason)

    def test_zone_without_a_date_is_unresolved(self):
        self.unresolved("free for a call at 3pm Pacific?", "needs a date")

    def test_relative_day_that_differs_between_zones_is_unresolved(self):
        # 01:30 Tuesday in Toronto is still Monday in Los Angeles
        self.unresolved("call today at 9pm Pacific?", "differs", "2026-10-27T01:30:00-04:00")

    def test_ordinary_words_are_not_zones(self):
        for text in ["PT session Thursday at 3pm?", "CT scan Thursday, lunch after at 3pm?",
                     "Thursday at 3pm, dinner time works", "Thursday at 3pm same time as before",
                     "Thursday at 3pm in Central Park?"]:
            with self.subTest(text=text):
                value, w = at(text)
                self.assertIsNone(w.issue)
                self.assertEqual(value, "2026-10-29 15:00")


class UnclearRescheduleTest(unittest.TestCase):
    """An unclear new time must not keep the old time, and must not become a cancellation."""

    def run_thread(self, *texts):
        with tempfile.TemporaryDirectory() as tmp:
            d = os.path.join(tmp, "data")
            shutil.copytree(os.path.join(ROOT, "data"), d)
            shutil.rmtree(os.path.join(d, "raw"))
            os.mkdir(os.path.join(d, "raw"))
            msgs = [{"id": f"t{i}", "channel_id": "c1", "timestamp": f"2026-10-26T{12 + i}:00:00-04:00",
                     "author": {"id": "u1", "username": "orla", "global_name": "Orla Fennimore"}, "content": t}
                    for i, t in enumerate(texts)]
            with open(os.path.join(d, "raw", "discord.json"), "w", encoding="utf-8") as f:
                json.dump(msgs, f)
            return Pipeline(d).run()["leads"]

    def test_unsupported_zone_in_new_time(self):
        leads = self.run_thread("Want to grab dinner Thursday at 7pm?",
                                "Can't make it at 7, how about 9pm Tokyo time instead?")
        self.assertEqual(len(leads), 1)
        self.assertEqual((leads[0]["status"], leads[0]["start"]), ("open", None))
        self.assertIn("tokyo", leads[0]["time_issue"])


if __name__ == "__main__":
    unittest.main()
