"""Candidate events: what a thread says about a scheduled thing, whatever the thing is.

Separate from the Yes/No lead pipeline and not wired into the app. It reads speech acts (book, ask, change,
cancel, condition, reply) plus a day or time, not activity names. It needs the owner's own replies to tell
tentative from confirmed: nothing is confirmed until the owner acknowledges it. Conflicting or ambiguous times
are withheld (start None). A review_needed event may still carry a single candidate time for the owner to check.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from .dateparse import MONTHS, RE_TIME, parse
from .detector import NOISE
from .timezones import NAMES as TZ_NAMES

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
    uid: str = ""
    sequence: Optional[int] = None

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


# ---------------------------------------------------------------------------
# Bounded deterministic structured lane (invented RFC 5545/5546-style VEVENT)
# ---------------------------------------------------------------------------
# Not wired into the social-invite pipeline or web demo. Supports only explicit
# valid fields (UID, DTSTART in UTC or a supported IANA TZID, METHOD REQUEST /
# CANCEL / REPLY, SEQUENCE, STATUS, ORGANIZER, ATTENDEE PARTSTAT). Does not
# claim full RFC 5545/5546 coverage or sender authentication, and never infers
# dates or confirmation from free text.

SUPPORTED_TZIDS = frozenset(TZ_NAMES.values()) | {"UTC"}
_SINGLE_PROPS = frozenset({"UID", "DTSTART", "SEQUENCE", "STATUS", "ORGANIZER", "SUMMARY"})
_SUPPORTED_METHODS = frozenset({"REQUEST", "CANCEL", "REPLY"})
_SUPPORTED_STATUSES = frozenset({"TENTATIVE", "CONFIRMED", "CANCELLED"})
MAX_INPUT_BYTES = 64 * 1024
MAX_LINES = 500
MAX_EVENTS_PER_TURN = 20
MAX_PROPS_PER_EVENT = 100
MAX_SEQUENCE_DIGITS = 9
_RE_IC_UTC = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$")
_RE_IC_LOCAL = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})$")
_RE_IC_DATE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


@dataclass
class StructuredTurn:
    text: str
    msg_id: str = ""
    who: str = ""
    mine: bool = False


@dataclass
class _ParsedVEvent:
    uid: str = ""
    method: str = ""
    status: str = ""
    sequence: Optional[int] = None
    who: str = ""
    start_utc: Optional[datetime] = None
    attendees: dict[str, str] = field(default_factory=dict)  # mailto lower -> PARTSTAT upper
    issue: Optional[str] = None
    raw_dtstart: str = ""


@dataclass
class _UIDState:
    event: Event
    sequence: int
    start_utc: Optional[datetime]
    cancelled: bool
    signature: tuple


def _unfold_ical_lines(text: str) -> list[str]:
    """Unfold RFC 5545-style continuation lines (leading single space or tab)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    for raw in normalized.split("\n"):
        if raw.startswith((" ", "\t")) and out:
            out[-1] += raw[1:]
        else:
            out.append(raw)
    return [line for line in out if line != ""]


def _split_ical_line(line: str) -> Optional[tuple[str, dict[str, str], str]]:
    """Split NAME;PARAM=VAL:VALUE respecting quoted parameter values."""
    in_quote = False
    colon = -1
    for i, ch in enumerate(line):
        if ch == '"':
            in_quote = not in_quote
        elif ch == ":" and not in_quote:
            colon = i
            break
    if colon < 0:
        return None
    left, value = line[:colon], line[colon + 1 :]
    if not left:
        return None
    parts: list[str] = []
    cur: list[str] = []
    in_quote = False
    for ch in left:
        if ch == '"':
            in_quote = not in_quote
            cur.append(ch)
        elif ch == ";" and not in_quote:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    name = parts[0].strip().upper()
    if not name:
        return None
    params: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1]
        params[k.strip().upper()] = v
    return name, params, value


def _strip_mailto(value: str) -> str:
    val = value.strip()
    if val.lower().startswith("mailto:"):
        return val[7:].strip()
    return val


