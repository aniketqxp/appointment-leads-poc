"""Measures appointment_leads.events against existing synthetic sets. Offline. Every result here is DEVELOPMENT:
the layer was written after its author had seen all of these cases.

Two scopes, never summed:
  social       original fixtures, challenge set, frozen second set (inbound only: no owner replies exist)
  appointment  the separate-author set (both sides of each thread)
"confident_wrong" = a confirmed or tentative event with a time that disagrees with the key, or with no real event behind it.
`--record NAME` writes NAME.json and refuses to overwrite it. first_run*.json are the pre-safety-policy runs.
"""
import hashlib, json, os, sys, tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (ROOT, ROOT / "challenge"):
    sys.path.insert(0, str(p))
from appointment_leads.adapters import load_raw_dir  # noqa: E402
from appointment_leads.context import Context  # noqa: E402
from appointment_leads.events import CANCELLED, REVIEW, Turn, candidates  # noqa: E402
from cases import CASES  # noqa: E402

SEPARATE = ROOT / "challenge-separate-author-2026-12-29"
TZ = ZoneInfo("America/Toronto")


def inbound(raw_dir):
    ctx = Context(str(ROOT / "data"))
    name = lambda m: (ctx.contact(m.sender_name, m.sender_handle) or {}).get("name", m.sender_name)
    return [Turn(f"{m.source}:{m.thread_id}", name(m), datetime.fromisoformat(m.received_at), m.text,
                 msg_id=f"{m.source}:{m.source_message_id}", bot=bool(m.meta.get("bot")))
            for m in load_raw_dir(str(raw_dir), ctx.adapter_ctx())]


def from_payloads(raw):
    with tempfile.TemporaryDirectory() as tmp:
        for stem, payload in raw.items():
            Path(tmp, stem + ".json").write_text(json.dumps(payload), encoding="utf-8")
        return inbound(tmp)


def same(a, b):
    return (a is None and b is None) or bool(a and b and datetime.fromisoformat(a) == datetime.fromisoformat(b))


def key_of(lead):
    """Only the fields the answer key states; the challenge key omits some."""
    x = {k: lead[k] for k in ("who", "start") if k in lead}
    if "status" in lead:
        x["cancelled"] = lead["status"] == "cancelled"
    return x


def score(expected, events):
    """Events are matched by person, then by time, where the key states them."""
    left = [(e, e.start(TZ)) for e in events]
    out = {"expected": len(expected), "found": 0, "missed": 0, "spurious": 0, "time_right": 0, "time_withheld": 0,
           "time_wrong": 0, "time_not_keyed": 0, "cancel_right": 0, "cancel_expected": 0, "confident_wrong": 0}
    for x in expected:
        cands = [p for p in left if "who" not in x or p[0].who == x["who"]]
        hit = next((p for p in cands if "start" in x and same(p[1], x["start"])), cands[0] if cands else None)
        out["cancel_expected"] += bool(x.get("cancelled"))
        if not hit:
            out["missed"] += 1
            continue
        left.remove(hit)
        event, start = hit
        out["found"] += 1
        out["cancel_right"] += bool(x.get("cancelled")) and event.state == CANCELLED
        key = ("time_not_keyed" if "start" not in x else "time_right" if same(start, x["start"])
               else "time_withheld" if start is None else "time_wrong")
        out[key] += 1
        wrong_state = "cancelled" in x and x["cancelled"] != (event.state == CANCELLED)
        out["confident_wrong"] += event.state not in (REVIEW, CANCELLED) and (key == "time_wrong" or wrong_state)
    out["spurious"] = len(left)
    out["confident_wrong"] += sum(e.state not in (REVIEW, CANCELLED) for e, _ in left)
    return out


def total(rows):
    return {k: sum(r[k] for r in rows) for k in rows[0]} | {"cases": len(rows)}


def original():
    truth = json.loads((ROOT / "data" / "leads.json").read_text(encoding="utf-8"))
    leads = truth["leads"] if isinstance(truth, dict) else truth
    return total([score([key_of(l) for l in leads],
                        candidates(inbound(ROOT / "data" / "raw")))])


