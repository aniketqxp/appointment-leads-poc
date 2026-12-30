"""Small, explicit date and time parser for casual messages.

Convention: a weekday name points at the planning week. Messages sent on a weekend
talk about the coming Monday-to-Sunday week (so 'sunday' sent on a Saturday means the
Sunday after next Monday); weekday messages talk about the current week.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from .timezones import stated_zone

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]

RE_WEEKDAY = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?\b", re.I)
RE_MONTHDAY = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b", re.I)
RE_RELATIVE = re.compile(r"\b(day after tomorrow|tomorrow|tmrw|tmr|tonight|today|this evening)\b", re.I)
RE_MORNING = re.compile(r"\b(?:today|tomorrow|tmrw|tmr|this|in the) morning\b", re.I)
RE_VAGUE = re.compile(r"\b(sometime next week|next week|sometime soon)\b", re.I)
RE_TIME = re.compile(
    r"\b(\d{1,2}):(\d{2})\s*(am|pm)?|\b(\d{1,2})\s*(am|pm)\b|\b(?:at|around)\s+(\d{1,2})\b(?![:\d])", re.I)
RE_PART = re.compile(r"\b(morning|afternoon|evening)\b", re.I)


# "a.m." / "p.m." after a number. The final dot is kept only where it also ends the sentence.
RE_DOTTED = re.compile(r"(\d)\s*([ap])\.\s?m\b(\.(?!\s+(?:I|We|Let|Sorry|Thanks|See)\b))?", re.I)


# Only wording that states a clock time: "at noon", "12 noon", "Thursday noon". Not "before noon" or a venue name.
_DAY = r"(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|satur|sat|sun)(?:day)?|today|tonight|tomorrow)"
RE_NOON = re.compile(r"(\bat\s+|@\s*|\baround\s+|\b" + _DAY + r"\s+(?:at\s+)?)?(\b12(?::00)?\s*)?\bnoon\b", re.I)
RE_MIDNIGHT = re.compile(r"(?:(?:\bat\b|@|\baround\b|\bby\b|\bbefore\b|\bafter\b|\buntil\b|\btill\b|\b12(?::00)?|\b" + _DAY + r"\b)\s*midnight\b"
                         r"|\bmidnight\s+(?:on\s+)?" + _DAY + r"\b)", re.I)


def plain_meridiem(text: str) -> str:
    text = RE_DOTTED.sub(r"\g<1>\g<2>m", text)
    return RE_NOON.sub(lambda m: (m.group(1) or "") + "12:00pm" if m.group(1) or m.group(2) else m.group(0), text)


@dataclass
class When:
    day: Optional[date]
    hour: Optional[float]          # 19.5 = 7:30 PM
    vague: Optional[str] = None    # e.g. "sometime next week" when there is no day
    issue: Optional[str] = None    # why a stated day/time was left unresolved


def planning_day(weekday: int, sent: date) -> date:
    monday = sent - timedelta(days=sent.weekday())
    if sent.weekday() >= 5:
        monday += timedelta(days=7)
    d = monday + timedelta(days=weekday)
    return d if d >= sent else d + timedelta(days=7)


def _times(text: str) -> list[tuple[int, float]]:
    out = []
    for m in RE_TIME.finditer(text):
        if m.group(1):
            hh, mm, mer = int(m.group(1)), int(m.group(2)), m.group(3)
        elif m.group(4):
            hh, mm, mer = int(m.group(4)), 0, m.group(5)
        else:
            hh, mm, mer = int(m.group(6)), 0, None
        if mer:
            hh = hh % 12 + (12 if mer.lower() == "pm" else 0)
        elif hh < 12:
            hh += 0 if RE_MORNING.search(text) else 12   # casual plans without am/pm are afternoon or evening ("7:30", "around 3")
        out.append((m.start(), hh + mm / 60))
    return out


def _days(text: str, sent: date) -> list[tuple[int, date]]:
    out = []
    for m in RE_MONTHDAY.finditer(text):
        out.append((m.start(), date(sent.year, MONTHS.index(m.group(1).lower()) + 1, int(m.group(2)))))
    taken = [(m.start(), m.end()) for m in RE_MONTHDAY.finditer(text)]
    for m in RE_WEEKDAY.finditer(text):
        # "Tuesday, October 27": the explicit date right after wins over the weekday name
        if any(0 <= s - m.end() <= 3 for s, _ in taken):
            continue
        out.append((m.start(), planning_day(WEEKDAYS.index(m.group(1).lower()), sent)))
    for m in RE_RELATIVE.finditer(text):
        word = m.group(1).lower()
        ahead = 2 if word == "day after tomorrow" else 1 if word in ("tomorrow", "tmrw", "tmr") else 0
        out.append((m.start(), sent + timedelta(days=ahead)))
    return sorted(out)


def parse(text: str, sent: datetime, default_day: Optional[date] = None) -> When:
    """`sent` must be aware and in the recipient's zone; the result is in that zone.
    `default_day` is used when the text gives no day (a new time for an existing plan)."""
    text = plain_meridiem(text)
    if RE_MIDNIGHT.search(text):          # start or end of that day? never guess
        return When(None, None, issue="midnight could mean the start or the end of that day")
    days, times = _days(text, sent.date()), _times(text)
    vague = RE_VAGUE.search(text)
    relative = [m.group(1).lower() for m in RE_RELATIVE.finditer(text)]
    if sent.hour < 4 and any(w in ("tomorrow", "tmrw", "tmr", "day after tomorrow") for w in relative):
        return When(None, None, issue="'tomorrow' sent after midnight could mean either day")
    if not times:
        return When(days[-1][1] if days else default_day, None,
                    vague.group(1).lower() if vague and not days else None)
    zone, claimed, problem = stated_zone(text)
    if problem:
        return When(None, None, issue=problem)
    tpos, hour = times[-1]
    before = [d for p, d in days if p < tpos]
    # the day mentioned closest before the time ("move ... to Tuesday, October 27 at 4:00 PM"),
    # else the first day after it ("8:30ish ... tonight")
    day = (before[-1] if before else days[0][1]) if days else default_day
    if day is None:
        if zone:
            return When(None, None, issue="a time zone needs a date to convert")
        return When(None, hour, vague.group(1).lower() if vague else None)
    if zone and relative and sent.astimezone(zone).date() != sent.date():
        return When(None, None, issue="the relative day differs between the two time zones")
    return _to_recipient(day, hour, zone or sent.tzinfo, claimed, sent.tzinfo)


def _to_recipient(day: date, hour: float, zone, claimed: Optional[int], home) -> When:
    wall = datetime(day.year, day.month, day.day) + timedelta(hours=hour)
    first, second = wall.replace(tzinfo=zone, fold=0), wall.replace(tzinfo=zone, fold=1)
    if first.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != wall:
        return When(None, None, issue="that clock time is skipped by a DST change")
    if first.utcoffset() != second.utcoffset():
        return When(None, None, issue="that clock time happens twice because of a DST change")
    if claimed is not None and first.utcoffset() != timedelta(hours=claimed):
        return When(None, None, issue="the zone abbreviation does not match daylight saving on that date")
    local = first.astimezone(home)
    return When(local.date(), local.hour + local.minute / 60)


def part_of_day(hour: float) -> str:
    return "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
