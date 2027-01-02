"""Focused tests for the bounded deterministic RFC 5545/5546-style VEVENT lane.

All fixtures are invented (@example.com, synthetic UIDs). No real accounts, sender auth, or external calls.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from appointment_leads.events import (  # noqa: E402
    CANCELLED,
    CONFIRMED,
    MAX_EVENTS_PER_TURN,
    MAX_INPUT_BYTES,
    MAX_LINES,
    REVIEW,
    TENTATIVE,
    StructuredTurn,
    structured_events,
)

OWNER = "owner@example.com"


def ical(body: str, method: str = "REQUEST") -> str:
    header = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Example//Test//EN\r\n"
    if method:
        header += f"METHOD:{method}\r\n"
    return header + body.strip() + "\r\nEND:VCALENDAR\r\n"


class StructuredEventLaneTest(unittest.TestCase):
    def test_valid_inbound_invite_stays_tentative_and_converts_tz(self):
        utc_inv = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-001@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART:20270204T190000Z\r\n"
            "STATUS:CONFIRMED\r\n"
            "ORGANIZER;CN=Sam Patel:mailto:sam@example.com\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "SUMMARY:Dental Checkup\r\n"
            "END:VEVENT"
        )
        events = structured_events([StructuredTurn(utc_inv, msg_id="m1")], tz_name="America/Toronto", owner_email=OWNER)
        self.assertEqual(len(events), 1)
        e = events[0]
        # Inbound REQUEST must not assume owner accepted even with STATUS:CONFIRMED / spoofed PARTSTAT.
        self.assertEqual(e.state, TENTATIVE)
        self.assertFalse(e.acknowledged)
        self.assertEqual(e.action, "create")
        self.assertEqual(e.uid, "inv-001@example.com")
        self.assertEqual(e.who, "Sam Patel")
        self.assertEqual(e.day.isoformat(), "2027-02-04")
        self.assertEqual(e.hour, 14.0)  # 19:00 UTC == 14:00 EST (-05:00)
        self.assertEqual(e.evidence, ["m1"])

    def test_explicit_owner_reply_controls_confirmation(self):
        inv = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-002@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/Toronto:20270205T103000\r\n"
            "ORGANIZER;CN=Maya Lin:mailto:maya@example.com\r\n"
            "END:VEVENT"
        )
        reply_yes = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-002@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/Toronto:20270205T103000\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        events = structured_events(
            [StructuredTurn(inv, msg_id="m1"), StructuredTurn(reply_yes, msg_id="m2", mine=True)],
            tz_name="America/Toronto",
            owner_email=OWNER,
        )
        self.assertEqual(len(events), 1)
        e = events[0]
        self.assertEqual((e.state, e.acknowledged, e.day.isoformat(), e.hour), (CONFIRMED, True, "2027-02-05", 10.5))
        self.assertEqual(e.evidence, ["m1", "m2"])

        reply_conflict = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-002@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/Toronto:20270205T120000\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        conflict = structured_events(
            [StructuredTurn(inv, msg_id="m1"), StructuredTurn(reply_conflict, msg_id="m2", mine=True)],
            tz_name="America/Toronto",
            owner_email=OWNER,
        )[0]
        self.assertEqual((conflict.state, conflict.acknowledged, conflict.day, conflict.hour), (REVIEW, False, None, None))

        reply_decline = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-002@example.com\r\n"
            "SEQUENCE:0\r\n"
            "ATTENDEE;PARTSTAT=DECLINED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        declined = structured_events(
            [StructuredTurn(inv, msg_id="m1"), StructuredTurn(reply_decline, msg_id="m2", mine=True)],
            tz_name="America/Toronto",
            owner_email=OWNER,
        )[0]
        self.assertEqual((declined.state, declined.acknowledged), (REVIEW, False))

    def test_reply_requires_trusted_mine_method_reply_and_exact_revision(self):
        inv = ical(
            "BEGIN:VEVENT\r\n"
            "UID:rev-001@example.com\r\n"
            "SEQUENCE:1\r\n"
            "DTSTART;TZID=America/Toronto:20270205T103000\r\n"
            "END:VEVENT"
        )
        # METHOD:REQUEST claiming PARTSTAT=ACCEPTED must NOT approve even if mine=True.
        req_with_partstat = ical(
            "BEGIN:VEVENT\r\n"
            "UID:rev-001@example.com\r\n"
            "SEQUENCE:1\r\n"
            "DTSTART;TZID=America/Toronto:20270205T103000\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REQUEST",
        )
        not_reply = structured_events(
            [StructuredTurn(inv, "m1"), StructuredTurn(req_with_partstat, "m2", mine=True)],
            owner_email=OWNER,
        )[0]
        self.assertFalse(not_reply.acknowledged)
        self.assertNotEqual(not_reply.state, CONFIRMED)

        # Inbound METHOD:REPLY (mine=False) must NOT confirm.
        reply_accept = ical(
            "BEGIN:VEVENT\r\n"
            "UID:rev-001@example.com\r\n"
            "SEQUENCE:1\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        inbound_reply = structured_events(
            [StructuredTurn(inv, "m1"), StructuredTurn(reply_accept, "m2", mine=False)],
            owner_email=OWNER,
        )[0]
        self.assertEqual((inbound_reply.state, inbound_reply.acknowledged), (REVIEW, False))

        # Unknown UID on METHOD:REPLY -> review_needed.
        unknown = structured_events([StructuredTurn(reply_accept, "m1", mine=True)], owner_email=OWNER)
        self.assertEqual(len(unknown), 1)
        self.assertEqual((unknown[0].state, unknown[0].acknowledged, unknown[0].day, unknown[0].hour), (REVIEW, False, None, None))

        # Stale REPLY SEQUENCE:0 after invite SEQUENCE:1 is ignored.
        stale_reply = ical(
            "BEGIN:VEVENT\r\n"
            "UID:rev-001@example.com\r\n"
            "SEQUENCE:0\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        after_stale = structured_events(
            [StructuredTurn(inv, "m1"), StructuredTurn(stale_reply, "m2", mine=True)],
            owner_email=OWNER,
        )[0]
        self.assertEqual((after_stale.state, after_stale.acknowledged, after_stale.hour), (TENTATIVE, False, 10.5))

        # Future REPLY SEQUENCE:2 after invite SEQUENCE:1 -> review_needed, time withheld.
        future_reply = ical(
            "BEGIN:VEVENT\r\n"
            "UID:rev-001@example.com\r\n"
            "SEQUENCE:2\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        after_future = structured_events(
            [StructuredTurn(inv, "m1"), StructuredTurn(future_reply, "m2", mine=True)],
            owner_email=OWNER,
        )[0]
        self.assertEqual((after_future.state, after_future.acknowledged, after_future.day, after_future.hour), (REVIEW, False, None, None))

    def test_update_and_cancel_by_uid(self):
        orig = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-003@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/Toronto:20270206T090000\r\n"
            "ORGANIZER:mailto:clinic@example.com\r\n"
            "END:VEVENT"
        )
        accept = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-003@example.com\r\n"
            "SEQUENCE:0\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        update = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-003@example.com\r\n"
            "SEQUENCE:1\r\n"
            "DTSTART;TZID=America/Toronto:20270206T110000\r\n"
            "ORGANIZER:mailto:clinic@example.com\r\n"
            "END:VEVENT"
        )
        updated = structured_events(
            [StructuredTurn(orig, "m1"), StructuredTurn(accept, "m2", mine=True), StructuredTurn(update, "m3")],
            owner_email=OWNER,
        )
        self.assertEqual(len(updated), 1)
        e = updated[0]
        # Update resets acknowledgement until owner replies again.
        self.assertEqual((e.state, e.action, e.acknowledged, e.hour, e.sequence), (TENTATIVE, "reschedule", False, 11.0, 1))
        self.assertEqual(e.evidence, ["m1", "m2", "m3"])

        cancel = ical(
            "BEGIN:VEVENT\r\n"
            "UID:inv-003@example.com\r\n"
            "SEQUENCE:2\r\n"
            "STATUS:CANCELLED\r\n"
            "END:VEVENT",
            method="CANCEL",
        )
        cancelled = structured_events(
            [StructuredTurn(orig, "m1"), StructuredTurn(update, "m2"), StructuredTurn(cancel, "m3")],
            owner_email=OWNER,
        )
        self.assertEqual(len(cancelled), 1)
        self.assertEqual((cancelled[0].state, cancelled[0].action, cancelled[0].acknowledged), (CANCELLED, "cancel", False))

    def test_missing_and_ambiguous_dates_are_withheld(self):
        cases = {
            "missing_dtstart": "UID:bad-1@example.com\r\nSEQUENCE:0",
            "date_only": "UID:bad-2@example.com\r\nDTSTART;VALUE=DATE:20270204",
            "floating_local": "UID:bad-3@example.com\r\nDTSTART:20270204T140000",
            "unsupported_tz": "UID:bad-4@example.com\r\nDTSTART;TZID=Asia/Tokyo:20270204T140000",
            "invalid_date": "UID:bad-5@example.com\r\nDTSTART:20270230T140000Z",
            "fallback_ambiguous_dst": "UID:bad-6@example.com\r\nDTSTART;TZID=America/Toronto:20261101T013000",
            "spring_gap_dst": "UID:bad-7@example.com\r\nDTSTART;TZID=America/Toronto:20270314T023000",
        }
        for label, fields in cases.items():
            with self.subTest(label=label):
                raw = ical(f"BEGIN:VEVENT\r\n{fields}\r\nEND:VEVENT")
                events = structured_events([StructuredTurn(raw, msg_id=label)], owner_email=OWNER)
                self.assertEqual(len(events), 1)
                self.assertEqual((events[0].state, events[0].day, events[0].hour), (REVIEW, None, None))

    def test_folded_lines_unfold_cleanly(self):
        folded = (
            "BEGIN:VCALENDAR\r\n"
            "VERSION:2.0\r\n"
            "METHOD:REQUEST\r\n"
            "BEGIN:VEVENT\r\n"
            "UID:fold-\r\n"
            " 001@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/\r\n"
            "\tToronto:20270207T150000\r\n"
            "ORGANIZER;CN=Jordan\r\n"
            "  Reed:mailto:jordan@example.com\r\n"
            "SUMMARY:Long summary folded\r\n"
            " across two lines\r\n"
            "END:VEVENT\r\n"
            "END:VCALENDAR\r\n"
        )
        events = structured_events([StructuredTurn(folded, msg_id="mf")], owner_email=OWNER)
        self.assertEqual(len(events), 1)
        e = events[0]
        self.assertEqual((e.uid, e.state, e.day.isoformat(), e.hour), ("fold-001@example.com", TENTATIVE, "2027-02-07", 15.0))
        self.assertEqual(e.who, "Jordan Reed")

    def test_duplicate_uid_sequence_idempotent_conflict_and_stale(self):
        inv_seq1 = ical(
            "BEGIN:VEVENT\r\n"
            "UID:dup-001@example.com\r\n"
            "SEQUENCE:1\r\n"
            "DTSTART;TZID=America/Toronto:20270208T130000\r\n"
            "END:VEVENT"
        )
        accept = ical(
            "BEGIN:VEVENT\r\n"
            "UID:dup-001@example.com\r\n"
            "SEQUENCE:1\r\n"
            "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
            "END:VEVENT",
            method="REPLY",
        )
        # Idempotent resend preserves confirmed state and does not duplicate.
        idem = structured_events(
            [StructuredTurn(inv_seq1, "m1"), StructuredTurn(accept, "m2", mine=True), StructuredTurn(inv_seq1, "m3")],
            owner_email=OWNER,
        )
        self.assertEqual(len(idem), 1)
        self.assertEqual((idem[0].state, idem[0].acknowledged, idem[0].evidence), (CONFIRMED, True, ["m1", "m2", "m3"]))

        # Stale SEQUENCE:0 after SEQUENCE:1 is ignored.
        stale_seq0 = ical(
            "BEGIN:VEVENT\r\n"
            "UID:dup-001@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/Toronto:20270208T090000\r\n"
            "END:VEVENT"
        )
        after_stale = structured_events(
            [StructuredTurn(inv_seq1, "m1"), StructuredTurn(accept, "m2", mine=True), StructuredTurn(stale_seq0, "m3")],
            owner_email=OWNER,
        )
        self.assertEqual(len(after_stale), 1)
        self.assertEqual((after_stale[0].state, after_stale[0].hour, after_stale[0].sequence), (CONFIRMED, 13.0, 1))

        # Conflicting DTSTART at identical UID + SEQUENCE:1 withholds time for review.
        conflict_seq1 = ical(
            "BEGIN:VEVENT\r\n"
            "UID:dup-001@example.com\r\n"
            "SEQUENCE:1\r\n"
            "DTSTART;TZID=America/Toronto:20270208T160000\r\n"
            "END:VEVENT"
        )
        conflict = structured_events(
            [StructuredTurn(inv_seq1, "m1"), StructuredTurn(conflict_seq1, "m2")],
            owner_email=OWNER,
        )
        self.assertEqual(len(conflict), 1)
        self.assertEqual((conflict[0].state, conflict[0].day, conflict[0].hour, conflict[0].acknowledged), (REVIEW, None, None, False))

    def test_no_confirmation_from_unrelated_text_or_valarm(self):
        inv = ical(
            "BEGIN:VEVENT\r\n"
            "UID:noise-001@example.com\r\n"
            "SEQUENCE:0\r\n"
            "DTSTART;TZID=America/Toronto:20270209T100000\r\n"
            "BEGIN:VALARM\r\n"
            "ACTION:DISPLAY\r\n"
            "STATUS:CONFIRMED\r\n"
            "DESCRIPTION:Confirmed! See you at 10am.\r\n"
            "END:VALARM\r\n"
            "END:VEVENT"
        )
        turns = [
            StructuredTurn("Confirmed! You're booked for Thursday at 2pm.", msg_id="p1"),
            StructuredTurn("Great, accepted, see you then!", msg_id="p2", mine=True),
            StructuredTurn(inv, msg_id="m1"),
            StructuredTurn("Sounds good, confirmed!", msg_id="p3", mine=True),
        ]
        events = structured_events(turns, owner_email=OWNER)
        self.assertEqual(len(events), 1)
        self.assertEqual((events[0].state, events[0].acknowledged, events[0].evidence), (TENTATIVE, False, ["m1"]))

    def test_malformed_edge_cases_and_limits(self):
        bad_cases = {
            "missing_uid": "DTSTART:20270210T150000Z",
            "rrule": "UID:r-1@example.com\r\nDTSTART:20270210T150000Z\r\nRRULE:FREQ=WEEKLY",
            "dup_dtstart": "UID:d-1@example.com\r\nDTSTART:20270210T150000Z\r\nDTSTART:20270210T160000Z",
            "huge_sequence": "UID:s-1@example.com\r\nSEQUENCE:" + ("9" * 5000) + "\r\nDTSTART:20270210T150000Z",
            "conflicting_attendee": (
                "UID:a-1@example.com\r\n"
                "SEQUENCE:0\r\n"
                "DTSTART:20270210T150000Z\r\n"
                "ATTENDEE;PARTSTAT=ACCEPTED:mailto:owner@example.com\r\n"
                "ATTENDEE;PARTSTAT=DECLINED:mailto:owner@example.com"
            ),
        }
        for label, fields in bad_cases.items():
            with self.subTest(label=label):
                raw = ical(f"BEGIN:VEVENT\r\n{fields}\r\nEND:VEVENT")
                events = structured_events([StructuredTurn(raw, msg_id=label)], owner_email=OWNER)
                self.assertEqual(len(events), 1)
                self.assertEqual((events[0].state, events[0].day, events[0].hour), (REVIEW, None, None))

        # Oversized byte payload returns REVIEW instead of parsing unbounded input.
        oversized = "X" * (MAX_INPUT_BYTES + 1)
        ov_ev = structured_events([StructuredTurn(oversized, msg_id="ov")], owner_email=OWNER)
        self.assertEqual([(e.state, e.day, e.hour) for e in ov_ev], [(REVIEW, None, None)])

        # Excessive logical line count returns REVIEW.
        too_many_lines = "\r\n".join(["NOTE:x"] * (MAX_LINES + 1))
        ln_ev = structured_events([StructuredTurn(too_many_lines, msg_id="ln")], owner_email=OWNER)
        self.assertEqual([(e.state, e.day, e.hour) for e in ln_ev], [(REVIEW, None, None)])

        # Excessive VEVENT count caps parsing and emits REVIEW.
        blocks = "\r\n".join(
            f"BEGIN:VEVENT\r\nUID:e-{i}@example.com\r\nDTSTART:20270210T150000Z\r\nEND:VEVENT"
            for i in range(MAX_EVENTS_PER_TURN + 2)
        )
        many_ev = structured_events([StructuredTurn(ical(blocks), msg_id="many")], owner_email=OWNER)
        self.assertEqual(many_ev[-1].state, REVIEW)
        self.assertIsNone(many_ev[-1].day)
        self.assertLessEqual(len(many_ev), MAX_EVENTS_PER_TURN + 1)


if __name__ == "__main__":
    unittest.main()
