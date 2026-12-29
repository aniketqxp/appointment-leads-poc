"""18 authored synthetic challenge cases for the untouched pipeline.

These are authored by the project team to probe known-risky areas (DST offsets and ordering,
real overlaps, simultaneous plans and cancellation, quoted/draft/unknown-contact text, adapter
edge cases). They are NOT an independent generalization test: the expectations encode what the
author thinks the right answer is, including a few new note kinds (e.g. "overlap") the detector
does not produce yet. Expected values are the *intended* behaviour, so some cases fail on the
current detector by design; challenge/baseline.json records exactly how.

Expected shape per case:
  messages: list of {"label": str, "has_lead": bool}   (None = skip check)
  leads:    list of {"who","start","end","status","note", "title"} (subset of keys is checked)
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone

NADIA = ("whatsapp", "16475550123", "Nadia Ferreira")
JUNO_ID = "910000000000000015"


def ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp() * 1000)


def wa(n: str, wa_id: str, iso: str, body: str, name: str | None = None) -> dict:
    val = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "1"},
           "contacts": [{"profile": {"name": name or wa_id}, "wa_id": wa_id}],
           "messages": [{"from": wa_id, "id": f"wamid.{n}", "timestamp": str(ms(iso) // 1000), "type": "text",
                         "text": {"body": body}}]}
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": val}]}]}


def gmail(n: str, iso: str, sender: str, body: str, labels=("INBOX",), thread: str | None = None) -> dict:
    data = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    return {"id": n, "threadId": thread or n, "labelIds": list(labels), "snippet": body[:40], "internalDate": str(ms(iso)),
            "payload": {"mimeType": "multipart/alternative", "headers": [{"name": "From", "value": sender}, {"name": "Subject", "value": "hi"}],
                        "parts": [{"mimeType": "text/plain", "body": {"data": data}}]}}


def outlook(n: str, iso_z: str, name: str, addr: str, html: str) -> dict:
    return {"value": [{"id": n, "receivedDateTime": iso_z, "conversationId": "c" + n, "subject": "re",
                       "body": {"contentType": "html", "content": html},
                       "from": {"emailAddress": {"name": name, "address": addr}}}]}


def discord(n: str, ts: str, content: str, bot: bool = False) -> dict:
    a = {"id": JUNO_ID, "username": "junop", "global_name": "Juno Park"}
    if bot:
        a["bot"] = True
    return {"id": n, "channel_id": "1100000000000000203", "author": a, "content": content, "timestamp": ts}


def imsg(guid: str, handle: str, apple_ns: int, text, from_me: int = 0) -> dict:
    return {"ROWID": 1, "guid": guid, "text": text, "handle_id": 1, "id": handle, "service": "iMessage", "date": apple_ns,
            "date_read": 0, "is_from_me": from_me, "is_read": 1, "cache_roomnames": None, "chat_identifier": handle}


def apple_ns(iso: str) -> int:
    return (ms(iso) - ms("2001-01-01T00:00:00+00:00")) * 1_000_000


def N(iso, body, n):  # Nadia, a known WhatsApp contact
    return wa(n, "16475550123", iso, body, "Nadia Ferreira")


# raw: {file_stem: payload}; "now" overrides preferences.json "now"
CASES = [
    {"id": "C01", "area": "dst_offset", "note": "Fall-back Sunday 2026-11-01 is EST (-05:00)",
     "raw": {"whatsapp_c01": [N("2026-10-30T18:00:00-04:00", "drinks sunday at 3pm?", "c01")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}],
                "leads": [{"start": "2026-11-01T15:00:00-05:00", "end": "2026-11-01T16:30:00-05:00", "status": "open"}]}},
    {"id": "C02", "area": "dst_offset", "note": "Spring-forward Sunday 2027-03-14 is EDT (-04:00)", "now": "2027-03-12T12:00:00-05:00",
     "raw": {"whatsapp_c02": [N("2027-03-12T18:00:00-05:00", "drinks sunday at 3pm?", "c02")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}],
                "leads": [{"start": "2027-03-14T15:00:00-04:00", "end": "2027-03-14T16:30:00-04:00", "status": "open"}]}},
    {"id": "C03", "area": "dst_order", "note": "Ask at 01:30 EDT, cancel at 01:10 EST (40 min later); order by instant, not by string",
     "now": "2026-11-01T00:30:00-04:00",
     "raw": {"whatsapp_c03": [N("2026-11-01T01:30:00-04:00", "drinks tonight at 9?", "c03a"),
                              N("2026-11-01T01:10:00-05:00", "so sorry, raincheck on drinks", "c03b")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}, {"label": "cancellation", "has_lead": True}],
                "leads": [{"status": "cancelled"}]}},
    {"id": "C04", "area": "overlap", "note": "Drinks 7:30-9:00 PM Mon starts inside Spin class 7-8 PM",
     "raw": {"whatsapp_c04": [N("2026-10-26T16:10:00-04:00", "drinks tonight at 7:30?", "c04")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}], "leads": [{"start": "2026-10-26T19:30:00-04:00", "note": "overlap"}]}},
    {"id": "C05", "area": "overlap", "note": "Climbing 6:30-8:30 PM Mon runs into Spin class at 7 PM",
     "raw": {"whatsapp_c05": [N("2026-10-26T12:00:00-04:00", "climb tonight at 6:30?", "c05")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}], "leads": [{"start": "2026-10-26T18:30:00-04:00", "note": "overlap"}]}},
    {"id": "C06", "area": "simultaneous", "note": "Two different people ask for Wed 7 PM; both stay open, the later one flags the clash",
     "raw": {"whatsapp_c06": [N("2026-10-26T12:00:00-04:00", "drinks wednesday at 7pm?", "c06a")],
             "discord_c06": [discord("c06b", "2026-10-26T16:05:00+00:00", "trivia wed at 7pm?")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}, {"label": "new_request", "has_lead": True}],
                "leads": [{"start": "2026-10-28T19:00:00-04:00", "note": None}, {"start": "2026-10-28T19:00:00-04:00", "note": "overlap"}]}},
    {"id": "C07", "area": "simultaneous", "note": "Same person, same thread, two different plans: two leads, neither overwritten",
     "raw": {"whatsapp_c07": [N("2026-10-26T12:00:00-04:00", "drinks wednesday at 8pm?", "c07a"),
                              N("2026-10-26T12:30:00-04:00", "or dinner thursday at 7?", "c07b")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}, {"label": "new_request", "has_lead": True}],
                "leads": [{"title": "Drinks with Nadia", "status": "open"}, {"title": "Dinner with Nadia", "status": "open"}]}},
    {"id": "C08", "area": "cancellation", "note": "Cancellation wording with no open plan is not a lead and must not crash",
     "raw": {"whatsapp_c08": [N("2026-10-26T12:00:00-04:00", "so sorry, can't make it", "c08")]},
     "expect": {"messages": [{"label": "not_a_lead", "has_lead": False}], "leads": []}},
    {"id": "C09", "area": "cancellation", "note": "Plan, cancel, then a fresh plan in the same thread: old one stays cancelled, new one open",
     "raw": {"whatsapp_c09": [N("2026-10-26T12:00:00-04:00", "drinks wednesday at 8pm?", "c09a"),
                              N("2026-10-26T12:10:00-04:00", "so sorry, raincheck", "c09b"),
                              N("2026-10-26T12:20:00-04:00", "how about drinks friday at 8pm?", "c09c")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}, {"label": "cancellation", "has_lead": True}, {"label": "new_request", "has_lead": True}],
                "leads": [{"start": "2026-10-28T20:00:00-04:00", "status": "cancelled"}, {"start": "2026-10-30T20:00:00-04:00", "status": "open"}]}},
    {"id": "C10", "area": "quote", "note": "Reply that only quotes the earlier ask above an 'On ... wrote:' line wrapped across two lines",
     "raw": {"gmail_c10": [gmail("c10", "2026-10-26T15:00:00-04:00", "Harriet Quill <harriet.quill@example.com>",
                                 "Thanks, noted!\n\nOn Mon, Oct 26, 2026 at 9:00 AM Harriet Quill\n<harriet.quill@example.com> wrote:\nWant to grab dinner Wednesday at 7:30 at Khao Thai?")]},
     "expect": {"messages": [{"label": "not_a_lead", "has_lead": False}], "leads": []}},
    {"id": "C11", "area": "quote", "note": "'>' quoted lines are stripped; only 'ok sounds good' remains",
     "raw": {"gmail_c11": [gmail("c11", "2026-10-26T15:00:00-04:00", "Harriet Quill <harriet.quill@example.com>",
                                 "ok sounds good\n> Want to grab dinner Wednesday at 7:30 at Khao Thai?")]},
     "expect": {"messages": [{"label": "not_a_lead", "has_lead": False}], "leads": []}},
    {"id": "C12", "area": "quote", "note": "Outlook forward block without <hr> (divRplyFwdMsg) holds an old ask",
     "raw": {"outlook_c12": outlook("c12", "2026-10-26T19:00:00Z", "Benedikt Sorell", "b.sorell@example.com",
                                    "<p>Thanks!</p><div id=\"divRplyFwdMsg\"><b>From:</b> Ben<br><b>Sent:</b> Monday<br>Dinner Wednesday at 7:30?</div>")},
     "expect": {"messages": [{"label": "not_a_lead", "has_lead": False}], "leads": []}},
    {"id": "C13", "area": "draft", "note": "Gmail DRAFT of the owner's own unsent text must be dropped by the adapter",
     "raw": {"gmail_c13": [gmail("c13", "2026-10-26T15:00:00-04:00", "Aniket <aniket@example.com>", "drinks friday at 8?", labels=("DRAFT",))]},
     "expect": {"messages": [], "leads": []}},
    {"id": "C14", "area": "unknown_contact", "note": "Real-looking ask from a number not in contacts: surface it, do not silently drop",
     "raw": {"whatsapp_c14": [wa("c14", "14165550999", "2026-10-26T12:00:00-04:00", "drinks friday at 8pm?", "Sam Unknown")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}], "leads": [{"who": "Sam Unknown", "status": "open"}]}},
    {"id": "C15", "area": "unknown_contact", "note": "Promo from an unknown number is still noise",
     "raw": {"whatsapp_c15": [wa("c15", "14165550998", "2026-10-26T12:00:00-04:00", "50% off drinks this week!", "Pub Promo")]},
     "expect": {"messages": [{"label": "not_a_lead", "has_lead": False}], "leads": []}},
    {"id": "C16", "area": "adapter", "note": "iMessage: outgoing row and text-less row dropped, one incoming kept",
     "raw": {"imessage_c16": [imsg("g1", "+14165550188", apple_ns("2026-10-26T12:00:00-04:00"), "dinner friday at 7?", from_me=1),
                              imsg("g2", "+14165550188", apple_ns("2026-10-26T12:01:00-04:00"), None),
                              imsg("g3", "+14165550188", apple_ns("2026-10-26T12:02:00-04:00"), "dinner friday at 7?")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}], "leads": [{"who": "Maya Lindgren", "start": "2026-10-30T19:00:00-04:00"}]}},
    {"id": "C17", "area": "adapter", "note": "Discord bot posting an ask-shaped message is not a lead",
     "raw": {"discord_c17": [discord("c17", "2026-10-26T16:00:00+00:00", "trivia night sat at 8pm? join us", bot=True)]},
     "expect": {"messages": [{"label": "not_a_lead", "has_lead": False}], "leads": []}},
    {"id": "C18", "area": "adapter", "note": "ISO timestamp with a 'Z' suffix (valid ISO 8601) must parse",
     "raw": {"discord_c18": [discord("c18", "2026-10-26T16:00:00Z", "trivia sat at 8pm?")]},
     "expect": {"messages": [{"label": "new_request", "has_lead": True}], "leads": [{"who": "Juno Park", "start": "2026-10-31T20:00:00-04:00"}]}},
]
