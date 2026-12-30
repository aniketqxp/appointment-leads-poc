"""Which time zone, if any, a message states its clock time in.

Supported names map to IANA zones, so DST follows the date. Anything else that reads as a zone is
reported as a problem, so the caller leaves the time unresolved instead of assuming the recipient's.
"""
from __future__ import annotations

import re
from typing import Optional
from zoneinfo import ZoneInfo

NAMES = {
    "pacific": "America/Los_Angeles", "vancouver": "America/Vancouver", "seattle": "America/Los_Angeles",
    "los angeles": "America/Los_Angeles", "san francisco": "America/Los_Angeles",
    "mountain": "America/Denver", "denver": "America/Denver",
    "central": "America/Chicago", "chicago": "America/Chicago",
    "eastern": "America/Toronto", "toronto": "America/Toronto", "montreal": "America/Toronto", "new york": "America/New_York",
    "london": "Europe/London", "uk": "Europe/London",
}
# abbreviation -> (zone, UTC offset it claims; None = generic, follows DST)
ABBREV = {
    "PT": ("America/Los_Angeles", None), "PST": ("America/Los_Angeles", -8), "PDT": ("America/Los_Angeles", -7),
    "MT": ("America/Denver", None), "MST": ("America/Denver", -7), "MDT": ("America/Denver", -6),
    "CT": ("America/Chicago", None), "CST": ("America/Chicago", -6), "CDT": ("America/Chicago", -5),
    "ET": ("America/Toronto", None), "EST": ("America/Toronto", -5), "EDT": ("America/Toronto", -4),
    "UTC": ("UTC", 0), "GMT": ("UTC", 0), "BST": ("Europe/London", 1),
}
UNSUPPORTED_ABBREV = ("IST", "CET", "CEST", "JST", "AEST", "AEDT", "HKT", "SGT", "KST", "AKST", "HST", "AST", "ADT")
OTHER_PLACES = ("tokyo", "paris", "berlin", "dubai", "delhi", "mumbai", "sydney", "singapore", "hong kong", "india", "european")
# "<word> time" right after a clock time that is not a zone
NOT_ZONES = {"this", "that", "next", "same", "any", "some", "a", "the", "one", "each", "every", "dinner", "lunch",
             "show", "game", "start", "your", "local"}

_all = list(ABBREV) + list(UNSUPPORTED_ABBREV)
_abbr = "|".join(_all)
# Two letters are too ambiguous on their own ("PT session", "CT scan"): they count only right after a clock time.
RE_ABBR = re.compile(r"\b(" + "|".join(x for x in _all if len(x) > 2) + r")\b(?:\s*[+-]\s*\d{1,2}(?::\d{2})?)?")
RE_ABBR_AFTER_TIME = re.compile(r"(?:\d(?::\d{2})?\s*(?:am|pm)|\d:\d{2}|(?:\bat|@)\s*\d{1,2})\s*\(?(" + _abbr + r")\b", re.I)
RE_ALSO = re.compile(r"(?:\bor|/)\s*(" + _abbr + r")\b")
_names = "|".join(sorted(list(NAMES) + list(OTHER_PLACES), key=len, reverse=True))
RE_NAMED = re.compile(r"\b(" + _names + r")\s+time\b", re.I)
# a place right after a clock time and ending the clause: "3pm Pacific?", "9:00 Tokyo."
RE_BARE = re.compile(r"(?:\d(?::\d{2})?\s*(?:am|pm)|\d:\d{2}|(?:\bat|@)\s*\d{1,2})\s*\(?(" + _names + r")(?=\s*(?:[?.!,;)]|$))", re.I)
RE_ANY_AFTER_TIME = re.compile(r"(?:\d\s*(?:am|pm)|\d:\d{2}|\b(?:at|around)\s+\d{1,2})\s+([a-z]+)\s+time\b", re.I)
# "3pm in Tokyo": could be their clock or just a venue, so neither is assumed
RE_PLACE = re.compile(r"(?:\d(?::\d{2})?\s*(?:am|pm)|\d:\d{2}|(?:\bat|@)\s*\d{1,2})\s+in\s+(" + "|".join(OTHER_PLACES + ("london",)) + r")\b(?!\s+time)", re.I)


def stated_zone(text: str) -> tuple[Optional[ZoneInfo], Optional[int], Optional[str]]:
    """(zone, claimed UTC offset, problem). All None means no zone was stated."""
    found: set[tuple[str, Optional[int]]] = set()
    problem = None
    if re.search(r"\b(?:UTC|GMT)\s*[+-]\s*\d", text, re.I):
        return None, None, "numeric UTC offsets are not supported"
    abbrs = [m.group(1) for m in RE_ABBR.finditer(text)] + [m.group(1).upper() for m in RE_ABBR_AFTER_TIME.finditer(text)]
    abbrs += RE_ALSO.findall(text) if abbrs else []   # "3pm PT or ET", "3pm PT / ET"
    for a in abbrs:
        if a in ABBREV:
            found.add(ABBREV[a])
        else:
            problem = f"unsupported time zone {a}"
    for m in list(RE_NAMED.finditer(text)) + list(RE_BARE.finditer(text)):
        name = m.group(1).lower()
        if name in NAMES:
            found.add((NAMES[name], None))
        else:
            problem = f"unsupported time zone '{name} time'"
    if re.search(r"\b(?:my|our|their) time\b", text, re.I):
        problem = "sender's own time zone is unknown"
    for m in RE_ANY_AFTER_TIME.finditer(text):
        w = m.group(1).lower()
        if w not in NOT_ZONES and w not in NAMES and w not in ("my", "our", "their") and not found:
            problem = problem or f"unsupported time zone '{w} time'"
    m = RE_PLACE.search(text)
    if m and not found:
        problem = problem or f"'in {m.group(1).lower()}' does not say whose clock the time is on"
    if problem:
        return None, None, problem
    if len(found) > 1:
        return None, None, "more than one time zone stated"
    if not found:
        return None, None, None
    zone, offset = found.pop()
    return ZoneInfo(zone), offset, None
