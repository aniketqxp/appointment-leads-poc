"""Page export: pipeline result -> the compact dataset embedded in web/demo_page.tsx."""
from __future__ import annotations

import json
import re
from datetime import datetime

KIND = {"new_request": "ask", "reschedule": "ask", "cancellation": "cancel", "not_a_lead": "noise"}


def _h(iso: str) -> float:
    d = datetime.fromisoformat(iso)
    return d.hour + d.minute / 60


def _at(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d.strftime('%a')} {(d.hour + 11) % 12 + 1}:{d.minute:02d} {'PM' if d.hour >= 12 else 'AM'}"


def page_data(result: dict) -> dict:
    cal = [{"title": e["title"], "emo": e["emoji"], "date": e["start"][:10], "s": _h(e["start"]), "e": _h(e["end"]),
            "place": e["place"]} for e in result["calendar"]]
    leads = [{"id": l["id"], "who": l["who"], "src": l["source"], "emo": l["emoji"], "title": l["title"], "q": l["question"],
              "date": l["start"][:10] if l["start"] else None, "s": _h(l["start"]) if l["start"] else 0,
              "e": _h(l["end"]) if l["end"] else 0, "place": l["place"], "move": l["moves"]} for l in result["leads"]]
    msgs = [{"src": m["source"], "who": m["who"], "txt": m["text"], "at": _at(m["received_at"]), "lead": m["lead"],
             "kind": KIND[m["label"]]} for m in result["messages"]]
    return {"cal": cal, "leads": leads, "msgs": msgs}


def _lit(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, float):
        return str(int(v)) if v == int(v) else repr(round(v, 4))
    if isinstance(v, int):
        return str(v)
    return json.dumps(v, ensure_ascii=False)


def _rows(rows: list[dict]) -> str:
    return "\n".join("  { " + ", ".join(f"{k}: {_lit(v)}" for k, v in r.items()) + " }," for r in rows)


def ts_block(data: dict) -> str:
    return (f"const CAL: Ev[] = [\n{_rows(data['cal'])}\n];\n\n"
            f"const LEADS: Lead[] = [\n{_rows(data['leads'])}\n];\n\n"
            f"const MSGS: Msg[] = [\n{_rows(data['msgs'])}\n];\n\n")


BLOCK = re.compile(r"const CAL: Ev\[\] = \[.*?(?=const DAYS)", re.S)


def embedded_block(tsx: str) -> str:
    m = BLOCK.search(tsx)
    if not m:
        raise ValueError("data block (const CAL ... const DAYS) not found in page source")
    return m.group(0)


def write_into(tsx: str, data: dict) -> str:
    return BLOCK.sub(lambda _m: ts_block(data), tsx, count=1)
