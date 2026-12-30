"""Forwarded invitations vs quoted history, and proposed new times vs cancellations. Invented data only."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "challenge"))
sys.path.insert(0, os.path.join(ROOT, "holdout"))
from appointment_leads.adapters import strip_quoted  # noqa: E402
from cases import wa  # noqa: E402
from evaluate import run_case  # noqa: E402

HEAD = "---------- Forwarded message ---------\nFrom: D <d@example.com>\nDate: Sat, Oct 24, 2026\nSubject: plans\n\n"


def run(*texts):
    msgs = [wa(f"t{i}", "14165550311", f"2026-10-26T{9 + i:02d}:00:00-04:00", t, "Owen Takeda") for i, t in enumerate(texts)]
    return run_case({"raw": {"whatsapp_t": msgs}})


class ForwardTest(unittest.TestCase):
    def test_invited_forward_keeps_body_without_headers(self):
        out = strip_quoted("Want to come with me?\n\n" + HEAD + "Tasting dinner, Friday at 7 PM.")
        self.assertEqual(out, "Want to come with me?\nTasting dinner, Friday at 7 PM.")

    def test_uninvited_forward_is_dropped(self):
        self.assertEqual(strip_quoted("lol look at this\n\n" + HEAD + "Dinner Friday at 8?"), "lol look at this")

    def test_quoted_history_inside_and_outside_a_forward_stays_dropped(self):
        inner = "Tasting Friday at 7.\n\nOn Mon, Oct 19, 2026 at 9:00 AM D wrote:\nDinner Tuesday at 6?"
        self.assertNotIn("Tuesday", strip_quoted("Come with me?\n\n" + HEAD + inner))
        reply = "Want to come?\n\nOn Mon, Oct 19, 2026 at 9:00 AM D wrote:\nDinner Tuesday at 6?"
        self.assertEqual(strip_quoted(reply), "Want to come?")
        self.assertEqual(strip_quoted("Thanks!\nFrom: D\nSent: Monday\nDinner Tuesday at 6?"), "Thanks!")


class RebookTest(unittest.TestCase):
    ASK = "drinks wednesday at 8pm?"

    def check(self, follow_up, label, status, start):
        out = run(self.ASK, follow_up)
        self.assertEqual(out["labels"]["whatsapp:wamid.t1"], label, follow_up)
        self.assertEqual([(l["status"], l["start"]) for l in out["leads"]], [(status, start)], follow_up)

    def test_alternative_is_a_reschedule_of_the_same_lead(self):
        for text, start in [
            ("can't make it wednesday anymore, could we do thursday same time?", "2026-10-29T20:00:00-04:00"),
            ("so sorry, how about friday at 7pm?", "2026-10-30T19:00:00-04:00"),
            ("can't make it, could we do 9 instead?", "2026-10-28T21:00:00-04:00"),
            ("could we do thursday instead of wednesday? can't make it", "2026-10-29T20:00:00-04:00"),
        ]:
            self.check(text, "reschedule", "open", start)

    def test_no_explicit_alternative_is_still_a_cancellation(self):
        for text in ["can't make it wednesday, sorry", "so sorry, raincheck. maybe another time?",
                     "have to cancel, can we cancel thursday too?", "can't make it. how about that game?"]:
            self.check(text, "cancellation", "cancelled", "2026-10-28T20:00:00-04:00")

    def test_after_a_cancellation_nothing_is_revived(self):
        out = run(self.ASK, "so sorry, raincheck", "so sorry, how about friday at 7pm?")
        self.assertEqual([l["status"] for l in out["leads"]], ["cancelled"])


if __name__ == "__main__":
    unittest.main()
