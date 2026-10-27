#!/usr/bin/env python3
"""Generate every synthetic input file under data/.

All people, companies, addresses (@example.com), phone numbers (555) and events
are fictional. Each raw file mimics the payload shape of the real API, webhook or
export for that source, so the adapters parse realistic data.

Writes:
  data/raw/*.json                 7 source files (16 inbound messages + 1 outgoing iMessage row)
  data/calendar.json              8 existing events (Google Calendar events.list style)
  data/contacts.json              address book, with roles, short names and home or office places
  data/profiles.json              Instagram and Messenger profile cache (webhooks only carry scoped ids)
  data/context/places.json        known places with coordinates and aliases
  data/context/preferences.json   personal rules the checks use
  data/memory/decision_history.json  past yes or no decisions
  data/lead_ids.json              stable lead ids per thread (the lead store)
  data/ground_truth.json          expected label and lead id per inbound message

Usage: python scripts/generate_synthetic_data.py
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from datetime import datetime, timezone
from email.utils import format_datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Toronto")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")

ME_EMAIL = "aniket@example.com"
ME_OUTLOOK = "aniket.personal@outlook.example.com"
IG_BUSINESS_ID = "17841400000000001"
FB_PAGE_ID = "106000000000001"
WA_PHONE_NUMBER_ID = "109000000000001"
WA_WABA_ID = "102000000000001"
DISCORD_GUILD = "1100000000000000001"
CH_ANNOUNCE = "1100000000000000102"
CH_DM_JUNO = "1100000000000000203"
APPLE_EPOCH = 978307200


def t(month: int, day: int, hh: int, mm: int = 0) -> datetime:
    return datetime(2026, month, day, hh, mm, tzinfo=TZ)


def h(*parts: str, n: int = 16) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:n]


def b64url(s: str) -> str:
    return base64.urlsafe_b64encode(s.encode("utf-8")).decode().rstrip("=")


TRUTH: dict[str, dict] = {}   # "source:message_id" -> {"label", "lead"}
LEAD_IDS: dict[str, str] = {}  # "source:thread_id" -> lead id


def label(key: str, lab: str, lead: str | None, thread_key: str) -> None:
    TRUTH[key] = {"label": lab, "lead": lead}
    if lead:
        LEAD_IDS[thread_key] = lead


# --------------------------------------------------------------------------- Gmail (users.messages.get, format=full)
GMAIL = [
    # key, from_name, from_email, subject, when, body, labels, label, lead
    ("g1", "Harriet Quill", "harriet.quill@example.com", "Celebration!", t(10, 24, 9, 12),
     "I got the job!! Let me take you out to celebrate. Wednesday at 7:30 at Khao Thai?",
     ["INBOX", "UNREAD", "CATEGORY_PERSONAL", "IMPORTANT"], "new_request", "L01"),
    ("g2", "RideCycle", "receipts@ridecycle.example.com", "Your RideCycle receipt", t(10, 25, 11, 0),
     "Your receipt for Monday's 7 PM class.", ["INBOX", "CATEGORY_UPDATES"], "not_a_lead", None),
    ("g3", "Maple Grove Dental", "appointments@maplegrove-dental.example.com", "Change to your appointment", t(10, 26, 8, 5),
     "Hi Aniket, Dr. Lam is out Wednesday morning. Could we move your cleaning to Tuesday, October 27 at 4:00 PM? Reply to confirm.",
     ["INBOX", "UNREAD", "CATEGORY_UPDATES"], "reschedule", "L04"),
    ("g4", "Talia Brennan", "talia.brennan@northside-school.example.com", "Parent-teacher interview", t(10, 26, 9, 30),
     "Hello! Would Thursday, October 29 at 3:30 PM work for Leo's parent-teacher interview?",
     ["INBOX", "UNREAD", "CATEGORY_PERSONAL"], "new_request", "L14"),
    ("g5", "Parcel Express", "tracking@parcel-express.example.com", "Your package has shipped", t(10, 26, 17, 0),
     "Your package has shipped.", ["INBOX", "CATEGORY_UPDATES"], "not_a_lead", None),
]


def gmail_message(row) -> dict:
    key, name, email, subject, when, body, labels, lab, lead = row
    mid, thread = h("gmail", key), h("gmail-thread", key)
    label(f"gmail:{mid}", lab, lead, f"gmail:{thread}")
    html = '<div dir="ltr">' + body + "</div>"
    headers = [
        {"name": "Delivered-To", "value": ME_EMAIL},
        {"name": "MIME-Version", "value": "1.0"},
        {"name": "Date", "value": format_datetime(when)},
        {"name": "Message-ID", "value": f"<{h('msgid', key, n=24)}@mail.example.com>"},
        {"name": "Subject", "value": subject},
        {"name": "From", "value": f'"{name}" <{email}>'},
        {"name": "To", "value": f"Aniket <{ME_EMAIL}>"},
        {"name": "Content-Type", "value": 'multipart/alternative; boundary="000000000000a1b2c3"'},
    ]
    return {
        "id": mid, "threadId": thread, "labelIds": labels, "snippet": body[:140],
        "historyId": str(800000 + int(h("hist", key, n=4), 16)),
        "internalDate": str(int(when.timestamp() * 1000)), "sizeEstimate": 1800 + len(body) * 2,
        "payload": {
            "partId": "", "mimeType": "multipart/alternative", "filename": "", "headers": headers, "body": {"size": 0},
            "parts": [
                {"partId": "0", "mimeType": "text/plain", "filename": "",
                 "headers": [{"name": "Content-Type", "value": 'text/plain; charset="UTF-8"'}],
                 "body": {"size": len(body.encode()), "data": b64url(body)}},
                {"partId": "1", "mimeType": "text/html", "filename": "",
                 "headers": [{"name": "Content-Type", "value": 'text/html; charset="UTF-8"'}],
                 "body": {"size": len(html.encode()), "data": b64url(html)}},
            ],
        },
    }


# --------------------------------------------------------------------------- Outlook (Microsoft Graph GET /me/messages)
OUTLOOK = [
    ("o1", "Benedikt Sorell", "b.sorell@example.com", "Long time!", t(10, 25, 15, 15),
     "<html><body><p>Long time! Coffee or a walk sometime next week?</p></body></html>", "new_request", "L20"),
]


def outlook_message(row) -> dict:
    key, name, email, subject, when, content, lab, lead = row
    mid = "AAMkAGI2" + base64.b64encode(h("outlook", key, n=30).encode()).decode()[:60] + "="
    conv = "AAQkAGI2" + base64.b64encode(h("conv", key, n=24).encode()).decode()[:40] + "="
    label(f"outlook:{mid}", lab, lead, f"outlook:{conv}")
    utc = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "@odata.etag": f'W/"CQAAABYAAAD{h("etag", key, n=12)}"', "id": mid,
        "createdDateTime": utc, "lastModifiedDateTime": utc, "receivedDateTime": utc, "sentDateTime": utc,
        "hasAttachments": False, "internetMessageId": f"<{h('imid', key, n=20)}@example.com>",
        "subject": subject, "bodyPreview": "Long time! Coffee or a walk sometime next week?", "importance": "normal",
        "conversationId": conv, "isRead": False, "isDraft": False, "inferenceClassification": "focused",
        "body": {"contentType": "html", "content": content},
        "sender": {"emailAddress": {"name": name, "address": email}},
        "from": {"emailAddress": {"name": name, "address": email}},
        "toRecipients": [{"emailAddress": {"name": "Aniket", "address": ME_OUTLOOK}}],
        "ccRecipients": [], "flag": {"flagStatus": "notFlagged"},
    }


# --------------------------------------------------------------------------- Instagram (Messenger Platform webhook, object=instagram)
INSTAGRAM = [
    ("i1", "Boulderhaus", "boulderhaus.climbing", t(10, 24, 10, 0), "Members get 20% off chalk this weekend.", "not_a_lead", None),
    ("i2", "Luna Marchetti", "lunamarchetti.art", t(10, 24, 14, 30), "climb at boulderhaus sunday around 3?? \U0001F9D7\u200d\u2640\ufe0f", "new_request", "L08"),
    ("i3", "Dmitri Vasko", "dvasko", t(10, 25, 10, 20), "game night at mine thursday 6:30! bring snacks", "new_request", "L13"),
    ("i4", "Luna Marchetti", "lunamarchetti.art", t(10, 26, 14, 45), "ugh so sorry, tweaked my wrist. raincheck on climbing?", "cancellation", "L08"),
]


def igsid(name: str) -> str:
    return "6" + str(int(h("igsid", name, n=12), 16))[:15]


def psid(name: str) -> str:
    return "2" + str(int(h("psid", name, n=12), 16))[:15]


def instagram_delivery(row) -> dict:
    key, name, _user, when, text, lab, lead = row
    ms = int(when.timestamp() * 1000)
    mid = "aWdfZAG1faXRlbToxOklHTWVzc2FnZAUlEOjE3ODQx" + base64.b64encode(h("igmid", key, n=24).encode()).decode()[:32]
    label(f"instagram:{mid}", lab, lead, f"instagram:instagram:{igsid(name)}")
    return {"object": "instagram", "entry": [{"time": ms + 120, "id": IG_BUSINESS_ID, "messaging": [{
        "sender": {"id": igsid(name)}, "recipient": {"id": IG_BUSINESS_ID}, "timestamp": ms,
        "message": {"mid": mid, "text": text}}]}]}


# --------------------------------------------------------------------------- Messenger (webhook, object=page)
MESSENGER = [
    ("m1", "Theo Marsh", t(10, 25, 20, 40), "costume ideas thread lol \U0001F47B", "not_a_lead", None),
]


def messenger_delivery(row) -> dict:
    key, name, when, text, lab, lead = row
    ms = int(when.timestamp() * 1000)
    mid = "m_" + base64.urlsafe_b64encode(hashlib.sha1(("fbmid" + key).encode()).digest()).decode().rstrip("=")
    label(f"messenger:{mid}", lab, lead, f"messenger:messenger:{psid(name)}")
    return {"object": "page", "entry": [{"id": FB_PAGE_ID, "time": ms + 95, "messaging": [{
        "sender": {"id": psid(name)}, "recipient": {"id": FB_PAGE_ID}, "timestamp": ms,
        "message": {"mid": mid, "text": text}}]}]}


# --------------------------------------------------------------------------- WhatsApp (Cloud API webhook)
WHATSAPP = [
    ("w1", "Mom", "14165550101", t(10, 24, 18, 5), "Don't forget brunch Sunday! Dad's making waffles \u2764\ufe0f", "not_a_lead", None),
    ("w2", "Felix Dunmore", "14165550177", t(10, 26, 13, 0), "Got a 5pm opening Friday if you want it \u2702\ufe0f", "new_request", "L12"),
    ("w3", "Nadia Ferreira", "16475550123", t(10, 26, 16, 10), "drinks tonight on the danforth? 8:30ish \U0001F378", "new_request", "L07"),
]


def whatsapp_delivery(row) -> dict:
    key, name, wa_id, when, text, lab, lead = row
    wamid = "wamid.HBgL" + wa_id + base64.b64encode(h("wamid", key, n=18).encode()).decode()[:24].upper()
    label(f"whatsapp:{wamid}", lab, lead, f"whatsapp:whatsapp:{wa_id}")
    return {"object": "whatsapp_business_account", "entry": [{"id": WA_WABA_ID, "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "14165550100", "phone_number_id": WA_PHONE_NUMBER_ID},
        "contacts": [{"profile": {"name": name}, "wa_id": wa_id}],
        "messages": [{"from": wa_id, "id": wamid, "timestamp": str(int(when.timestamp())), "type": "text", "text": {"body": text}}],
    }}]}]}


# --------------------------------------------------------------------------- Discord (message objects from the Gateway or REST API)
DISCORD = [
    # key, author (id, username, global_name, bot), channel, guild?, when, text, label, lead, webhook
    ("d1", ("910000000000000020", "#announcements", None, True), CH_ANNOUNCE, True, t(10, 26, 11, 0),
     "Patch notes for the weekend update are up.", "not_a_lead", None, True),
    ("d2", ("910000000000000015", "junop", "Juno Park", False), CH_DM_JUNO, False, t(10, 26, 12, 15),
     "trivia night at the pub sat at 8pm? our team needs a 4th", "new_request", "L22", False),
]


def snowflake(when: datetime, salt: str) -> str:
    ms = int(when.timestamp() * 1000)
    return str(((ms - 1420070400000) << 22) | (int(h("sf", salt, n=4), 16) & 0x3FFFFF))


def discord_message(row) -> dict:
    key, (uid, username, gname, bot), channel, guild, when, text, lab, lead, webhook = row
    mid = snowflake(when, key)
    label(f"discord:{mid}", lab, lead, f"discord:{channel}")
    m = {"id": mid, "type": 0, "channel_id": channel,
         "author": {"id": uid, "username": username, "global_name": gname, "discriminator": "0", "avatar": h("av", username, n=32)},
         "content": text, "timestamp": when.astimezone(timezone.utc).isoformat(timespec="microseconds"),
         "edited_timestamp": None, "tts": False, "mention_everyone": False, "mentions": [], "mention_roles": [],
         "attachments": [], "embeds": [], "pinned": False, "flags": 0}
    if bot:
        m["author"]["bot"] = True
    if webhook:
        m["webhook_id"] = uid
    if guild:
        m["guild_id"] = DISCORD_GUILD
    return m


# --------------------------------------------------------------------------- iMessage (rows from ~/Library/Messages/chat.db)
IMESSAGE = [
    # Outgoing only: shows that the adapter drops is_from_me rows. No inbound iMessage in this snapshot.
    ("im1", "+14165550188", t(10, 25, 19, 0), "see you at book club tues!", 1),
]


def imessage_rows() -> list[dict]:
    rows = []
    for i, (key, handle, when, text, from_me) in enumerate(IMESSAGE):
        guid = "-".join([h("g1", key, n=8), h("g2", key, n=4), h("g3", key, n=4), h("g4", key, n=4), h("g5", key, n=12)]).upper()
        ns = (int(when.timestamp()) - APPLE_EPOCH) * 1_000_000_000
        rows.append({"ROWID": 48210 + i, "guid": guid, "text": text, "handle_id": 3 + i, "id": handle, "service": "iMessage",
                     "date": ns, "date_read": 0, "is_from_me": from_me, "is_read": 1, "cache_roomnames": None,
                     "chat_identifier": handle})
    return rows


# --------------------------------------------------------------------------- Side data
PLACES = [
    # id, display name, short name used in sentences, preposition, kind, lat, lng, aliases
    ("home", "Home (Leslieville)", "home", "at", "home", 43.6652, -79.3328, []),
    ("ridecycle", "RideCycle, Liberty Village", "RideCycle", "at", "gym", 43.6385, -79.4200, ["ridecycle"]),
    ("maya_home", "the Annex", "Maya's", "at", "home", 43.6700, -79.4040, []),
    ("dentist", "Maple Grove Dental, King St", "Maple Grove Dental", "at", "office", 43.6450, -79.3950, ["maple grove"]),
    ("cherry_beach", "Cherry Beach", "Cherry Beach", "at", "outdoor", 43.6370, -79.3440, ["cherry beach"]),
    ("theo_home", "Roncesvalles", "Theo's", "at", "home", 43.6480, -79.4490, []),
    ("vet", "Paws & Whiskers, Danforth", "Paws & Whiskers", "at", "office", 43.6780, -79.3480, ["paws & whiskers"]),
    ("cafe_lumen", "Cafe Lumen, King West", "Cafe Lumen", "at", "restaurant", 43.6440, -79.4010, ["cafe lumen"]),
    ("mom_dad", "Mississauga", "Mom & Dad's", "at", "home", 43.5890, -79.6441, []),
    ("thai", "Khao Thai, Ossington", "Khao Thai", "at", "restaurant", 43.6480, -79.4200, ["khao thai"]),
    ("boulderhaus", "Boulderhaus, the Junction", "Boulderhaus", "at", "gym", 43.6650, -79.4650, ["boulderhaus"]),
    ("dmitri_home", "the Junction", "Dmitri's", "at", "home", 43.6655, -79.4700, []),
    ("school", "Northside Elementary", "Northside Elementary", "at", "office", 43.6690, -79.3360, ["northside"]),
    ("fade_factory", "Fade Factory, Dundas West", "Fade Factory", "at", "office", 43.6510, -79.4300, ["fade factory"]),
    ("danforth", "the Danforth", "the Danforth", "on", "area", 43.6790, -79.3450, ["danforth"]),
]

CALENDAR = [
    # id, title, short name, emoji, start, end, place id
    ("evt-spin", "Spin class", "spin", "\U0001F6B4", t(10, 26, 19), t(10, 26, 20), "ridecycle"),
    ("evt-bookclub", "Book club at Maya's", "book club", "\U0001F4DA", t(10, 27, 18, 30), t(10, 27, 20), "maya_home"),
    ("evt-dental", "Dental cleaning", "your cleaning", "\U0001F9B7", t(10, 28, 9, 30), t(10, 28, 10, 30), "dentist"),
    ("evt-soccer", "Soccer league game", "soccer", "\u26BD", t(10, 29, 17), t(10, 29, 18), "cherry_beach"),
    ("evt-halloween", "Halloween party at Theo's", "Theo's party", "\U0001F383", t(10, 30, 19, 30), t(10, 30, 23), "theo_home"),
    ("evt-vet", "Biscuit's vet checkup", "the vet", "\U0001F436", t(10, 31, 10), t(10, 31, 11), "vet"),
    ("evt-priya", "Lunch with Priya", "lunch", "\U0001F957", t(10, 31, 12, 30), t(10, 31, 14), "cafe_lumen"),
    ("evt-brunch", "Brunch with Mom & Dad", "brunch", "\U0001F95E", t(11, 1, 11), t(11, 1, 13), "mom_dad"),
]
PLACE_NAME = {p[0]: p[1] for p in PLACES}


def calendar() -> dict:
    return {"kind": "calendar#events", "summary": "Aniket - personal (synthetic)", "timeZone": "America/Toronto",
            "items": [{"id": eid, "status": "confirmed", "summary": title, "location": PLACE_NAME[pid],
                       "start": {"dateTime": s.isoformat(), "timeZone": "America/Toronto"},
                       "end": {"dateTime": e.isoformat(), "timeZone": "America/Toronto"},
                       "extendedProperties": {"private": {"placeId": pid, "short": short, "emoji": emo}}}
                      for eid, title, short, emo, s, e, pid in CALENDAR]}


CONTACTS = [
    # name, short, pronoun, role, place id, handles
    ("Harriet Quill", "Harriet", "her", None, None, ["harriet.quill@example.com", "+14165550199"]),
    ("Luna Marchetti", "Luna", "her", None, None, []),
    ("Dmitri Vasko", "Dmitri", "his", None, "dmitri_home", []),
    ("Benedikt Sorell", "Ben", "his", None, None, ["b.sorell@example.com"]),
    ("Maple Grove Dental", "Maple Grove Dental", "their", "dentist", "dentist", ["appointments@maplegrove-dental.example.com"]),
    ("Talia Brennan", "Ms. Brennan", "her", "Leo's teacher", "school", ["talia.brennan@northside-school.example.com"]),
    ("Juno Park", "Juno", "her", None, None, ["910000000000000015"]),
    ("Felix Dunmore", "Felix", "his", "barber", "fade_factory", ["+14165550177"]),
    ("Nadia Ferreira", "Nadia", "her", None, None, ["+16475550123"]),
    ("Mom", "Mom", "her", None, "mom_dad", ["+14165550101"]),
    ("Theo Marsh", "Theo", "his", None, "theo_home", []),
    ("Maya Lindgren", "Maya", "her", None, "maya_home", ["+14165550188"]),
]

PREFERENCES = {
    "timezone": "America/Toronto",
    "now": t(10, 26, 17, 30).isoformat(),
    "busy_day_threshold": 2,        # this many confirmed events already that day makes it a busy day
    "right_after_gap_min": 30,      # a plan starting this soon after another one is 'right after' it
    "rush_window_min": 60,          # within this gap, if travel takes longer than the gap you'd be rushing
    "before_window_min": 120,       # for services, mention the next event if it starts within this window
    "travel_model": {"base_min": 5, "min_per_km": 2.5},
}

HISTORY = [
    # date, person, activity, decision
    ("2026-08-08", "Harriet Quill", "dinner", "yes"), ("2026-09-05", "Harriet Quill", "drinks", "yes"),
    ("2026-10-03", "Harriet Quill", "dinner", "yes"), ("2026-08-15", "Luna Marchetti", "climbing", "cancelled_by_them"),
    ("2026-09-12", "Luna Marchetti", "climbing", "yes"), ("2026-10-10", "Luna Marchetti", "climbing", "cancelled_by_them"),
    ("2026-09-15", "Dmitri Vasko", "game night", "yes"), ("2026-10-08", "Dmitri Vasko", "game night", "yes"),
    ("2026-09-14", "Benedikt Sorell", "catch-up", "no"), ("2026-02-11", "Maple Grove Dental", "dental cleaning", "yes"),
    ("2026-09-26", "Felix Dunmore", "haircut", "yes"), ("2026-08-29", "Felix Dunmore", "haircut", "yes"),
    ("2026-10-13", "Nadia Ferreira", "drinks", "yes"), ("2026-10-19", "Nadia Ferreira", "drinks", "no"),
    ("2026-10-17", "Juno Park", "pub trivia", "yes"),
]


def dump(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main() -> None:
    TRUTH.clear()
    LEAD_IDS.clear()
    dump(os.path.join(RAW, "gmail_messages.json"), [gmail_message(r) for r in GMAIL])
    dump(os.path.join(RAW, "outlook_messages.json"), {
        "@odata.context": "https://graph.microsoft.com/v1.0/$metadata#users('aniket.personal%40outlook.example.com')/messages",
        "value": [outlook_message(r) for r in OUTLOOK]})
    dump(os.path.join(RAW, "instagram_webhooks.json"), [instagram_delivery(r) for r in INSTAGRAM])
    dump(os.path.join(RAW, "messenger_webhooks.json"), [messenger_delivery(r) for r in MESSENGER])
    dump(os.path.join(RAW, "whatsapp_webhooks.json"), [whatsapp_delivery(r) for r in WHATSAPP])
    dump(os.path.join(RAW, "discord_messages.json"), [discord_message(r) for r in DISCORD])
    dump(os.path.join(RAW, "imessage_chatdb.json"), imessage_rows())
    dump(os.path.join(DATA, "calendar.json"), calendar())
    dump(os.path.join(DATA, "contacts.json"), {"contacts": [
        {"name": n, "short": s, "pronoun": p, "role": r, "place": pl, "handles": hs} for n, s, p, r, pl, hs in CONTACTS]})
    dump(os.path.join(DATA, "profiles.json"), {
        "instagram": {igsid(r[1]): {"name": r[1], "username": r[2]} for r in INSTAGRAM},
        "messenger": {psid(r[1]): {"first_name": r[1].split(" ")[0], "last_name": " ".join(r[1].split(" ")[1:])} for r in MESSENGER}})
    dump(os.path.join(DATA, "context", "places.json"), {"places": [
        {"id": i, "name": n, "short": s, "prep": pr, "kind": k, "location": {"lat": la, "lng": ln}, "aliases": al}
        for i, n, s, pr, k, la, ln, al in PLACES]})
    dump(os.path.join(DATA, "context", "preferences.json"), PREFERENCES)
    dump(os.path.join(DATA, "memory", "decision_history.json"), {"decisions": [
        {"date": d, "person": p, "activity": a, "decision": x} for d, p, a, x in HISTORY]})
    dump(os.path.join(DATA, "lead_ids.json"), LEAD_IDS)
    dump(os.path.join(DATA, "ground_truth.json"), TRUTH)
    print(f"wrote 7 source files: {len(TRUTH)} labelled inbound messages, {len(LEAD_IDS)} lead threads, {len(CALENDAR)} calendar events")


if __name__ == "__main__":
    main()
