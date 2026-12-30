"""Scores the frozen set against the unmodified pipeline. results.json is the preserved first run; `--record-dev` writes dev_retest_2.json. Offline, stdlib only."""
import hashlib, json, os, shutil, sys, tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from appointment_leads.pipeline import Pipeline  # noqa: E402


def load_frozen():
    blob = Path(HERE, "fixtures.json").read_bytes().replace(b"\r\n", b"\n")
    want = Path(HERE, "FROZEN.sha256").read_text().split()[0]
    got = hashlib.sha256(blob).hexdigest()
    if got != want:
        raise SystemExit(f"frozen fixtures changed: {got} != {want}")
    return json.loads(blob)["cases"], got


def run_case(case):
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "data")
        shutil.copytree(os.path.join(ROOT, "data"), d)
        shutil.rmtree(os.path.join(d, "raw"))
        os.mkdir(os.path.join(d, "raw"))
        for stem, payload in case["raw"].items():
            with open(os.path.join(d, "raw", stem + ".json"), "w", encoding="utf-8") as f:
                json.dump(payload, f)
        try:
            res = Pipeline(d).run()
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}", "labels": {}, "leads": []}
    return {"labels": {m["key"]: m["label"] for m in res["messages"]},
            "leads": [{k: l[k] for k in ("who", "start", "status", "note", "title")} for l in res["leads"]]}


def same(field, a, b):
    if field == "start" and a and b:
        return datetime.fromisoformat(a) == datetime.fromisoformat(b)   # compare instants
    return a == b


def score_case(case, actual):
    exp, diffs, pairs, lead_diffs = case["expect"], [], [], []
    for key in sorted(set(exp["labels"]) | set(actual["labels"])):
        e, a = exp["labels"].get(key, "absent"), actual["labels"].get(key, "absent")
        pairs.append((e, a))
        if e != a:
            diffs.append(f"label {key}: expected {e}, got {a}")
    left, matched = list(actual["leads"]), []
    for e in exp["leads"]:
        cands = [l for l in left if l["who"] == e["who"]]
        hit = next((l for l in cands if same("start", e["start"], l["start"])), cands[0] if cands else None)
        if hit is None:
            lead_diffs.append(f"missed lead: {e['who']} {e['start']} {e['status']}")
            continue
        left.remove(hit)
        ok = {k: same(k, v, hit[k]) for k, v in e.items() if k != "who"}
        matched.append(ok)
        lead_diffs += [f"lead {e['who']}.{k}: expected {e[k]}, got {hit[k]}" for k, v in ok.items() if not v]
    lead_diffs += [f"spurious lead: {l['who']} {l['title']} {l['start']} {l['status']}" for l in left]
    if "error" in actual:
        diffs.append("pipeline raised " + actual["error"])
    return {"id": case["id"], "category": case["category"], "expected": exp, "actual": actual,
            "outcome_correct": not lead_diffs and "error" not in actual, "strict_pass": not diffs and not lead_diffs,
            "diffs": diffs + lead_diffs, "pairs": pairs, "matched": matched,
            "missed": sum(x.startswith("missed") for x in lead_diffs), "spurious": len(left)}


def evaluate():
    cases, digest = load_frozen()
    rows = [score_case(c, run_case(c)) for c in cases]
    pairs = [p for r in rows for p in r.pop("pairs")]
    matched = [m for r in rows for m in r.pop("matched")]
    binary = Counter(("T" if (e != "not_a_lead") == (a != "not_a_lead") else "F") + ("P" if a != "not_a_lead" else "N") for e, a in pairs)
    field = {k: [sum(m[k] for m in matched if k in m), sum(k in m for m in matched)] for k in ("start", "status", "note")}
    summary = {"cases": len(rows), "strict_pass": sum(r["strict_pass"] for r in rows),
               "outcome_correct": sum(r["outcome_correct"] for r in rows), "messages": len(pairs),
               "label_confusion": {f"{e} -> {a}": n for (e, a), n in sorted(Counter(pairs).items())},
               "actionable_binary": {k: binary[k] for k in ("TP", "FP", "FN", "TN")},
               "leads": {"matched": len(matched), "missed": sum(r["missed"] for r in rows), "spurious": sum(r["spurious"] for r in rows)},
               "matched_lead_fields_correct_of": field}
    return {"disclaimer": "Authored by the same agent that wrote the last fixes, with knowledge of the rules. Not independent generalization.",
            "fixtures_sha256": digest, "summary": summary, "cases": rows}


if __name__ == "__main__":
    out = evaluate()
    print(json.dumps(out["summary"], indent=1))
    for r in out["cases"]:
        print(r["id"], r["category"], "PASS" if r["strict_pass"] else ("outcome-ok" if r["outcome_correct"] else "FAIL"))
        for d in r["diffs"]:
            print("    - " + d)
    if "--record-dev" in sys.argv:    # results.json (first run) is never rewritten
        out["label"] = "DEVELOPMENT retest: rules were changed after seeing this set. Not an independent evaluation."
        with open(os.path.join(HERE, "dev_retest_2.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1, ensure_ascii=False)
            f.write("\n")
