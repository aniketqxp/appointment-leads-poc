"""Rule-based lead detector: is this message a plan for me, a change, a cancellation, or noise?

Swap in an LLM classifier behind the same `detect()` signature for real traffic; the rules
here are deliberately small and readable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from .dateparse import When, parse, plain_meridiem
from .schema import Message
from .timezones import stated_zone

NOISE = [
    (r"\d+% off|\bsale\b|promo code|members get", "promo"),
    (r"\breceipt\b|\border #", "receipt"),
    (r"has shipped|out for delivery|tracking number", "shipping"),
    (r"patch notes|unsubscribe|newsletter", "announcement"),
    (r"don't forget|reminder:", "reminder of something already planned"),
]
CANCEL = r"raincheck|rain check|can't make it|have to cancel|need to cancel|so sorry"
MOVE = r"\bmove (?:your|our|the)\b|\breschedule\b|\bpush (?:it|to)\b"


PROPOSE = r"\b(?:could we|can we|could you do|can you do|how about|what about|shall we|(?:move|push) it to|reschedule (?:to|for))\b[^.?!]*"
INSTEAD = r"[^.?!,;]*\binstead\b(?! of)"


def alternative(text: str, sent: datetime, default_day: Optional[date] = None) -> Optional[When]:
    """The new day and/or time explicitly proposed in `text`, or None. Days being given up are ignored."""
    text = plain_meridiem(text)        # the dots would otherwise cut the clause short
    low = text.lower()
    m = re.search(PROPOSE, low) or re.search(INSTEAD, low)
    if not m or re.search(r"\b(cancel|skip|raincheck|rain check|forget)\b", m.group(0)):
        return None
    clause = re.sub(r"\b(?:instead of|rather than|not)\s+\w+", "", m.group(0))
    w = parse(clause, sent, default_day)
    if w.hour is None and not w.issue:                       # bare hour: "make it 8", "do 9 instead"
        h = re.search(r"\b(?:do|make it|to)\s+(1[0-2]|[1-9])\b(?![:\d])", clause)
        if h and any(stated_zone(text)):
            w = When(None, None, issue="a time zone was stated with a bare hour")
        elif h:
            w = When(w.day, int(h.group(1)) % 12 + 12.0)
    return w if w.issue or w.day or w.hour is not None else None


@dataclass
class Activity:
    key: str
    label: str          # calendar label
    emoji: str
    minutes: int
    hosted: bool = False    # at the sender's place: "Game night at Dmitri's"
    office: bool = False    # an appointment: title has no person, question ends with "Okay?"
    service: bool = False   # a booking with a provider: question ends with "Book it?"


ACTIVITIES = [
    (r"game night", Activity("game_night", "Game night", "\U0001F3B2", 210)),
    (r"\bclimb", Activity("climbing", "Climbing", "\U0001F9D7", 120)),
    (r"\btrivia\b", Activity("trivia", "Pub trivia", "\U0001F37B", 120)),
    (r"\bdrinks?\b", Activity("drinks", "Drinks", "\U0001F378", 90)),
    (r"\bdinner\b", Activity("dinner", "Dinner", "\U0001F35C", 90)),
    (r"parent-teacher", Activity("parent_teacher", "Parent-teacher chat", "\U0001F3EB", 30, office=True)),
    (r"\bcleaning\b", Activity("dental", "Dental cleaning", "\U0001F9B7", 60, office=True)),
    (r"catch up|long time|coffee or a walk", Activity("catch_up", "Catch-up", "\U0001F44B", 60)),
]
HAIRCUT = Activity("haircut", "Haircut", "\U0001F488", 45, service=True)
DINNER = ACTIVITIES[4][1]


@dataclass
class Detection:
    label: str                      # new_request | reschedule | cancellation | not_a_lead
    reason: str
    activity: Optional[Activity] = None


def detect(msg: Message, contact: Optional[dict], place_kind: Optional[str], has_open_lead: bool) -> Detection:
    text = msg.text.lower()
    if msg.meta.get("bot"):
        return Detection("not_a_lead", "bot or channel announcement")
    for pat, why in NOISE:
        if re.search(pat, text):
            return Detection("not_a_lead", why)
    if has_open_lead and re.search(CANCEL, text):
        if alternative(msg.text, datetime.fromisoformat(msg.received_at)):
            return Detection("reschedule", "cannot make it but proposes another time")
        return Detection("cancellation", "they called it off")
    act = next((a for pat, a in ACTIVITIES if re.search(pat, text)), None)
    if act is None and contact and contact.get("role") == "barber" and re.search(r"opening|slot|fit you in", text):
        act = HAIRCUT
    if act is None and place_kind == "restaurant" and re.search(r"take you out|celebrate|grab a bite", text):
        act = DINNER
    if act and re.search(r"\bat mine\b|\bmy place\b", text):
        act = Activity(**{**act.__dict__, "hosted": True})
    if act is None:
        return Detection("not_a_lead", "small talk, no plan")
    asks = "?" in text or re.search(r"if you want it|let me know|at mine|bring snacks|come over|join us", text)
    if not asks:
        return Detection("not_a_lead", "mentions a plan but asks nothing")
    if re.search(MOVE, text):
        return Detection("reschedule", "asks to move an existing booking", act)
    return Detection("new_request", "asks you to a plan", act)
