#!/usr/bin/env python3
"""Generate the staged structured-VEVENT replay candidate.

Nothing outside leads-demo/structured*, leads-demo/structured-package/, or
leads-demo/STRUCTURED-CANDIDATE.md is modified.

  python structured/build.py             fixtures.json -> real structured_events() -> results.json + generated/replay_data.ts
  python structured/build.py --manifest  rewrite the path/hash table in STRUCTURED-CANDIDATE.md from structured-package/
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent
ROOT = DEMO.parent
sys.path.insert(0, str(ROOT))

from appointment_leads.events import Event, StructuredTurn, structured_events  # noqa: E402


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def serialize_event(ev: Event, tz: ZoneInfo) -> dict:
    return {
        "uid": ev.uid,
        "thread": ev.thread,
        "who": ev.who,
        "state": ev.state,
        "action": ev.action,
        "day": ev.day.isoformat() if ev.day is not None else None,
        "hour": ev.hour,
        "start": ev.start(tz),
        "reason": ev.reason,
        "evidence": list(ev.evidence),
        "acknowledged": ev.acknowledged,
        "sequence": ev.sequence,
    }


def extract_vevent_meta(text: str) -> dict:
    """Extract display metadata (METHOD, UID, SEQUENCE, SUMMARY) without interpreting dates or state."""
    meta = {"method": None, "uid": None, "sequence": None, "summary": None}
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if ":" not in raw:
            continue
        left, val = raw.split(":", 1)
        prop = left.split(";", 1)[0].strip().upper()
        val = val.strip()
        if prop == "METHOD" and meta["method"] is None:
            meta["method"] = val.upper()
        elif prop == "UID" and meta["uid"] is None:
            meta["uid"] = val
        elif prop == "SEQUENCE" and meta["sequence"] is None:
            meta["sequence"] = val
        elif prop == "SUMMARY" and meta["summary"] is None:
            meta["summary"] = val
    return meta


def compute_replay(fixture: dict) -> dict:
    meta = fixture["meta"]
    tz_name = meta["tz_name"]
    owner_email = meta["owner_email"]
    tz = ZoneInfo(tz_name)
    raw_turns = fixture["turns"]

    turns_out = []
    steps_out = []
    structured_turns: list[StructuredTurn] = []
    prev_snapshot: list[dict] = []

    for idx, row in enumerate(raw_turns, start=1):
        st = StructuredTurn(
            text=row["text"],
            msg_id=row["msg_id"],
            who=row["who"],
            mine=bool(row["mine"]),
        )
        structured_turns.append(st)
        # Execute the real structured_events() function on the exact prefix up to this turn.
        events = structured_events(structured_turns, tz_name=tz_name, owner_email=owner_email)
        snapshot = [serialize_event(ev, tz) for ev in events]

        # Compute deterministic delta description purely from real returned snapshots.
        prev_by_uid = {e["uid"]: e for e in prev_snapshot}
        cur_by_uid = {e["uid"]: e for e in snapshot}
        if snapshot == prev_snapshot:
            effect = "no_change"
            affected_uid = extract_vevent_meta(row["text"])["uid"]
        else:
            changed_uids = [u for u, e in cur_by_uid.items() if prev_by_uid.get(u) != e]
            affected_uid = changed_uids[-1] if changed_uids else None
            if affected_uid and affected_uid not in prev_by_uid:
                effect = "created"
            else:
                effect = "updated"

        ve_meta = extract_vevent_meta(row["text"])
        turns_out.append({
            "step": idx,
            "msg_id": row["msg_id"],
            "at": row["at"],
            "who": row["who"],
            "mine": bool(row["mine"]),
            "label": row["label"],
            "note": row["note"],
            "text": row["text"],
            "method": ve_meta["method"],
            "uid": ve_meta["uid"],
            "sequence": ve_meta["sequence"],
            "summary": ve_meta["summary"],
        })
        steps_out.append({
            "step": idx,
            "msg_id": row["msg_id"],
            "effect": effect,
            "affected_uid": affected_uid,
            "events": snapshot,
        })
        prev_snapshot = snapshot

    return {
        "meta": {
            **meta,
            "engine": "appointment_leads.events.structured_events",
            "turn_count": len(turns_out),
            "final_event_count": len(prev_snapshot),
        },
        "turns": turns_out,
        "steps": steps_out,
        "final_events": prev_snapshot,
    }


def build() -> None:
    fixtures_path = HERE / "fixtures.json"
    fixture = load_json(fixtures_path)
    replay = compute_replay(fixture)

    results_path = HERE / "results.json"
    results_path.write_text(json.dumps(replay, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    gen_dir = HERE / "generated"
    gen_dir.mkdir(exist_ok=True)
    ts_lines = [
        "// Auto-generated by leads-demo/structured/build.py from appointment_leads/events.py.",
        "// Do not edit by hand.",
        "",
        "export type RecordedEvent = {",
        "  uid: string;",
        "  thread: string;",
        "  who: string;",
        "  state: \"tentative\" | \"confirmed\" | \"review_needed\" | \"cancelled\";",
        "  action: string;",
        "  day: string | null;",
        "  hour: number | null;",
        "  start: string | null;",
        "  reason: string;",
        "  evidence: string[];",
        "  acknowledged: boolean;",
        "  sequence: number | null;",
        "};",
        "",
        "export type RecordedTurn = {",
        "  step: number;",
        "  msg_id: string;",
        "  at: string;",
        "  who: string;",
        "  mine: boolean;",
        "  label: string;",
        "  note: string;",
        "  text: string;",
        "  method: string | null;",
        "  uid: string | null;",
        "  sequence: string | null;",
        "  summary: string | null;",
        "};",
        "",
        "export type RecordedStep = {",
        "  step: number;",
        "  msg_id: string;",
        "  effect: \"no_change\" | \"created\" | \"updated\";",
        "  affected_uid: string | null;",
        "  events: RecordedEvent[];",
        "};",
        "",
        "export type ReplayData = {",
        "  meta: {",
        "    title: string;",
        "    tz_name: string;",
        "    owner_email: string;",
        "    synthetic_only: boolean;",
        "    trust_note: string;",
        "    engine: string;",
        "    turn_count: number;",
        "    final_event_count: number;",
        "  };",
        "  turns: RecordedTurn[];",
        "  steps: RecordedStep[];",
        "  final_events: RecordedEvent[];",
        "};",
        "",
        f"export const REPLAY_DATA: ReplayData = {json.dumps(replay, indent=2, ensure_ascii=False)};",
        "",
    ]
    (gen_dir / "replay_data.ts").write_text("\n".join(ts_lines), encoding="utf-8", newline="\n")

    public_dir = HERE / "public"
    public_dir.mkdir(exist_ok=True)
    notices = [
        "Third-party code bundled in this staged candidate. These notices cover only these libraries,",
        "not the demo itself, whose licence and rights are not yet decided.",
        "",
    ]
    for name in ("react", "react-dom", "scheduler"):
        module = DEMO / "node_modules" / name
        notices += [
            f"== {name} {load_json(module / 'package.json')['version']} ==",
            (module / "LICENSE").read_text(encoding="utf-8").strip(),
            "",
        ]
    (public_dir / "NOTICES.txt").write_text("\n".join(notices), encoding="utf-8", newline="\n")

    counts = {}
    for ev in replay["final_events"]:
        counts[ev["state"]] = counts.get(ev["state"], 0) + 1
    print(
        f"generated: {len(replay['turns'])} turns, {len(replay['final_events'])} final events "
        f"({', '.join(f'{k}={v}' for k, v in sorted(counts.items()))})"
    )


def manifest() -> None:
    package = DEMO / "structured-package"
    rows = ["| Path (under `leads-demo/structured-package/`) | Bytes | SHA-256 |", "|---|---|---|"]
    for path in sorted(p for p in package.rglob("*") if p.is_file()):
        blob = path.read_bytes()
        rows.append(
            f"| `{path.relative_to(package).as_posix()}` | {len(blob)} | `{hashlib.sha256(blob).hexdigest()}` |"
        )
    doc = DEMO / "STRUCTURED-CANDIDATE.md"
    text, n = re.subn(
        r"(<!-- manifest -->\n).*?(<!-- /manifest -->)",
        lambda m: m.group(1) + "\n".join(rows) + "\n" + m.group(2),
        doc.read_text(encoding="utf-8"),
        flags=re.S,
    )
    if n != 1:
        sys.exit("manifest markers not found in STRUCTURED-CANDIDATE.md")
    doc.write_text(text, encoding="utf-8", newline="\n")
    print(f"manifest: {len(rows) - 2} files")


if __name__ == "__main__":
    manifest() if "--manifest" in sys.argv else build()