def _parse_dtstart(params: dict[str, str], value: str) -> tuple[Optional[datetime], Optional[str]]:
    """Parse explicit DTSTART to aware UTC datetime, or return (None, reason)."""
    raw = value.strip()
    if not raw:
        return None, "missing DTSTART"
    val_type = params.get("VALUE", "").upper()
    if val_type == "DATE" or _RE_IC_DATE.match(raw):
        return None, "date-only DTSTART has no time"
    m_utc = _RE_IC_UTC.match(raw)
    if m_utc:
        if "TZID" in params:
            return None, "DTSTART cannot combine TZID and UTC Z suffix"
        y, mo, d, hh, mm, ss = map(int, m_utc.groups())
        try:
            return datetime(y, mo, d, hh, mm, ss, tzinfo=timezone.utc), None
        except ValueError:
            return None, "invalid DTSTART date or time"
    m_loc = _RE_IC_LOCAL.match(raw)
    if not m_loc:
        return None, "invalid DTSTART format"
    tzid = params.get("TZID", "").strip()
    if not tzid:
        return None, "floating DTSTART has no timezone"
    if tzid not in SUPPORTED_TZIDS:
        return None, f"unsupported TZID: {tzid}"
    zone = ZoneInfo(tzid)
    y, mo, d, hh, mm, ss = map(int, m_loc.groups())
    try:
        dt0 = datetime(y, mo, d, hh, mm, ss, tzinfo=zone, fold=0)
        dt1 = datetime(y, mo, d, hh, mm, ss, tzinfo=zone, fold=1)
    except ValueError:
        return None, "invalid DTSTART date or time"
    # Detect skipped (non-existent) spring-forward local time via UTC round-trip.
    if dt0.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != dt0.replace(tzinfo=None):
        return None, "non-existent DST time"
    # Detect repeated (ambiguous) fall-back local time via differing fold offsets.
    if dt0.utcoffset() != dt1.utcoffset():
        return None, "ambiguous DST time"
    return dt0.astimezone(timezone.utc), None


