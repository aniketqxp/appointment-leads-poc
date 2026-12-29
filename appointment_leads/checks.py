"""Calendar checks that decide the one bit of context folded into a question.

Only confirmed calendar events count. At most one note is returned, by priority:
rushing > right after > busy day > before (services only).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Sequence

from .context import Context


@dataclass
class Note:
    kind: str          # rushing | right_after | busy_day | before
    text: str
    still: bool        # ends the question with "Still go?"


def _hours(dt: datetime) -> float:
    return dt.hour + dt.minute / 60


def check(ctx: Context, start: Optional[datetime], end: Optional[datetime], place: Optional[str],
          service: bool, ignore: Optional[str] = None,
          others: Sequence[tuple[str, datetime, datetime]] = ()) -> Optional[Note]:
    """`others` are (label, start, end) of plans still waiting on the owner (open leads)."""
    if start is None or end is None:
        return None
    p = ctx.prefs
    day = [e for e in ctx.events_on(start.date()) if e.id != ignore]
    clash = [(e.short, e.start, e.end) for e in day] + list(others)
    hit = next((name for name, s, e in sorted(clash, key=lambda x: x[1]) if s < end and start < e), None)
    if hit:                                   # a real interval overlap beats every softer note
        return Note("overlap", f", but it overlaps {hit}", True)
    prev = [e for e in day if e.end <= start]
    if prev:
        e = prev[-1]
        gap = (start - e.end).total_seconds() / 60
        travel = ctx.travel_min(e.place, place)
        if gap <= p["rush_window_min"] and travel is not None and travel > gap:
            return Note("rushing", f", but you'd be rushing over from {e.short}", True)
        if gap <= p["right_after_gap_min"]:
            return Note("right_after", f", right after {e.short}", False)
    if len(day) >= p["busy_day_threshold"]:
        names = [e.short for e in day]
        listed = " and ".join(names) if len(names) == 2 else ", ".join(names[:-1]) + " and " + names[-1]
        return Note("busy_day", f". You already have {listed} that day", True)
    if service:
        nxt = [e for e in day if e.start >= end and e.start - end <= timedelta(minutes=p["before_window_min"])]
        if nxt:
            return Note("before", f", before {nxt[0].short}", False)
    return None
