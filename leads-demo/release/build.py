#!/usr/bin/env python3
"""Generate the release-candidate page source. Nothing outside leads-demo/ is modified.

  python release/build.py             renamed fixtures -> real pipeline -> release/generated/demo_page.tsx
  python release/build.py --manifest  rewrite the path/hash table in RELEASE.md from release-package/
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1]
ROOT = DEMO.parent
sys.path.insert(0, str(ROOT))
from appointment_leads.page import page_data, write_into  # noqa: E402
from appointment_leads.pipeline import Pipeline, evaluate  # noqa: E402

# Real or familiar place and business names (and the owner's first name) -> made-up ones. Longest forms first.
RENAMES = [
    ("maplegrove-dental", "tinderfern-dental"), ("Maple Grove Dental", "Tinderfern Dental"), ("maple grove", "Tinderfern"),
    ("northside-school", "bramblet-school"), ("Northside", "Bramblet"),
    ("parcel-express", "quillpost-courier"), ("Parcel Express", "Quillpost Courier"),
    ("Paws & Whiskers", "Snout & Sprocket"), ("RideCycle", "Pedalquist"), ("Cafe Lumen", "Cafe Vesperoot"),
    ("Khao Thai", "Quibble Kitchen"), ("Boulderhaus", "Cragmallow"), ("Fade Factory", "Snipwell"),
    ("Liberty Village", "Brassmoth Yard"), ("the Annex", "Plumwhistle Court"), ("the Junction", "Cobblewick"),
    ("the Danforth", "Pellow Row"), ("Danforth", "Pellow Row"), ("Ossington", "Zimmel Yard"),
    ("King West", "Orlo Market"), ("King St", "Vellum Lane"), ("Cherry Beach", "Gullmint Shore"),
    ("Roncesvalles", "Hazelquay"), ("Mississauga", "Wrenfield"), ("Leslieville", "Marlowfen"),
    ("Dundas West", "Tallowgate"), ("Aniket", "Sam"),
]

# Service names -> neutral channel kinds: (new key, label).
CHANNELS = {"gmail": ("mail", "Email"), "outlook": ("mail2", "Second email"), "instagram": ("photo", "Photo-app message"),
            "messenger": ("chat", "Chat app"), "whatsapp": ("phone", "Phone chat"), "discord": ("group", "Group chat"),
            "imessage": ("text", "Text message")}

# Authored for this release: one neutral colour, generic objects, no service's shape or palette.
ICONS = '''const BRAND: Record<string, [string, string]> = { %s };'''
LOGO = '''function Logo({ src, size }: { src: string; size?: number }) {
  const s = size ?? 30;
  const glyph: Record<string, string> = {
    mail: "M7 10h18v13H7z M7 12l9 6 9-6",
    mail2: "M7 13h18v11H7z M7 15l9 5 9-5 M10 9h12",
    photo: "M7 8h18v16H7z M9 21l5-6 4 4 3-3 3 4 M20 12h1",
    chat: "M6 8h14v10h-9l-5 4z M23 13h3v9l-4-3h-8",
    phone: "M10 6h12v20H10z M15 22h2 M13 11h6 M13 15h4",
    group: "M13 9h6v6h-6z M6 19h6v6H6z M20 19h6v6h-6z M16 15v2 M9 19v-2h14v2",
    text: "M7 8h18v13H15l-6 4v-4H7z M11 12h10 M11 16h7",
  };
  return (
    <svg width={s} height={s} viewBox="0 0 32 32" style={{ flex: "0 0 auto", display: "block" }} aria-label={BRAND[src]?.[1] ?? "Message"} role="img">
      <rect width={32} height={32} rx={9} fill="#475569" />
      <path d={glyph[src] ?? glyph.text} fill="none" stroke="#FFFFFF" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
'''


def rename(text: str) -> str:
    for old, new in RENAMES:
        text = re.sub(re.escape(old), lambda m: new.lower() if m.group(0).islower() else new, text, flags=re.I)
    return text


def rename_tree(node, key: str = ""):
    if isinstance(node, dict):
        return {k: rename_tree(v, k) for k, v in node.items()}
    if isinstance(node, list):
        return [rename_tree(v, key) for v in node]
    if not isinstance(node, str):
        return node
    if key == "data":  # Gmail body parts are base64url
        body = base64.urlsafe_b64decode(node + "=" * (-len(node) % 4)).decode("utf-8")
        return base64.urlsafe_b64encode(rename(body).encode("utf-8")).decode("ascii").rstrip("=")
    return rename(node)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def neutral_channels(data: dict) -> dict:
    for row in data["leads"] + data["msgs"]:
        row["src"] = CHANNELS[row["src"]][0]
    return data


# Release-only edits to the page: the playback label (the input is recorded) and keyboard opening of cards and the Bin.
PAGE_EDITS = [
    ('"▶ Live demo"', '"▶ Play replay"'),
    ('"Play the live demo"', '"Play replay"'),
    ('<div style={{ flex: 1, minWidth: 0, fontSize: 17, lineHeight: "24px", color: C.ink }}>',
     '''<div role="button" tabIndex={0} aria-expanded={open === l.id}
              onClick={(e) => { if (e.detail === 0) setOpen(open === l.id ? "" : l.id); }}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setOpen(open === l.id ? "" : l.id); } }}
              style={{ flex: 1, minWidth: 0, fontSize: 17, lineHeight: "24px", color: C.ink }}>'''),
    ('onClick={() => setShowBin(true)}>',
     'role="button" tabIndex={0} onClick={() => setShowBin(true)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setShowBin(true); } }}>'),
]


def build() -> None:
    source = ROOT / "data"
    with tempfile.TemporaryDirectory() as tmp:
        for path in source.rglob("*.json"):
            target = Path(tmp) / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(rename_tree(load(path)), ensure_ascii=False), encoding="utf-8")
        result = Pipeline(tmp).run()
        mismatches = evaluate(result, load(Path(tmp) / "ground_truth.json"))
    if mismatches:
        sys.exit("renamed fixtures disagree with ground truth: " + "; ".join(mismatches))
    data = page_data(result)
    if data != rename_tree(page_data(Pipeline(str(source)).run())):
        sys.exit("renaming changed something other than names")

    tsx = write_into((ROOT / "web" / "demo_page.tsx").read_text(encoding="utf-8"), neutral_channels(data))
    brand = ICONS % ", ".join(f'{k}: ["#475569", "{label}"]' for k, label in CHANNELS.values())
    tsx, a = re.subn(r"^const BRAND:.*$", lambda _m: brand, tsx, count=1, flags=re.M)
    tsx, b = re.subn(r"^function Logo\(.*?^\}\n", lambda _m: LOGO, tsx, count=1, flags=re.M | re.S)
    if (a, b) != (1, 1):
        sys.exit("could not find BRAND/Logo in web/demo_page.tsx")
    for old, new in PAGE_EDITS:
        if tsx.count(old) != 1:
            sys.exit("page edit target not found exactly once: " + old)
        tsx = tsx.replace(old, new)
    out = DEMO / "release" / "generated" / "demo_page.tsx"
    out.parent.mkdir(exist_ok=True)
    out.write_text(tsx, encoding="utf-8", newline="\n")

    package_dir = DEMO / "release" / "public"
    package_dir.mkdir(exist_ok=True)
    notices = ["Third-party code bundled in this package. These notices cover only these libraries,",
               "not the demo itself, whose licence and rights are not yet decided.", ""]
    for name in ("react", "react-dom", "scheduler"):
        module = DEMO / "node_modules" / name
        notices += [f"== {name} {load(module / 'package.json')['version']} ==",
                    (module / "LICENSE").read_text(encoding="utf-8").strip(), ""]
    (package_dir / "NOTICES.txt").write_text("\n".join(notices), encoding="utf-8", newline="\n")
    print(f"generated: {len(data['msgs'])} messages, {len(data['leads'])} cards, {len(data['cal'])} calendar entries, 0 mismatches")


def manifest() -> None:
    package = DEMO / "release-package"
    rows = ["| Path (under `leads-demo/release-package/`) | Bytes | SHA-256 |", "|---|---|---|"]
    for path in sorted(p for p in package.rglob("*") if p.is_file()):
        blob = path.read_bytes()
        rows.append(f"| `{path.relative_to(package).as_posix()}` | {len(blob)} | `{hashlib.sha256(blob).hexdigest()}` |")
    doc = DEMO / "RELEASE.md"
    text, n = re.subn(r"(<!-- manifest -->\n).*?(<!-- /manifest -->)", lambda m: m.group(1) + "\n".join(rows) + "\n" + m.group(2),
                      doc.read_text(encoding="utf-8"), flags=re.S)
    if n != 1:
        sys.exit("manifest markers not found in RELEASE.md")
    doc.write_text(text, encoding="utf-8", newline="\n")
    print(f"manifest: {len(rows) - 2} files")


if __name__ == "__main__":
    manifest() if "--manifest" in sys.argv else build()
