"""Deterministic structural and behavioral tests for the staged structured VEVENT candidate.

Verifies that:
- leads-demo/structured/fixtures.json uses synthetic @example.com inputs only.
- leads-demo/structured/results.json matches real appointment_leads.events.structured_events() execution step-by-step.
- leads-demo/structured-package/ matches the exact byte sizes and SHA-256 hashes in leads-demo/STRUCTURED-CANDIDATE.md.
- leads-demo/release-package/ (the approved social-invite demo) remains byte-for-byte intact against leads-demo/RELEASE.md.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from appointment_leads.events import (  # noqa: E402
    CANCELLED,
    CONFIRMED,
    REVIEW,
    TENTATIVE,
    StructuredTurn,
    structured_events,
)

DEMO = ROOT / "leads-demo"
STRUCTURED_DIR = DEMO / "structured"
STRUCTURED_PKG = DEMO / "structured-package"
STRUCTURED_DOC = DEMO / "STRUCTURED-CANDIDATE.md"
RELEASE_PKG = DEMO / "release-package"
RELEASE_DOC = DEMO / "RELEASE.md"


def _load_build_module():
    spec = importlib.util.spec_from_file_location("structured_build", STRUCTURED_DIR / "build.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_manifest(doc_path: Path) -> list[tuple[str, int, str]]:
    text = doc_path.read_text(encoding="utf-8")
    m = re.search(r"<!-- manifest -->\n(.*?)<!-- /manifest -->", text, flags=re.S)
    assert m, f"manifest markers missing in {doc_path}"
    rows: list[tuple[str, int, str]] = []
    for line in m.group(1).strip().splitlines():
        if not line.startswith("| `"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        rel = parts[0].strip("`")
        size = int(parts[1])
        digest = parts[2].strip("`")
        rows.append((rel, size, digest))
    return rows


class StructuredCandidateTest(unittest.TestCase):
    def test_fixtures_are_synthetic_and_distinguish_fixture_trust(self):
        fixture = json.loads((STRUCTURED_DIR / "fixtures.json").read_text(encoding="utf-8"))
        meta = fixture["meta"]
        self.assertTrue(meta["synthetic_only"])
        self.assertTrue(meta["owner_email"].endswith("@example.com"))
        self.assertIn("not cryptographic sender authentication", meta["trust_note"].lower())

        emails = re.findall(r"[\w.+-]+@[\w.-]+", json.dumps(fixture))
        self.assertGreater(len(emails), 0)
        for addr in emails:
            self.assertTrue(addr.endswith("@example.com"), f"non-synthetic address found: {addr}")

    def test_results_match_actual_structured_events_execution(self):
        fixture = json.loads((STRUCTURED_DIR / "fixtures.json").read_text(encoding="utf-8"))
        recorded = json.loads((STRUCTURED_DIR / "results.json").read_text(encoding="utf-8"))
        build_mod = _load_build_module()

        recomputed = build_mod.compute_replay(fixture)
        self.assertEqual(recorded, recomputed)

        tz_name = fixture["meta"]["tz_name"]
        owner_email = fixture["meta"]["owner_email"]
        tz = ZoneInfo(tz_name)
        prefix: list[StructuredTurn] = []
        for idx, row in enumerate(fixture["turns"], start=1):
            prefix.append(
                StructuredTurn(
                    text=row["text"],
                    msg_id=row["msg_id"],
                    who=row["who"],
                    mine=bool(row["mine"]),
                )
            )
            real_events = structured_events(prefix, tz_name=tz_name, owner_email=owner_email)
            expected_snapshot = [
                {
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
                for ev in real_events
            ]
            self.assertEqual(recorded["steps"][idx - 1]["events"], expected_snapshot)

    def test_required_state_transitions_and_controls(self):
        recorded = json.loads((STRUCTURED_DIR / "results.json").read_text(encoding="utf-8"))
        steps = {s["msg_id"]: s for s in recorded["steps"]}

        def by_uid(msg_id: str) -> dict[str, dict]:
            return {e["uid"]: e for e in steps[msg_id]["events"]}

        # m01: ambiguous free text outside VEVENT -> 0 events
        self.assertEqual(steps["m01"]["events"], [])
        self.assertEqual(steps["m01"]["effect"], "no_change")

        # m02: inbound REQUEST claiming STATUS:CONFIRMED + PARTSTAT=ACCEPTED -> tentative
        d2 = by_uid("m02")["dental-001@example.com"]
        self.assertEqual(d2["state"], TENTATIVE)
        self.assertFalse(d2["acknowledged"])
        self.assertEqual(d2["start"], "2027-02-09T14:00:00-05:00")

        # m03: valid trusted fixture REPLY (mine=True) -> confirmed
        d3 = by_uid("m03")["dental-001@example.com"]
        self.assertEqual(d3["state"], CONFIRMED)
        self.assertTrue(d3["acknowledged"])

        # m04: newer SEQUENCE:1 update -> tentative (reschedule, resets acknowledged)
        d4 = by_uid("m04")["dental-001@example.com"]
        self.assertEqual(d4["state"], TENTATIVE)
        self.assertEqual(d4["action"], "reschedule")
        self.assertFalse(d4["acknowledged"])
        self.assertEqual(d4["sequence"], 1)
        self.assertEqual(d4["start"], "2027-02-10T15:30:00-05:00")

        # m05: stale SEQUENCE:0 control -> ignored completely
        self.assertEqual(steps["m05"]["effect"], "no_change")
        self.assertEqual(steps["m05"]["events"], steps["m04"]["events"])
        self.assertNotIn("m05", by_uid("m05")["dental-001@example.com"]["evidence"])

        # m07: second UID confirmed via trusted fixture REPLY
        t7 = by_uid("m07")["tutor-002@example.com"]
        self.assertEqual(t7["state"], CONFIRMED)
        self.assertTrue(t7["acknowledged"])

        # m09: METHOD:CANCEL -> cancelled
        p9 = by_uid("m09")["physio-003@example.com"]
        self.assertEqual(p9["state"], CANCELLED)
        self.assertEqual(p9["action"], "cancel")

        # m11: conflicting duplicate UID + SEQUENCE -> review_needed, time withheld
        o11 = by_uid("m11")["optom-004@example.com"]
        self.assertEqual(o11["state"], REVIEW)
        self.assertIsNone(o11["day"])
        self.assertIsNone(o11["hour"])
        self.assertIsNone(o11["start"])
        self.assertIn("conflicting duplicate", o11["reason"])

        # m13: untrusted inbound REPLY (mine=False) -> review_needed, time withheld
        v13 = by_uid("m13")["vet-005@example.com"]
        self.assertEqual(v13["state"], REVIEW)
        self.assertIsNone(v13["day"])
        self.assertIsNone(v13["hour"])
        self.assertIsNone(v13["start"])
        self.assertIn("not trusted", v13["reason"])

    def test_structured_package_matches_manifest_and_is_self_contained(self):
        self.assertTrue(STRUCTURED_PKG.is_dir(), "leads-demo/structured-package/ missing")
        manifest_rows = _parse_manifest(STRUCTURED_DOC)
        self.assertGreaterEqual(len(manifest_rows), 3)

        actual_files = sorted(
            p.relative_to(STRUCTURED_PKG).as_posix()
            for p in STRUCTURED_PKG.rglob("*")
            if p.is_file()
        )
        self.assertEqual(sorted(r[0] for r in manifest_rows), actual_files)

        for rel, expected_size, expected_sha in manifest_rows:
            blob = (STRUCTURED_PKG / rel).read_bytes()
            self.assertEqual(len(blob), expected_size, f"size mismatch for {rel}")
            self.assertEqual(hashlib.sha256(blob).hexdigest(), expected_sha, f"sha256 mismatch for {rel}")

        html = (STRUCTURED_PKG / "index.html").read_text(encoding="utf-8")
        self.assertIn("default-src 'none'", html)
        self.assertIn('name="referrer" content="no-referrer"', html)
        self.assertIn('name="robots" content="noindex, nofollow"', html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

        js_files = list((STRUCTURED_PKG / "assets").glob("index-*.js"))
        self.assertEqual(len(js_files), 1)
        bundle = js_files[0].read_text(encoding="utf-8")
        self.assertIn("dental-001@example.com", bundle)
        self.assertIn("conflicting duplicate UID with same SEQUENCE", bundle)
        self.assertIn("inbound REPLY is not trusted as owner approval", bundle)

    def test_approved_release_package_untouched(self):
        manifest_rows = _parse_manifest(RELEASE_DOC)
        actual_files = sorted(
            p.relative_to(RELEASE_PKG).as_posix()
            for p in RELEASE_PKG.rglob("*")
            if p.is_file()
        )
        self.assertEqual(sorted(r[0] for r in manifest_rows), actual_files)
        for rel, expected_size, expected_sha in manifest_rows:
            blob = (RELEASE_PKG / rel).read_bytes()
            self.assertEqual(len(blob), expected_size, f"approved release size changed: {rel}")
            self.assertEqual(hashlib.sha256(blob).hexdigest(), expected_sha, f"approved release hash changed: {rel}")


if __name__ == "__main__":
    unittest.main()
