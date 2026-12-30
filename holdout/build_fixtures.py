"""Writes fixtures.json (raw payloads + answer key) and its hash. Does NOT import or run the detector."""
import hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "challenge"))
from cases import apple_ns, gmail, imsg, outlook, wa  # noqa: E402  payload builders only


def disc(n, uid, name, ts, text):
    return {"id": n, "channel_id": "dm-" + uid, "timestamp": ts, "content": text,
            "author": {"id": uid, "username": name.split()[0].lower(), "global_name": name}}


def insta(n, sid, ms, text):
    return {"object": "instagram", "entry": [{"id": "1", "messaging": [{"sender": {"id": sid}, "timestamp": ms, "message": {"mid": n, "text": text}}]}]}


def lead(who, start, status="open", **kw):
    return {"who": who, "start": start, "status": status, **kw}


def case(cid, category, rationale, raw, labels, leads):
    return {"id": cid, "category": category, "rationale": rationale, "raw": raw, "expect": {"labels": labels, "leads": leads}}


W = "whatsapp:wamid."
NEW, MOVE, CANCEL, NO = "new_request", "reschedule", "cancellation", "not_a_lead"
FWD = "---------- Forwarded message ---------\nFrom: Delphine Arroux <delphine@example.com>\nDate: Sat, Oct 24, 2026\nSubject: plans\nTo: <friend@example.com>\n\n"