def lead_set(cases, leads_of):
    return total([score([key_of(l) for l in leads_of(c)],
                        candidates(from_payloads(c["raw"]))) for c in cases])


def conversations(path, hash_file):
    """Threads with both sides, scored against the last event of each."""
    blob = path.read_bytes()
    assert hashlib.sha256(blob).hexdigest() in hash_file.read_text(), f"{path.name} changed"
    cases = []
    for c in json.loads(blob)["conversations"]:
        other = next(m["from"] for m in c["messages"] if m["from"] != "me")
        events = candidates([Turn(c["id"], other, datetime.fromisoformat(m["at"]), m["text"], mine=m["from"] == "me",
                                  msg_id=f"{c['id']}-{i}") for i, m in enumerate(c["messages"])])
        exp = c["expected"]
        e = events[-1] if events else None
        start = e.start(TZ) if e else None
        got = {"genuine": bool(e), "action": e.action if e else "none",
               "status": e.state if e else "none", "time": start, "uncertain": bool(e) and e.state in (REVIEW, "tentative")}
        wrong = [k for k in exp if not (same(exp[k], got[k]) if k == "time" else exp[k] == got[k])]
        # a tentative key answered review_needed is cautious, counted apart from a wrong status
        cautious = "status" in wrong and got["status"] == REVIEW and exp["status"] == "tentative"
        confident = got["status"] in ("confirmed", "tentative") and (not exp["genuine"] or not same(exp["time"], got["time"]))
        cases.append({"id": c["id"], "topic": c["topic"], "got": got, "wrong_fields": wrong, "cautious_status": cautious,
                      "confident_wrong": confident or (got["status"] == "confirmed" and exp["status"] != "confirmed"),
                      "reason": e.reason if e else ""})
    genuine = json.loads(blob)["conversations"]
    pairs = [(x["expected"]["genuine"], r["got"]["genuine"]) for x, r in zip(genuine, cases)]
    summary = {"cases": len(cases), "detection": {k: pairs.count(v) for k, v in
                                                  {"TP": (True, True), "FP": (False, True), "FN": (True, False), "TN": (False, False)}.items()},
               "field_correct": {k: sum(k not in r["wrong_fields"] for r in cases) for k in ("genuine", "action", "status", "time", "uncertain")},
               "all_fields_correct": sum(not r["wrong_fields"] for r in cases),
               "status_cautious": sum(r["cautious_status"] for r in cases),
               "confident_wrong": sum(r["confident_wrong"] for r in cases)}
    return summary, cases


def evaluate():
    hold = json.loads((ROOT / "holdout" / "fixtures.json").read_bytes())["cases"]
    summary, cases = conversations(SEPARATE / "frozen.json", SEPARATE / "FREEZE.txt")
    probe_summary, probe_cases = conversations(HERE / "probes.json", HERE / "probes.sha256")
    return {"label": "DEVELOPMENT: layer written after seeing every case. Not an independent evaluation.",
            "social_scope": {"original_fixtures": original(),
                             "challenge_18": lead_set(CASES, lambda c: c["expect"]["leads"]),
                             "frozen_second_16": lead_set(hold, lambda c: c["expect"]["leads"])},
            "appointment_scope": {"separate_author_16": summary, "author_probes_12": probe_summary},
            "appointment_cases": cases, "probe_cases": probe_cases}


if __name__ == "__main__":
    out = evaluate()
    print(json.dumps({k: out[k] for k in ("social_scope", "appointment_scope")}))
    for r in out["appointment_cases"] + out["probe_cases"]:
        if r["wrong_fields"]:
            print(r["id"], r["topic"], r["wrong_fields"], r["got"]["status"], r["got"]["time"], "|", r["reason"], "CONFIDENT-WRONG" if r["confident_wrong"] else "")
    if "--record" in sys.argv:
        with open(HERE / (sys.argv[sys.argv.index("--record") + 1] + ".json"), "x", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1)
