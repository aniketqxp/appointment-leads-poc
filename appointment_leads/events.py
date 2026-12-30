"""Candidate events: what a thread says about a scheduled thing, whatever the thing is.

Separate from the Yes/No lead pipeline and not wired into the app. It reads speech acts (book, ask, change,
cancel, condition, reply) plus a day or time, not activity names. It needs the owner's own replies to tell
tentative from confirmed: nothing is confirmed until the owner acknowledges it. Conflicting or ambiguous times
are withheld (start None). A review_needed event may still carry a single candidate time for the owner to check.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from .dateparse import MONTHS, RE_TIME, parse
from .detector import NOISE

CONFIRMED, TENTATIVE, REVIEW, CANCELLED = "confirmed", "tentative", "review_needed", "cancelled"


def _re(p: str) -> re.Pattern:
    return re.compile(p, re.I)


BOOKED = _re(r"\b(booked|scheduled|confirmed|locking in|locked in|we have you down|you(?:'re| are) (?:booked|down|set|all set)|"
             r"(?:has|have) been (?:moved|rescheduled)|see you)\b")
NEEDS_REPLY = _re(r"reply \w+ to confirm|please confirm|can you confirm")
ASK = _re(r"\?|\b(can|could|would) (you|we)\b|\bare you (free|available)\b|\bi can do\b|\blet me know\b|\bhow about\b")
CHANGE = _re(r"\b(push|reschedul\w+|moved?|instead|running (?:\d+ ?min\w* )?late|typo|correction|actually|make it)\b|\bnot \d")
CANCEL = _re(r"\b(cancel\w*|call(?:ing)? (?:it )?off|can(?:'|’)?t make it|cannot make it|rain ?check|won(?:'|’)?t make it)\b")
RESTORE = _re(r"\bnever ?mind\b|\bcan make it after all\b|\bstill on\b")
CONDITION = _re(r"\bif\b|\bunless\b|\botherwise\b|\bpermitting\b|\bdepending\b")
HEDGE = _re(r"\b(maybe|might|possibly|tentative\w*|pencil\w*|not sure|let me check|get back to you|i(?:'|’)?ll see)\b")
ACCEPT = _re(r"^\W*(yes|yep|yeah|sure|ok(?:ay)?|perfect|great|got it|sounds good|works|confirmed|see you)\b|\bworks(?: for me)?\b|\bsee you\b")
DECLINE = _re(r"^\W*(no\b(?! (?:problem|worries))|nope|sorry,? no)|\bcan(?:'|’)?t do\b|\bcan(?:'|’)?t\b(?! wait)|\bwon(?:'|’)?t work\b|\bis out\b")
PAST = _re(r"\bthanks for (coming|visiting)\b|\bdid you\b|\bcharged me\b")


NEXT_DAY = _re(r"\bnext (?:mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?\b")
DAY_HALF = _re(r"\b(morning|afternoon|evening|tonight|night)\b")


def _unclear(text: str) -> Optional[str]:
    """Readings the core parser guesses at; a booking must not rest on a guess."""
    if NEXT_DAY.search(text):
        return "'next <weekday>' could mean either week"
    for m in RE_TIME.finditer(text):
        hour = m.group(1) if m.group(1) and not m.group(3) else m.group(6)
        if hour and 7 <= int(hour) <= 11 and not DAY_HALF.search(text):
            return "am or pm not stated"
    return None


@dataclass
class Turn:
    thread: str
    who: str                  # the other party; for the owner's replies, whoever they are replying to
    at: datetime
    text: str
    mine: bool = False
    msg_id: str = ""
    bot: bool = False


@dataclass
class Event:
    thread: str
    who: str
    state: str
    action: str                       # create | reschedule | cancel
    day: Optional[date] = None
    hour: Optional[float] = None
    reason: str = ""
    evidence: list = field(default_factory=list)     # message ids, in order
    conditional: bool = False
    acknowledged: bool = False        # the owner accepted the current day and time

    def start(self, tz) -> Optional[str]:
        if self.day is None or self.hour is None:
            return None
        return (datetime(self.day.year, self.day.month, self.day.day, tzinfo=tz) + timedelta(hours=self.hour)).isoformat()


def normalise(text: str, sent: datetime) -> str:
    """Spellings the core parser does not read: a.m./p.m., noon, "Jan 18", "the 19th"."""
    text = re.sub(r"\b([ap])\.m\.?", r"\1m", text, flags=re.I)
    text = re.sub(r"\bnoon\b", "12:00pm", text, flags=re.I)
    for name in MONTHS:
        text = re.sub(rf"\b{name[:3]}\.?(?=\s+\d)", name.title(), text, flags=re.I)

    def ordinal(m):
        day, month, year = int(m.group(1)), sent.month, sent.year
        if day < sent.day:
            month, year = (1, year + 1) if month == 12 else (month + 1, year)
        try:
            date(year, month, day)
        except ValueError:
            return m.group(0)
        return f"{MONTHS[month - 1].title()} {day}"

    return re.sub(r"\bthe (\d{1,2})(?:st|nd|rd|th)\b", ordinal, text, flags=re.I)


def _read(turn: Turn, tz, default_day):
    """(day, hour, issue, vague, number_of_alternatives) stated in this message."""
    sent = turn.at.astimezone(tz)
    text = normalise(turn.text, sent)
    text = re.sub(r",?\s+not\s+\d{1,2}(?::\d{2})?\b", "", text, flags=re.I)        # "3:40, not 3"
    parts = [p for p in re.split(r"\bor\b", text, flags=re.I) if p]
    try:
        stated = [w for w in (parse(p, sent) for p in parts) if w.day or w.hour is not None]
        w = parse(text, sent, default_day)
    except ValueError:                                                              # e.g. "February 30"
        return None, None, "the date does not exist", None, 1
    day = w.day
    if day and day < sent.date() - timedelta(days=60):
        day = day.replace(year=day.year + 1)
    return day, w.hour, w.issue or _unclear(text), w.vague, len({(s.day, s.hour) for s in stated})


def _noise(turn: Turn) -> bool:
    low = turn.text.lower()
    return turn.bot or bool(PAST.search(low)) or any(re.search(p, low) for p, _ in NOISE)


def candidates(turns: list[Turn], tz_name: str = "America/Toronto") -> list[Event]:
    tz = ZoneInfo(tz_name)
    events: list[Event] = []
    current: dict[str, Event] = {}
    for t in sorted(turns, key=lambda t: t.at):
        ev = current.get(t.thread)
        if not t.mine and _noise(t):
            continue
        text = t.text
        day, hour, issue, vague, options = _read(t, tz, ev.day if ev else None)
        explicit_day = _read(t, tz, None)[0]
        anchored = day is not None or hour is not None or issue is not None
        cancel, restore, change = CANCEL.search(text), RESTORE.search(text), CHANGE.search(text)

        if t.mine:
            if ev is None:
                continue
            ev.evidence.append(t.msg_id)
            if cancel:
                ev.state, ev.action, ev.reason = CANCELLED, "cancel", "you called it off"
            elif DECLINE.search(text):
                if ev.state == TENTATIVE and not (anchored or ASK.search(text)):     # declined, nothing booked
                    events.remove(ev)
                    del current[t.thread]
                else:
                    ev.state, ev.hour, ev.reason = REVIEW, None, "you declined or countered"
            elif HEDGE.search(text):
                ev.state, ev.reason = (TENTATIVE if ev.state != REVIEW else REVIEW), "you have not committed"
            elif anchored and hour is not None and (day, hour) != (ev.day, ev.hour):
                ev.state, ev.hour, ev.reason = REVIEW, None, "your reply names a different time"
            elif ACCEPT.search(text) and ev.state == TENTATIVE and not ev.conditional and ev.hour is not None and ev.day:
                ev.state, ev.reason, ev.acknowledged = CONFIRMED, "you accepted", True
            elif ACCEPT.search(text) and ev.state == CONFIRMED:
                ev.acknowledged = True
            continue

        acts = cancel or restore or change or BOOKED.search(text) or ASK.search(text) or CONDITION.search(text)
        if ev is None:
            if not acts or not (anchored or (vague and ASK.search(text))):
                continue
            ev = Event(t.thread, t.who, TENTATIVE, "cancel" if cancel else "reschedule" if change else "create")
            if day is None and hour is not None and re.search(r"running .*late", text, re.I):
                day = t.at.astimezone(tz).date()
            ev.day, ev.hour = day, hour
            events.append(ev)
            current[t.thread] = ev
            fresh = True
        else:
            fresh = False
        conditional = bool(CONDITION.search(text) or HEDGE.search(text))
        ev.conditional = conditional or (ev.conditional and not BOOKED.search(text))
        booked = bool(BOOKED.search(text)) and not NEEDS_REPLY.search(text) and not conditional
        moved = not fresh and hour is not None and (day, hour) != (ev.day, ev.hour)
        if not (fresh or acts or moved or issue):
            continue
        ev.evidence.append(t.msg_id)
        ev.acknowledged = False                                # anything new from them needs a fresh yes

        if cancel and not restore:
            if change or (not fresh and moved):
                ev.state, ev.action, ev.day, ev.hour, ev.reason = REVIEW, "reschedule", explicit_day, None, "cancel and new time together"
            else:
                ev.state, ev.action, ev.reason = CANCELLED, "cancel", "they called it off"
        elif restore and ev.state == CANCELLED:
            ev.state, ev.action, ev.reason = CONFIRMED if not conditional else TENTATIVE, "create", "cancellation withdrawn"
        elif change and not fresh:
            ev.action = "reschedule" if not re.search(r"typo|correction|\bnot \d", text, re.I) else ev.action
            ev.day = explicit_day or ev.day
            ev.hour = hour
            ev.state = (CONFIRMED if ev.state == CONFIRMED and booked else TENTATIVE) if hour is not None else REVIEW
            ev.reason = "time changed" if hour is not None else "a change was mentioned but no new time was read"
        elif moved:
            ev.state, ev.day, ev.hour, ev.reason = REVIEW, explicit_day, None, "a different time, with no clear change"
        elif booked and ev.state != CANCELLED:
            ev.state, ev.reason = CONFIRMED, "stated as booked"
        elif fresh:
            ev.reason = "conditional" if conditional else "asked or proposed, not accepted"

        if options > 1 and not change:
            ev.state, ev.day, ev.hour, ev.reason = REVIEW, None, None, "more than one option offered"
        if issue:
            ev.state, ev.day, ev.hour, ev.reason = REVIEW, None, None, issue
        elif ev.state != CANCELLED and (ev.day is None or ev.hour is None):
            ev.state = REVIEW
            ev.reason = ev.reason if ev.reason and "offered" in ev.reason else "no single day and time"
    for ev in events:
        if ev.state == CONFIRMED and not ev.acknowledged:
            ev.state, ev.reason = REVIEW, "stated as booked, but you have not replied"
    return events
