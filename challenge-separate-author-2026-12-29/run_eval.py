"""Runs the unchanged pipeline on frozen.json. Offline. The mapping below was fixed before the first run.

Input: one isolated data dir per conversation; every message is an iMessage chat.db row in one thread
(my replies are is_from_me=1, which the project's adapter drops). Existing contacts/calendar/prefs are kept.
Mapping: no lead -> action none / not genuine / status none / time null. Lead 'cancelled' -> cancel.
Open lead of type new_request -> create, reschedule -> reschedule. time = lead start (compared as instants).
uncertain = lead has time_issue or no start. Open leads carry no confirmed/tentative state, so that
status is reported as 'unrepresented', not as right or wrong.
"""
import hashlib, json, shutil, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from appointment_leads.adapters import APPLE_EPOCH  # noqa: E402
from appointment_leads.dateparse import parse  # noqa: E402
from appointment_leads.pipeline import Pipeline  # noqa: E402


def rows(case):
    out = []
    for i, m in enumerate(case["messages"]):
        other = next(x["from"] for x in case["messages"] if x["from"] != "me")
        d = datetime.fromisoformat(m["at"]) - APPLE_EPOCH
        out.append({"guid": f"{case['id']}-{i}", "text": m["text"], "id": other, "service": "iMessage",
                    "date": (d.days * 86400 + d.seconds) * 10**9, "is_from_me": int(m["from"] == "me"),
                    "chat_identifier": case["id"], "cache_roomnames": None})
    return out


def run(case):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp, "data")
        shutil.copytree(ROOT / "data", d)
        shutil.rmtree(d / "raw")
        (d / "raw").mkdir()
        (d / "raw" / "imessage.json").write_text(json.dumps(rows(case)), encoding="utf-8")
        return Pipeline(str(d)).run()


def predict(res):
    if not res["leads"]:
        return {"genuine": False, "action": "none", "status": "none", "time": None, "uncertain": False}
    l = res["leads"][-1]
    cancelled = l["status"] == "cancelled"
    return {"genuine": True,
            "action": "cancel" if cancelled else {"new_request": "create", "reschedule": "reschedule"}[l["type"]],
            "status": "cancelled" if cancelled else "open",
            "time": l["start"], "uncertain": bool(l.get("time_issue")) or not l["start"]}


def same(k, e, a):
    if k == "time" and e and a:
        return datetime.fromisoformat(e) == datetime.fromisoformat(a)
    return e == a


blob = (HERE / "frozen.json").read_bytes()
digest = hashlib.sha256(blob).hexdigest()
assert digest in (HERE / "FREEZE.txt").read_text(), "frozen.json changed"
out = []
for c in json.loads(blob)["conversations"]:
    res = run(c)
    exp, got = c["expected"], predict(res)
    errors = {}
    for k in exp:
        if k == "status" and got[k] == "open" and exp[k] in ("confirmed", "tentative"):
            continue
        if not same(k, exp[k], got[k]):
            errors[k] = {"expected": exp[k], "got": got[k]}
    diag = []  # supplementary only, not scored: the time parser called directly, bypassing the detector
    for m in c["messages"]:
        if m["from"] != "me":
            try:
                w = parse(m["text"], datetime.fromisoformat(m["at"]))
                diag.append({"day": str(w.day), "hour": w.hour, "vague": w.vague, "issue": w.issue})
            except Exception as e:
                diag.append({"error": f"{type(e).__name__}: {e}"})
    out.append({"id": c["id"], "topic": c["topic"], "expected": exp, "got": got,
                "status_unrepresented": got["status"] == "open" and exp["status"] in ("confirmed", "tentative"),
                "errors": errors, "leads": len(res["leads"]),
                "message_labels": [[m["label"], m["reason"]] for m in res["messages"]],
                "time_issue": [l.get("time_issue") for l in res["leads"]], "parse_only_diagnostic": diag})

n = len(out)
g = [(r["expected"]["genuine"], r["got"]["genuine"]) for r in out]
summary = {
    "conversations": n, "fixtures_sha256": digest,
    "detection": {"TP": g.count((True, True)), "FP": g.count((False, True)),
                  "FN": g.count((True, False)), "TN": g.count((False, False))},
    "field_correct_all": {k: sum(k not in r["errors"] and not (k == "status" and r["status_unrepresented"]) for r in out)
                          for k in ("genuine", "action", "status", "time", "uncertain")},
    "status_unrepresented": sum(r["status_unrepresented"] for r in out),
    "no_scored_errors": sum(not r["errors"] for r in out),
    "fully_correct_including_status": sum(not r["errors"] and not r["status_unrepresented"] for r in out),
}
(HERE / "results.json").write_text(json.dumps({"summary": summary, "cases": out}, indent=1), encoding="utf-8")
print(json.dumps(summary, indent=1))
for r in out:
    print(r["id"], r["topic"], "| errors:", json.dumps(r["errors"]), "| status?" if r["status_unrepresented"] else "")
    print("    labels:", r["message_labels"], "issues:", r["time_issue"])
    print("    parse-only:", r["parse_only_diagnostic"])
