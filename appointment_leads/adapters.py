"""Source adapters: real payload shapes -> common Message schema.

Each adapter takes the parsed JSON of one raw file (shape as delivered by that
source's API, webhook or export) and yields Message objects. Outgoing messages
(sent by the owner) are dropped here.
"""
from __future__ import annotations

import base64
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
from typing import Callable, Iterable
from zoneinfo import ZoneInfo

from .schema import Message

TZ = ZoneInfo("America/Toronto")
APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)


def iso_local(dt: datetime) -> str:
    return dt.astimezone(TZ).isoformat()


def parse_iso(ts: str) -> datetime:
    """datetime.fromisoformat on Python 3.10 rejects a trailing 'Z'; accept it as UTC."""
    return datetime.fromisoformat(ts[:-1] + "+00:00" if ts.endswith(("Z", "z")) else ts)


def strip_html(s: str) -> str:
    # Outlook puts the quoted original after <hr>, or inside divRplyFwdMsg / a blockquote
    s = re.sub(r"(?is)<hr.*|<div[^>]*id=[\"']?divRplyFwdMsg.*|<blockquote.*", "", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return "\n".join(" ".join(line.split()) for line in s.splitlines() if line.strip())


def _reply_header(lines: list[str], i: int) -> bool:
    """'On <date> <name> wrote:' (clients wrap it over up to 3 lines) or a 'From:/Sent:' forward header."""
    first = lines[i].strip()
    if first.startswith("On "):
        return bool(re.match(r"^On .+ wrote:$", " ".join(x.strip() for x in lines[i:i + 3]).split("wrote:")[0] + "wrote:"))             and "wrote:" in " ".join(x.strip() for x in lines[i:i + 3])
    return bool(re.match(r"^From:\s*\S", first) and i + 1 < len(lines) and re.match(r"^(Sent|Date):", lines[i + 1].strip()))


FORWARD = re.compile(r"^(-{2,}\s*Forwarded message\s*-{2,}|Begin forwarded message:)$", re.I)
# the sender's own words asking the owner to join what they forwarded
JOIN_INVITE = re.compile(r"\b(want to (come|go|join)|wanna (come|go|join)|come with me|join (me|us)|go with me|"
                         r"(are )?you in\?|interested in (coming|going|joining))", re.I)


def strip_quoted(text: str) -> str:
    """Drop quoted history. A forwarded block is kept (without its headers) only if the sender invites
    the owner to it in their own words above it; reply history is never kept."""
    lines = text.splitlines()
    mark = next((i for i, x in enumerate(lines) if FORWARD.match(x.strip())), None)
    if mark is None:
        return _unquoted(lines)
    own = _unquoted(lines[:mark])
    if not JOIN_INVITE.search(own):
        return own
    body = lines[mark + 1:]
    while body and not body[0].strip():
        body = body[1:]
    if body and re.match(r"^(From|Date|Sent|Subject|To|Cc):", body[0].strip()):   # header block ends at a blank line
        body = body[next((i for i, x in enumerate(body) if not x.strip()), len(body)):]
    body = body[:next((i for i, x in enumerate(body) if FORWARD.match(x.strip())), len(body))]
    return (own + "\n" + _unquoted(body)).strip()


def _unquoted(lines: list[str]) -> str:
    out = []
    for i, line in enumerate(lines):
        if _reply_header(lines, i) or line.startswith("-----Original"):
            break
        if line.startswith(">"):
            continue
        out.append(line)
    return "\n".join(out).strip()


def b64url_decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8")


# ---------------------------------------------------------------- Gmail
def gmail(payload: list[dict], ctx: dict | None = None) -> Iterable[Message]:
    for m in payload:
        if {"DRAFT", "SENT"} & set(m.get("labelIds", [])):   # the owner's own unsent or sent mail, not inbound
            continue
        headers = {h["name"].lower(): h["value"] for h in m["payload"]["headers"]}
        name, addr = parseaddr(headers.get("from", ""))

        def find_plain(part):
            if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                return b64url_decode(part["body"]["data"])
            for p in part.get("parts", []) or []:
                r = find_plain(p)
                if r:
                    return r
            return None

        body = find_plain(m["payload"]) or m.get("snippet", "")
        received = datetime.fromtimestamp(int(m["internalDate"]) / 1000, tz=timezone.utc)
        yield Message("gmail", m["id"], m["threadId"], name or addr, addr.lower(), iso_local(received),
                      strip_quoted(body), subject=headers.get("subject"),
                      meta={"labels": m.get("labelIds", []), "list_unsubscribe": "list-unsubscribe" in headers})


# ---------------------------------------------------------------- Outlook / Microsoft Graph
def outlook(payload: dict, ctx: dict | None = None) -> Iterable[Message]:
    for m in payload["value"]:
        body = m["body"]["content"]
        text = strip_html(body) if m["body"]["contentType"] == "html" else body
        sender = m["from"]["emailAddress"]
        received = parse_iso(m["receivedDateTime"])
        yield Message("outlook", m["id"], m["conversationId"], sender.get("name") or sender["address"],
                      sender["address"].lower(), iso_local(received), strip_quoted(text), subject=m.get("subject"),
                      meta={"inference": m.get("inferenceClassification")})


# ---------------------------------------------------------------- Meta webhooks (Instagram + Messenger)
def _meta_messaging(payload: list[dict], source: str, expected_object: str, ctx: dict | None) -> Iterable[Message]:
    profiles = (ctx or {}).get("profiles", {}).get(source, {})
    for delivery in payload:
        if delivery.get("object") != expected_object:
            continue
        for entry in delivery["entry"]:
            for ev in entry.get("messaging", []):
                msg = ev.get("message")
                if not msg or msg.get("is_echo") or "text" not in msg:
                    continue
                sid = ev["sender"]["id"]
                prof = profiles.get(sid, {})
                name = prof.get("name") or " ".join(x for x in (prof.get("first_name"), prof.get("last_name")) if x) or sid
                ts = datetime.fromtimestamp(ev["timestamp"] / 1000, tz=timezone.utc)
                yield Message(source, msg["mid"], f"{source}:{sid}", name, sid, iso_local(ts), msg["text"],
                              meta={"username": prof.get("username")})


def instagram(payload, ctx=None):
    return _meta_messaging(payload, "instagram", "instagram", ctx)


def messenger(payload, ctx=None):
    return _meta_messaging(payload, "messenger", "page", ctx)


# ---------------------------------------------------------------- WhatsApp Cloud API
def whatsapp(payload: list[dict], ctx: dict | None = None) -> Iterable[Message]:
    for delivery in payload:
        if delivery.get("object") != "whatsapp_business_account":
            continue
        for entry in delivery["entry"]:
            for change in entry["changes"]:
                v = change["value"]
                names = {c["wa_id"]: c["profile"]["name"] for c in v.get("contacts", [])}
                for m in v.get("messages", []):
                    if m.get("type") != "text":
                        continue
                    ts = datetime.fromtimestamp(int(m["timestamp"]), tz=timezone.utc)
                    phone = "+" + m["from"]
                    yield Message("whatsapp", m["id"], f"whatsapp:{m['from']}", names.get(m["from"], phone), phone,
                                  iso_local(ts), m["text"]["body"])


# ---------------------------------------------------------------- Discord
def discord(payload: list[dict], ctx: dict | None = None) -> Iterable[Message]:
    for m in payload:
        a = m["author"]
        ts = parse_iso(m["timestamp"])
        yield Message("discord", m["id"], m["channel_id"], a.get("global_name") or a["username"], a["id"],
                      iso_local(ts), m["content"], is_group="guild_id" in m,
                      meta={"bot": bool(a.get("bot")), "guild_id": m.get("guild_id"), "username": a["username"]})


# ---------------------------------------------------------------- iMessage (chat.db rows)
def imessage(payload: list[dict], ctx: dict | None = None) -> Iterable[Message]:
    """Rows from: SELECT m.ROWID, m.guid, m.text, m.handle_id, h.id, m.service, m.date, m.date_read,
    m.is_from_me, m.is_read, m.cache_roomnames, c.chat_identifier FROM message m
    LEFT JOIN handle h ON h.ROWID = m.handle_id
    LEFT JOIN chat_message_join cmj ON cmj.message_id = m.ROWID LEFT JOIN chat c ON c.ROWID = cmj.chat_id"""
    book = (ctx or {}).get("address_book", {})
    for r in payload:
        if r["is_from_me"] or not r.get("text"):
            continue
        ts = APPLE_EPOCH + timedelta(microseconds=r["date"] // 1000)  # Apple epoch, nanoseconds
        handle = r["id"].lower() if "@" in r["id"] else r["id"]
        yield Message("imessage", r["guid"], r.get("chat_identifier") or handle, book.get(handle, handle), handle,
                      iso_local(ts), r["text"], is_group=bool(r.get("cache_roomnames")), meta={"service": r["service"]})


ADAPTERS: dict[str, Callable] = {
    "gmail": gmail, "outlook": outlook, "instagram": instagram, "messenger": messenger,
    "whatsapp": whatsapp, "discord": discord, "imessage": imessage,
}


def source_for_file(filename: str) -> str | None:
    base = os.path.basename(filename).lower()
    for name in ADAPTERS:
        if base.startswith(name):
            return name
    return None


def load_raw_dir(raw_dir: str, ctx: dict | None = None) -> list[Message]:
    """Load every recognised file in raw_dir. Returns messages sorted by instant."""
    msgs: list[Message] = []
    for fn in sorted(os.listdir(raw_dir)):
        src = source_for_file(fn)
        if not src or not fn.endswith(".json"):
            continue
        with open(os.path.join(raw_dir, fn), encoding="utf-8") as f:
            msgs.extend(ADAPTERS[src](json.load(f), ctx))
    msgs.sort(key=lambda m: datetime.fromisoformat(m.received_at))   # by instant: offsets differ across a DST change
    return msgs
