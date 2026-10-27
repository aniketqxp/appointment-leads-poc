#!/usr/bin/env python3
"""Run the pipeline on data/raw, check it against ground truth, and export the page dataset.

  python run.py              run, write data/leads.json and data/page_data.json, compare with the page
  python run.py --sync-page  also write the dataset into web/demo_page.tsx
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from appointment_leads.page import embedded_block, page_data, ts_block, write_into  # noqa: E402
from appointment_leads.pipeline import Pipeline, evaluate  # noqa: E402

DATA = os.path.join(ROOT, "data")
PAGE = os.path.join(ROOT, "web", "demo_page.tsx")


def dump(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sync-page", action="store_true", help="write the dataset into web/demo_page.tsx")
    args = ap.parse_args()

    result = Pipeline(DATA).run()
    with open(os.path.join(DATA, "ground_truth.json"), encoding="utf-8") as f:
        mismatches = evaluate(result, json.load(f))
    result["mismatches"] = mismatches
    dump(os.path.join(DATA, "leads.json"), result)
    pd = page_data(result)
    dump(os.path.join(DATA, "page_data.json"), pd)

    labels: dict[str, int] = {}
    for m in result["messages"]:
        labels[m["label"]] = labels.get(m["label"], 0) + 1
    print(f"messages: {len(result['messages'])}  {labels}")
    print(f"leads: {len(result['leads'])}  calendar events: {len(result['calendar'])}")
    for l in result["leads"]:
        print(f"  {l['id']} {l['emoji']} {l['question']}" + ("  [cancelled]" if l["status"] == "cancelled" else ""))
    print(f"ground-truth mismatches: {len(mismatches)}")
    for x in mismatches:
        print("  " + x)

    with open(PAGE, encoding="utf-8") as f:
        tsx = f.read()
    if args.sync_page:
        with open(PAGE, "w", encoding="utf-8") as f:
            f.write(write_into(tsx, pd))
        print("page: dataset written into web/demo_page.tsx")
    else:
        same = embedded_block(tsx) == ts_block(pd)
        print("page: embedded dataset matches pipeline output" if same else
              "page: embedded dataset DIFFERS from pipeline output (run with --sync-page to update it)")
        if not same:
            return 1
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
