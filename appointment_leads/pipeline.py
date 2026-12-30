"""End-to-end pipeline: raw source files -> messages -> leads with one-line questions."""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from .adapters import load_raw_dir
from .checks import check
from .context import Context
from .dateparse import When, parse
from .detector import alternative, detect
from .memory import Memory
from .phrasing import question


def occasion_of(text: str, contact: dict) -> Optional[str]:
    if re.search(r"got the job|new job", text, re.I):
        return f"celebrate {contact.get('pronoun') or 'their'} new job"
    if re.search(r"birthday", text, re.I):
        return "celebrate a birthday"
    return None


class Pipeline:
    def __init__(self, data_dir: str):
        self.ctx = Context(data_dir)
        self.tz = ZoneInfo(self.ctx.prefs["timezone"])     # the recipient's zone
        self.memory = Memory(data_dir)
        self.raw_dir = f"{data_dir}/raw"

    def run(self) -> dict:
        ctx = self.ctx
        msgs = load_raw_dir(self.raw_dir, ctx.adapter_ctx())
        leads: dict[str, dict] = {}
        thread_lead: dict[str, str] = {}
        thread_plan: dict[str, tuple] = {}      # thread -> (message, contact, detection, place id) behind its latest lead
        out_msgs = []
        for m in msgs:
            sent = datetime.fromisoformat(m.received_at).astimezone(self.tz)   # real zone, so DST offsets are right
            known = ctx.contact(m.sender_name, m.sender_handle)
            # Policy: an ask from someone not in contacts is still shown (the owner decides Yes/No),
            # flagged unknown_sender, rather than silently dropped.
            contact = known or {"name": m.sender_name, "short": m.sender_name.split()[0] if " " in m.sender_name.strip() else m.sender_name,
                                "pronoun": None, "role": None, "place": None, "handles": [m.sender_handle]}
            tkey = f"{m.source}:{m.thread_id}"
            pid_text = ctx.place_in_text(m.text)
            kind = ctx.places[pid_text]["kind"] if pid_text else None
            det = detect(m, known, kind, tkey in thread_lead)
            lead_id = None
            prev = leads.get(thread_lead.get(tkey, ""))
            proposed = det.label == "reschedule" and det.activity is None    # new time for the pending plan
            if proposed and prev["status"] != "open":
                det = replace(det, label="cancellation", reason="they called it off")
                proposed = False
            if proposed:
                lead_id = prev["id"]
                first, who, plan, place = thread_plan[tkey]
                old = datetime.fromisoformat(prev["start"]).astimezone(self.tz) if prev["start"] else None
                new = alternative(m.text, sent, old.date() if old else None)
                day = new.day or (old.date() if old else None)
                hour = new.hour if new.hour is not None else (old.hour + old.minute / 60 if old else None)
                if new.issue:                       # never fall back to the old time for an unclear new one
                    day = hour = None
                leads[lead_id] = self._lead(lead_id, first, sent, who, replace(plan, label="reschedule"), place,
                                            self._others(leads, lead_id), When(day, hour, issue=new.issue), prev["moves"])
                if prev.get("unknown_sender"):
                    leads[lead_id]["unknown_sender"] = True
            elif det.label == "cancellation":
                lead_id = thread_lead[tkey]
                leads[lead_id]["status"] = "cancelled"
            elif det.label in ("new_request", "reschedule"):
                if prev and prev["status"] == "open" and prev["activity"] == det.activity.key:
                    lead_id = prev["id"]                    # same plan restated or revised: update it
                else:                                       # a different plan in this thread, or after a cancellation
                    lead_id = ctx.lead_ids.get(tkey) if tkey not in thread_lead else None
                    n = len(leads) + 1
                    while not lead_id or lead_id in leads:
                        lead_id, n = f"N{n:02d}", n + 1
                thread_lead[tkey] = lead_id
                thread_plan[tkey] = (m, contact, det, pid_text)
                leads[lead_id] = self._lead(lead_id, m, sent, contact, det, pid_text, self._others(leads, lead_id))
                if not known:
                    leads[lead_id]["unknown_sender"] = True
            out_msgs.append({"key": f"{m.source}:{m.source_message_id}", "source": m.source, "who": m.sender_name,
                             "text": m.text, "received_at": m.received_at, "label": det.label, "reason": det.reason,
                             "lead": lead_id})
        return {"now": ctx.now.isoformat(), "messages": out_msgs, "leads": list(leads.values()),
                "calendar": [{"id": e.id, "title": e.title, "emoji": e.emoji, "start": e.start.isoformat(),
                              "end": e.end.isoformat(), "place": ctx.places[e.place]["name"]} for e in ctx.events]}

    @staticmethod
    def _others(leads: dict, lead_id: str) -> list:
        return [(f"your plan with {l['who'].split()[0]}", datetime.fromisoformat(l["start"]), datetime.fromisoformat(l["end"]))
                for k, l in leads.items() if k != lead_id and l["status"] == "open" and l["start"]]

    def _lead(self, lead_id: str, m, sent: datetime, contact: dict, det, pid_text: Optional[str], others=(),
              when: Optional[When] = None, moves: Optional[str] = None) -> dict:
        ctx, act = self.ctx, det.activity
        TZ = self.tz
        w = when or parse(m.text, sent)
        start = datetime(w.day.year, w.day.month, w.day.day, tzinfo=TZ) + timedelta(hours=w.hour) \
            if w.day and w.hour is not None else None
        end = (start.astimezone(timezone.utc) + timedelta(minutes=act.minutes)).astimezone(TZ) if start else None
        pid = pid_text or (contact.get("place") if act.hosted or contact.get("role") else None)
        moved = None
        if moves or (det.label == "reschedule" and when is None):
            moved = next((e for e in ctx.events if e.title == (moves or act.label)), None)
        note = check(ctx, start, end, pid, act.service, ignore=moved.id if moved else None, others=others)
        if act.hosted:
            title = f"{act.label} at {contact['short']}'s"
        elif act.office:
            title = act.label
        else:
            title = f"{act.label} with {contact['short']}"
        q = question(act, contact, start, ctx.now, w.vague, ctx.places.get(pid) if pid else None, note,
                     occasion_of(m.text, contact), moved.start if moved else None)
        if w.issue:
            q = q.replace("at some point", "at a time to confirm").replace(", no day picked yet", f" ({w.issue})")
        lead = {"id": lead_id, "who": contact["name"], "source": m.source, "type": det.label, "status": "open",
                "activity": act.key, "emoji": act.emoji, "title": title, "question": q,
                "start": start.isoformat() if start else None, "end": end.isoformat() if end else None,
                "when_text": w.vague, "place": ctx.places[pid]["name"] if pid else None,
                "moves": moved.title if moved else None, "note": note.kind if note else None,
                "history": self.memory.summary(contact["name"])}
        if w.issue:
            lead["time_issue"] = w.issue
        return lead


def evaluate(result: dict, truth: dict) -> list[str]:
    """Compare every message's label and lead id with the ground truth. Returns mismatch descriptions."""
    bad = []
    seen = {m["key"] for m in result["messages"]}
    for m in result["messages"]:
        exp = truth.get(m["key"])
        if exp is None:
            bad.append(f"{m['key']}: not in ground truth")
        elif (exp["label"], exp["lead"]) != (m["label"], m["lead"]):
            bad.append(f"{m['key']} ({m['who']}): expected {exp['label']}/{exp['lead']}, got {m['label']}/{m['lead']}")
    bad += [f"{k}: missing from pipeline output" for k in truth if k not in seen]
    return bad
