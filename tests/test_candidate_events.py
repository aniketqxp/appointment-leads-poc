"""Candidate-event layer: safety rules on invented threads, plus the recorded development results.
None of this requires the evaluation sets to pass."""
import hashlib
import importlib.util
import json
import os
import sys
import unittest
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from appointment_leads.events import Turn, candidates  # noqa: E402

spec = importlib.util.spec_from_file_location("events_evaluate", os.path.join(ROOT, "events_eval", "evaluate.py"))
evaluate = importlib.util.module_from_spec(spec)      # holdout/ also has an evaluate.py
spec.loader.exec_module(evaluate)

PINNED = {"first_run_existing_sets.json": "b3b35466dbf4d547a8cf57a9edfc58c7cddc065f4c8d1a1530bf427a309a7cb6", "first_run.json": "8a710751e550182a349c0c30c673921610b182295a12aa3cdb547245b697b69a"}


def lf_sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def run(*messages):
    """messages: (mine, text), an hour apart from Monday Feb 1, 2027."""
    t0 = datetime.fromisoformat("2027-02-01T10:00:00-05:00")
    return candidates([Turn("t", "Ilse Varga", t0 + timedelta(hours=i), text, mine=mine, msg_id=str(i))
                       for i, (mine, text) in enumerate(messages)])


def one(*messages):
    events = run(*messages)
    assert len(events) == 1, events
    e = events[0]
    return e.state, (e.day.isoformat() if e.day else None), e.hour


class SafetyTest(unittest.TestCase):
    def test_confirmed_needs_the_owners_acknowledgement(self):
        ask = (False, "You're booked for Thursday at 2pm.")
        self.assertEqual(one(ask)[0], "review_needed")
        self.assertEqual(one(ask, (True, "Great")), ("confirmed", "2027-02-04", 14))

    def test_proposal_and_condition_stay_tentative(self):
        self.assertEqual(one((False, "Could you do Thursday at 2pm?"))[0], "tentative")
        self.assertEqual(one((False, "If it stays dry we're still on Thursday at 2pm."), (True, "ok"))[0], "tentative")

    def test_alternatives_and_unexplained_new_time_are_withheld(self):
        self.assertEqual(one((False, "Thursday at 2pm or Friday at 4pm?")), ("review_needed", None, None))
        state, _, hour = one((False, "Booked: Thursday at 2pm."), (True, "ok"), (False, "See you Thursday at 3pm."))
        self.assertEqual((state, hour), ("review_needed", None))

    def test_guessed_readings_are_withheld(self):
        for text in ["Booked you Thursday at 10:15.", "Your visit is booked for next Friday at 3pm."]:
            with self.subTest(text=text):
                self.assertEqual(one((False, text), (True, "ok"))[::2], ("review_needed", None))

    def test_change_and_cancel_stay_on_the_thread(self):
        moved = run((False, "Booked: Thursday at 2pm."), (True, "ok"),
                    (False, "Your slot has been moved to Friday at 4pm."), (True, "ok"))
        self.assertEqual([(e.state, e.action, e.hour, e.evidence) for e in moved],
                         [("confirmed", "reschedule", 16, ["0", "1", "2", "3"])])
        self.assertEqual(one((False, "Booked: Thursday at 2pm."), (False, "I have to cancel Thursday."))[0], "cancelled")

    def test_noise_and_declined_invitations_make_nothing(self):
        self.assertEqual(run((False, "FLASH SALE: book by Friday at 5pm and save 30%!")), [])
        self.assertEqual(run((False, "Thanks for coming in yesterday at 3pm.")), [])


class RecordedResultsTest(unittest.TestCase):
    def test_first_runs_preserved(self):
        for name, want in PINNED.items():
            with self.subTest(name=name):
                self.assertEqual(lf_sha(os.path.join(ROOT, "events_eval", name)), want)

    def test_dev_retest_matches_current_run(self):
        with open(os.path.join(ROOT, "events_eval", "dev_retest.json"), encoding="utf-8") as f:
            self.assertEqual(json.loads(json.dumps(evaluate.evaluate())), json.load(f))


if __name__ == "__main__":
    unittest.main()