CASES = [
    case("H01", "ambiguous", "Two candidate days, none chosen: one question, no start time.",
         {"whatsapp_h": [wa("h01", "16475550123", "2026-10-26T10:00:00-04:00", "thinking thai for dinner, thursday or friday, which is better for you?", "Nadia Ferreira")]},
         {W + "h01": NEW}, [lead("Nadia Ferreira", None)]),
    case("H02", "ambiguous", "Open-ended invitation with no activity or day still needs an answer.",
         {"discord_h": [disc("h02", "7002", "Rosa Quintero", "2026-10-26T15:00:00+00:00", "we should hang out soon, are you around at all?")]},
         {"discord:h02": NEW}, [lead("Rosa Quintero", None)]),
    case("H03", "ambiguous", "A maybe that asks nothing is not yet an invitation.",
         {"outlook_h": outlook("h03", "2026-10-26T14:00:00Z", "Benedikt Sorell", "b.sorell@example.com", "<p>I might do dinner on Saturday, not sure yet. Will let you know.</p>")},
         {"outlook:h03": NO}, []),
    case("H04", "forwarded", "A forwarded invite shared only for gossip is not an invite to the owner.",
         {"gmail_h": [gmail("h04", "2026-10-26T11:00:00-04:00", "Theo Marsh <theo@example.com>", "lol look what I got sent by mistake\n\n" + FWD + "Dinner Friday at 8?")]},
         {"gmail:h04": NO}, []),
    case("H05", "forwarded", "Sender asks the owner to join the forwarded event: Fri 7 PM.",
         {"gmail_h": [gmail("h05", "2026-10-26T11:00:00-04:00", "Maya Lindgren <maya@example.com>", "Want to come with me? Details below.\n\n" + FWD + "Tasting dinner, Friday at 7 PM.")]},
         {"gmail:h05": NEW}, [lead("Maya Lindgren", "2026-10-30T19:00:00-04:00")]),
    case("H06", "time_zone", "5 PM Pacific on Wed Oct 28 is 8 PM in Toronto.",
         {"gmail_h": [gmail("h06", "2026-10-26T12:00:00-04:00", "Ines Valcourt <ines@example.com>", "Video dinner catch up Wednesday at 5pm Pacific?")]},
         {"gmail:h06": NEW}, [lead("Ines Valcourt", "2026-10-28T20:00:00-04:00")]),
    case("H07", "time_zone", "9 PM London (GMT after Oct 25) on Thu Oct 29 is 5 PM in Toronto.",
         {"whatsapp_h": [wa("h07", "447700900123", "2026-10-26T12:00:00-04:00", "drinks over video thursday 9pm London time?", "Callum Reyes")]},
         {W + "h07": NEW}, [lead("Callum Reyes", "2026-10-29T17:00:00-04:00")]),
    case("H08", "time_zone", "Sent 01:30Z Tue, which is Mon evening in Toronto, so 'tomorrow' is Tue.",
         {"outlook_h": outlook("h08", "2026-10-27T01:30:00Z", "Harriet Quill", "harriet.quill@example.com", "<p>Dinner tomorrow at 9pm?</p>")},
         {"outlook:h08": NEW}, [lead("Harriet Quill", "2026-10-27T21:00:00-04:00")]),
    case("H09", "cancellation", "Casual bail-out cancels the open plan.",
         {"discord_h": [disc("h09a", "7009", "Juno Park", "2026-10-26T14:00:00+00:00", "trivia friday at 9pm?"),
                        disc("h09b", "7009", "Juno Park", "2026-10-26T18:00:00+00:00", "gonna have to bail, work thing came up")]},
         {"discord:h09a": NEW, "discord:h09b": CANCEL}, [lead("Juno Park", "2026-10-30T21:00:00-04:00", "cancelled")]),
    case("H10", "rebook", "Cannot do Wed, offers Thu same time: one open plan moved to Thu 8 PM.",
         {"whatsapp_h": [wa("h10a", "14165550311", "2026-10-26T09:00:00-04:00", "drinks wednesday at 8pm?", "Owen Takeda"),
                         wa("h10b", "14165550311", "2026-10-26T13:00:00-04:00", "can't make it wednesday anymore, could we do thursday same time?", "Owen Takeda")]},
         {W + "h10a": NEW, W + "h10b": MOVE}, [lead("Owen Takeda", "2026-10-29T20:00:00-04:00")]),
    case("H11", "thread_conflict", "A later message changes only the time of the same plan.",
         {"whatsapp_h": [wa("h11a", "16475550123", "2026-10-26T09:00:00-04:00", "dinner friday at 6?", "Nadia Ferreira"),
                         wa("h11b", "16475550123", "2026-10-26T09:20:00-04:00", "actually can we make it 8 instead?", "Nadia Ferreira")]},
         {W + "h11a": NEW, W + "h11b": MOVE}, [lead("Nadia Ferreira", "2026-10-30T20:00:00-04:00")]),
    case("H12", "thread_conflict", "Two people want Tue 7 PM, during book club: both stay open and both flag the overlap.",
         {"whatsapp_h": [wa("h12a", "16475550123", "2026-10-26T09:00:00-04:00", "drinks tuesday at 7?", "Nadia Ferreira"),
                         wa("h12b", "14165550101", "2026-10-26T09:30:00-04:00", "family dinner tuesday at 7pm?", "Mom")]},
         {W + "h12a": NEW, W + "h12b": NEW},
         [lead("Nadia Ferreira", "2026-10-27T19:00:00-04:00", note="overlap"), lead("Mom", "2026-10-27T19:00:00-04:00", note="overlap")]),
    case("H13", "unrelated", "A one-time code is not a plan.",
         {"whatsapp_h": [wa("h13", "14165550777", "2026-10-26T12:00:00-04:00", "Your verification code is 482913. It expires in 10 minutes.", "Maple Credit Union")]},
         {W + "h13": NO}, []),
    case("H14", "unrelated", "Restaurant marketing is not a personal invitation.",
         {"gmail_h": [gmail("h14", "2026-10-26T12:00:00-04:00", "Juniper Table <hello@junipertable.example.com>", "Our autumn dinner series is back, Thursdays at 7pm. Why not reserve your seat?")]},
         {"gmail:h14": NO}, []),
    case("H15", "unrelated", "Chat about a TV scene mentions drinks and asks a question, but proposes nothing.",
         {"instagram_h": [insta("h15", "6240635187951180", 1793023200000, "did you see the drinks scene in that show last night? wild, right?")]},
         {"instagram:h15": NO}, []),
    case("H16", "unrelated", "Owner's own invite is outgoing (dropped); the reply declines, so there is nothing to answer.",
         {"imessage_h": [imsg("h16a", "+14165550188", apple_ns("2026-10-26T09:00:00-04:00"), "lunch thursday at 1?", from_me=1),
                         imsg("h16b", "+14165550188", apple_ns("2026-10-26T09:30:00-04:00"), "can't, sorry! another time")]},
         {"imessage:h16b": NO}, []),
]

blob = json.dumps({"cases": CASES}, indent=1, ensure_ascii=False) + "\n"
path = os.path.join(HERE, "fixtures.json")
if os.path.exists(path):
    sys.exit("fixtures.json is frozen; refusing to overwrite")
open(path, "w", encoding="utf-8", newline="\n").write(blob)
digest = hashlib.sha256(blob.encode()).hexdigest()
open(os.path.join(HERE, "FROZEN.sha256"), "w", newline="\n").write(digest + "  fixtures.json (LF line endings)\n")
print(len(CASES), digest)
