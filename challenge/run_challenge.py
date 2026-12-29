#!/usr/bin/env python3
"""Run the 18 challenge cases against the pipeline (read-only: works in temp copies of data/).

  python challenge/run_challenge.py            print per-case pass/fail and field diffs
  python challenge/run_challenge.py --record-postfix   write challenge/postfix_results.json (current behaviour)

challenge/baseline.json is the HISTORICAL pre-fix result (5/18) and must not be regenerated.

It never edits the detector, data/ or the page. Failing cases are expected until the detector is fixed.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from appointment_leads.pipeline import Pipeline  # noqa: E402
from cases import CASES  # noqa: E402

DATA = os.path.join(ROOT, "data")
LEAD_KEYS = ("who", "start", "end", "status", "note", "title")


def run_case(case: dict) -> dict:
    tmp = tempfile.mkdtemp(prefix="challenge_")
    try:
        d = os.path.join(tmp, "data")
        shutil.copytree(DATA, d)
        for fn in os.listdir(os.path.join(d, "raw")):
            os.remove(os.path.join(d, "raw", fn))
        for stem, payload in case["raw"].items():
            with open(os.path.join(d, "raw", stem + ".json"), "w", encoding="utf-8") as f:
                json.dump(payload, f)
        if case.get("now"):
            p = os.path.join(d, "context", "preferences.json")
            with open(p, encoding="utf-8") as f:
                prefs = json.load(f)
            prefs["now"] = case["now"]
            with open(p, "w", encoding="utf-8") as f:
                json.dump(prefs, f)
        try:
            res = Pipeline(d).run()
        except Exception as e:  # recorded as a baseline failure, not a harness crash
            return {"error": f"{type(e).__name__}: {e}"}
        return {"messages": [{"label": m["label"], "has_lead": m["lead"] is not None, "text": m["text"], "received_at": m["received_at"]}
                             for m in res["messages"]],
                "leads": [{k: l.get(k) for k in ("id", "who", "start", "end", "status", "note", "title", "question")} for l in res["leads"]]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def diff(expect: dict, actual: dict) -> list[str]:
    if "error" in actual:
        return [f"pipeline raised {actual['error']}"]
    out = []
    em, am = expect["messages"], actual["messages"]
    if len(em) != len(am):
        out.append(f"message count: expected {len(em)}, got {len(am)}")
    for i, (e, a) in enumerate(zip(em, am)):
        for k in ("label", "has_lead"):
            if e[k] != a[k]:
                out.append(f"messages[{i}].{k}: expected {e[k]!r}, got {a[k]!r}")
    el, al = expect["leads"], actual["leads"]
    if len(el) != len(al):
        out.append(f"lead count: expected {len(el)}, got {len(al)}")
    for i, (e, a) in enumerate(zip(el, al)):
        for k in LEAD_KEYS:
            if k in e and e[k] != a[k]:
                out.append(f"leads[{i}].{k}: expected {e[k]!r}, got {a[k]!r}")
    return out


def run_all() -> list[dict]:
    rows = []
    for c in CASES:
        actual = run_case(c)
        problems = diff(c["expect"], actual)
        rows.append({"id": c["id"], "area": c["area"], "note": c["note"], "expected": c["expect"], "actual": actual,
                     "passed": not problems, "diffs": problems})
    return rows


def main() -> int:
    rows = run_all()
    for r in rows:
        print(f"{r['id']} [{r['area']}] {'PASS' if r['passed'] else 'FAIL'}  {r['note']}")
        for d in r["diffs"]:
            print("    - " + d)
    n = sum(r["passed"] for r in rows)
    print(f"\nbaseline: {n}/{len(rows)} challenge cases pass on the current pipeline")
    if "--record-postfix" in sys.argv:
        out = {"kind": "post-fix results of the authored synthetic challenge set, not independent generalization",
               "passed": n, "total": len(rows), "cases": rows}
        with open(os.path.join(HERE, "postfix_results.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print("wrote challenge/postfix_results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
