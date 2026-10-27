"""Turn a lead into one personal-assistant style question, e.g.
'Nadia wants drinks tonight at 8:30 PM on the Danforth, right after spin. Go?'"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from .checks import Note
from .dateparse import part_of_day


def clock(hour: float) -> str:
    hh, mm = int(hour), round((hour - int(hour)) * 60)
    return f"{(hh + 11) % 12 + 1}:{mm:02d} {'PM' if hh >= 12 else 'AM'}"


def when_phrase(start: Optional[datetime], now: datetime, vague: Optional[str]) -> str:
    if start is None:
        return vague or "at some point"
    hour = start.hour + start.minute / 60
    if start.date() == now.date():
        return f"{'tonight' if hour >= 17 else 'today'} at {clock(hour)}"
    return f"{start.strftime('%a')} at {clock(hour)}"


# sentence templates per activity: {who} {who_poss} {role} {when} {at} {extra}
TEMPLATES = {
    "dinner": "{who} wants to take you to dinner {when}{at}{extra}",
    "climbing": "{who} wants to go climbing {when}{at}",
    "game_night": "{who_poss} game night is {when}",
    "catch_up": "{who} wants to catch up {when}",
    "dental": "The {role} wants to book your cleaning {when}",
    "dental_move": "The {role} needs to move your cleaning from {old} to {when}",
    "parent_teacher": "{Role} wants a parent-teacher chat {when}",
    "trivia": "{who} wants you for pub trivia {when}",
    "haircut": "{who} can fit in your haircut {when}",
    "drinks": "{who} wants drinks {when}{at}",
}


def question(activity, contact: dict, start: Optional[datetime], now: datetime, vague: Optional[str],
             place: Optional[dict], note: Optional[Note], occasion: Optional[str], moved_from: Optional[datetime]) -> str:
    key = activity.key + ("_move" if moved_from is not None else "")
    role = contact.get("role") or contact["short"]
    at = f" {place['prep']} {place['short']}" if place and not activity.hosted and not activity.office else ""
    old = f"{moved_from.strftime('%a')} {part_of_day(moved_from.hour)}" if moved_from else ""
    s = TEMPLATES.get(key, "{who} asked about " + activity.label.lower() + " {when}").format(
        who=contact["short"], who_poss=contact["short"] + "'s", role=role, Role=role[0].upper() + role[1:],
        when=when_phrase(start, now, vague), at=at, old=old,
        extra=f" to {occasion}" if occasion else "")
    if start is None:
        s += ", no day picked yet"
    if note:
        s += note.text
    end = "Still go?" if note and note.still else "Okay?" if activity.office else "Book it?" if activity.service else "Go?"
    return f"{s}. {end}"