def _parse_vevent_blocks(text: str) -> tuple[list[_ParsedVEvent], Optional[str]]:
    """Extract VEVENT blocks only; ignore unrelated prose and VALARM subcomponents."""
    if len(text.encode("utf-8")) > MAX_INPUT_BYTES:
        return [], "input exceeds maximum size"
    lines = _unfold_ical_lines(text)
    if len(lines) > MAX_LINES:
        return [], "input exceeds maximum line count"
    parsed: list[_ParsedVEvent] = []
    cal_method = ""
    in_cal = False
    in_event = False
    ignore_depth = 0
    seen_single: set[str] = set()
    cur_props: list[tuple[str, dict[str, str], str]] = []
    cur_issue: Optional[str] = None

    def finalize_event(unclosed: bool = False) -> None:
        ev = _ParsedVEvent(method=cal_method, issue=cur_issue)
        if unclosed and not ev.issue:
            ev.issue = "unclosed VEVENT"
        dt_params: Optional[dict[str, str]] = None
        dt_value: Optional[str] = None
        for name, params, value in cur_props:
            if name == "UID":
                ev.uid = value.strip()
            elif name == "SEQUENCE":
                raw_seq = value.strip()
                if not re.fullmatch(r"\d+", raw_seq) or len(raw_seq) > MAX_SEQUENCE_DIGITS:
                    ev.issue = ev.issue or "invalid SEQUENCE"
                else:
                    ev.sequence = int(raw_seq)
            elif name == "STATUS":
                st = value.strip().upper()
                if st not in _SUPPORTED_STATUSES:
                    ev.issue = ev.issue or f"unsupported STATUS: {st}"
                ev.status = st
            elif name == "ORGANIZER":
                cn = params.get("CN", "").strip()
                ev.who = cn or _strip_mailto(value)
            elif name == "ATTENDEE":
                addr = _strip_mailto(value).lower()
                partstat = params.get("PARTSTAT", "").strip().upper()
                if addr:
                    prev = ev.attendees.get(addr)
                    if prev is not None and prev != partstat:
                        ev.issue = ev.issue or f"conflicting duplicate ATTENDEE PARTSTAT for {addr}"
                    else:
                        ev.attendees[addr] = partstat
            elif name == "DTSTART":
                dt_params, dt_value = params, value
                ev.raw_dtstart = value.strip()
            elif name == "RRULE":
                ev.issue = ev.issue or "recurring events (RRULE) not supported"
        if cal_method and cal_method not in _SUPPORTED_METHODS:
            ev.issue = ev.issue or f"unsupported METHOD: {cal_method}"
        if not ev.uid:
            ev.issue = ev.issue or "missing UID"
        is_cancel = ev.method == "CANCEL" or ev.status == "CANCELLED"
        is_reply = ev.method == "REPLY"
        if dt_value is not None:
            dt_utc, dt_err = _parse_dtstart(dt_params or {}, dt_value)
            if dt_err:
                ev.issue = ev.issue or dt_err
            else:
                ev.start_utc = dt_utc
        elif not is_cancel and not is_reply:
            ev.issue = ev.issue or "missing DTSTART"
        parsed.append(ev)

    for line in lines:
        item = _split_ical_line(line)
        if item is None:
            continue
        name, params, value = item
        val_up = value.strip().upper()
        if name == "BEGIN":
            if val_up == "VCALENDAR" and not in_cal:
                in_cal = True
                cal_method = ""
            elif val_up == "VEVENT" and not in_event:
                in_event = True
                ignore_depth = 0
                seen_single = set()
                cur_props = []
                cur_issue = None
            elif in_event:
                ignore_depth += 1
            continue
        if name == "END":
            if val_up == "VEVENT" and in_event and ignore_depth == 0:
                finalize_event(unclosed=False)
                in_event = False
                cur_props = []
                if len(parsed) >= MAX_EVENTS_PER_TURN:
                    return parsed, "input exceeds maximum VEVENT count"
            elif in_event and ignore_depth > 0:
                ignore_depth -= 1
            elif val_up == "VCALENDAR" and in_cal:
                if in_event:
                    finalize_event(unclosed=True)
                    in_event = False
                    cur_props = []
                    if len(parsed) >= MAX_EVENTS_PER_TURN:
                        return parsed, "input exceeds maximum VEVENT count"
                in_cal = False
                cal_method = ""
            continue
        if in_cal and not in_event and name == "METHOD":
            cal_method = val_up
        elif in_event and ignore_depth == 0:
            if name in _SINGLE_PROPS:
                if name in seen_single:
                    cur_issue = cur_issue or f"duplicate {name} property"
                else:
                    seen_single.add(name)
            if len(cur_props) >= MAX_PROPS_PER_EVENT:
                cur_issue = cur_issue or "VEVENT exceeds maximum property count"
            else:
                cur_props.append((name, params, value))

    if in_event:
        finalize_event(unclosed=True)
    return parsed, None


def _utc_to_day_hour(dt_utc: Optional[datetime], tz: ZoneInfo) -> tuple[Optional[date], Optional[float]]:
    if dt_utc is None:
        return None, None
    local = dt_utc.astimezone(tz)
    return local.date(), local.hour + local.minute / 60 + local.second / 3600


def structured_events(
    turns: list[StructuredTurn],
    tz_name: str = "America/Toronto",
    owner_email: Optional[str] = None,
) -> list[Event]:
    """Parse bounded RFC 5545-style VEVENT turns into conservative Event states.

    Rules:
    - Free text outside VEVENT blocks produces no events and cannot confirm anything.
    - Inbound METHOD:REQUEST (or unmethoded VEVENT) is never assumed accepted by the owner,
      even if the payload claims STATUS:CONFIRMED or ATTENDEE;PARTSTAT=ACCEPTED.
    - Confirmed requires an explicit owner reply (mine=True with matching owner_email
      PARTSTAT=ACCEPTED) on an unambiguous, valid, non-cancelled event.
    - Same UID with higher SEQUENCE supersedes; lower SEQUENCE is ignored as stale.
    - Same UID and SEQUENCE with identical payload is idempotent; conflicting payload
      moves to review_needed with time withheld.
    """
    tz = ZoneInfo(tz_name)
    owner_key = owner_email.strip().lower() if owner_email else None
    events: list[Event] = []
    by_uid: dict[str, _UIDState] = {}

    for t in turns:
        parsed_events, limit_err = _parse_vevent_blocks(t.text)
        if limit_err:
            events.append(
                Event(
                    thread="",
                    who=t.who,
                    state=REVIEW,
                    action="create",
                    day=None,
                    hour=None,
                    reason=limit_err,
                    evidence=[t.msg_id] if t.msg_id else [],
                )
            )
            continue
        for ve in parsed_events:
            seq = ve.sequence if ve.sequence is not None else 0
            is_cancel = ve.method == "CANCEL" or ve.status == "CANCELLED"
            is_reply = ve.method == "REPLY"
            owner_partstat = ve.attendees.get(owner_key) if owner_key else None
            who = ve.who or t.who
            day, hour = (None, None) if ve.issue else _utc_to_day_hour(ve.start_utc, tz)
            sig = (ve.method, ve.status, ve.start_utc, ve.issue, t.mine, owner_partstat if is_reply else None)

            if not ve.uid:
                ev = Event(
                    thread="",
                    who=who,
                    state=REVIEW,
                    action="cancel" if is_cancel else "create",
                    day=None,
                    hour=None,
                    reason=ve.issue or "missing UID",
                    evidence=[t.msg_id] if t.msg_id else [],
                    uid="",
                    sequence=ve.sequence,
                )
                events.append(ev)
                continue

            existing = by_uid.get(ve.uid)

            # Bounded RFC 5546 §3.2.3 METHOD:REPLY handling.
            # Only trusted synthetic mine=True + matching owner_email ATTENDEE may confirm.
            # Inbound REPLY or METHOD:REQUEST claiming PARTSTAT is never treated as approval.
            if is_reply:
                if existing is not None and seq < existing.sequence:
                    continue
                if not t.mine or not owner_key or not owner_partstat:
                    reason = (
                        ve.issue
                        or ("inbound REPLY is not trusted as owner approval" if not t.mine
                            else "REPLY missing matching owner ATTENDEE PARTSTAT")
                    )
                    if existing is None:
                        events.append(
                            Event(
                                thread=ve.uid,
                                who=who,
                                state=REVIEW,
                                action="create",
                                day=None,
                                hour=None,
                                reason=reason,
                                evidence=[t.msg_id] if t.msg_id else [],
                                acknowledged=False,
                                uid=ve.uid,
                                sequence=ve.sequence,
                            )
                        )
                    else:
                        ev = existing.event
                        if t.msg_id and t.msg_id not in ev.evidence:
                            ev.evidence.append(t.msg_id)
                        ev.state, ev.day, ev.hour, ev.acknowledged, ev.reason = REVIEW, None, None, False, reason
                    continue
                if existing is None:
                    events.append(
                        Event(
                            thread=ve.uid,
                            who=who,
                            state=REVIEW,
                            action="create",
                            day=None,
                            hour=None,
                            reason=ve.issue or "owner reply without prior invite UID",
                            evidence=[t.msg_id] if t.msg_id else [],
                            acknowledged=False,
                            uid=ve.uid,
                            sequence=ve.sequence,
                        )
                    )
                    continue
                ev = existing.event
                if t.msg_id and t.msg_id not in ev.evidence:
                    ev.evidence.append(t.msg_id)
                if seq > existing.sequence:
                    ev.state, ev.day, ev.hour, ev.acknowledged, ev.reason = (
                        REVIEW, None, None, False, "reply SEQUENCE ahead of known invite"
                    )
                    continue
                if ve.issue:
                    ev.state, ev.day, ev.hour, ev.acknowledged, ev.reason = REVIEW, None, None, False, ve.issue
                elif owner_partstat == "ACCEPTED":
                    if existing.cancelled or is_cancel:
                        ev.state, ev.acknowledged, ev.reason = CANCELLED, False, "event already cancelled"
                    elif existing.start_utc is None or ev.state == REVIEW:
                        ev.state, ev.acknowledged, ev.reason = REVIEW, False, "cannot confirm unresolved invite"
                    elif ve.start_utc is not None and ve.start_utc != existing.start_utc:
                        ev.state, ev.day, ev.hour, ev.acknowledged, ev.reason = (
                            REVIEW, None, None, False, "reply time conflicts with invite"
                        )
                    else:
                        ev.state, ev.acknowledged, ev.reason = CONFIRMED, True, "owner accepted"
                elif owner_partstat == "DECLINED":
                    ev.state, ev.acknowledged, ev.reason = REVIEW, False, "owner declined"
                elif owner_partstat == "TENTATIVE":
                    ev.state, ev.acknowledged, ev.reason = TENTATIVE, False, "owner replied tentative"
                elif owner_partstat == "NEEDS-ACTION":
                    ev.state, ev.acknowledged, ev.reason = TENTATIVE, False, "owner needs action"
                else:
                    ev.state, ev.acknowledged, ev.reason = REVIEW, False, f"unsupported ATTENDEE PARTSTAT: {owner_partstat}"
                continue

            if existing is not None:
                if seq < existing.sequence:
                    # Stale sequence: ignore completely.
                    continue
                ev = existing.event
                if seq == existing.sequence:
                    if sig == existing.signature:
                        # Exact idempotent duplicate.
                        if t.msg_id and t.msg_id not in ev.evidence:
                            ev.evidence.append(t.msg_id)
                        continue
                    # Conflicting duplicate at identical UID + SEQUENCE.
                    if t.msg_id and t.msg_id not in ev.evidence:
                        ev.evidence.append(t.msg_id)
                    ev.state = REVIEW
                    ev.day = None
                    ev.hour = None
                    ev.acknowledged = False
                    ev.reason = "conflicting duplicate UID with same SEQUENCE"
                    existing.start_utc = None
                    continue

                # Higher SEQUENCE supersedes prior event for this UID.
                if t.msg_id and t.msg_id not in ev.evidence:
                    ev.evidence.append(t.msg_id)
                ev.who = who or ev.who
                ev.sequence = ve.sequence
                ev.acknowledged = False
                if ve.issue:
                    ev.state = REVIEW
                    ev.action = "cancel" if is_cancel else "reschedule"
                    ev.day, ev.hour = None, None
                    ev.reason = ve.issue
                    existing.sequence, existing.start_utc, existing.cancelled, existing.signature = (
                        seq, None, is_cancel, sig
                    )
                elif is_cancel:
                    ev.state = CANCELLED
                    ev.action = "cancel"
                    ev.reason = "cancelled by UID"
                    if day is not None:
                        ev.day, ev.hour = day, hour
                    existing.sequence, existing.start_utc, existing.cancelled, existing.signature = (
                        seq, ve.start_utc, True, sig
                    )
                else:
                    ev.state = TENTATIVE
                    ev.action = "reschedule" if ve.start_utc != existing.start_utc else ev.action
                    ev.day, ev.hour = day, hour
                    ev.reason = "updated by UID; owner has not accepted"
                    existing.sequence, existing.start_utc, existing.cancelled, existing.signature = (
                        seq, ve.start_utc, False, sig
                    )
                continue

            # New UID.
            if ve.issue:
                state, action, reason = REVIEW, ("cancel" if is_cancel else "create"), ve.issue
            elif is_cancel:
                state, action, reason = CANCELLED, "cancel", "cancelled by UID"
            else:
                state, action, reason = TENTATIVE, "create", "inbound invite; owner has not accepted"
            ev = Event(
                thread=ve.uid,
                who=who,
                state=state,
                action=action,
                day=day,
                hour=hour,
                reason=reason,
                evidence=[t.msg_id] if t.msg_id else [],
                acknowledged=False,
                uid=ve.uid,
                sequence=ve.sequence,
            )
            events.append(ev)
            by_uid[ve.uid] = _UIDState(ev, seq, None if ve.issue else ve.start_utc, is_cancel and not ve.issue, sig)

    return events
