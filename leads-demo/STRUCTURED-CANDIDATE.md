# Staged candidate: structured VEVENT workflow (synthetic)

**Status: staged candidate only — not approved, not deployed, does not replace `leads-demo/release-package/` or `appointments.aniketshinde.dev`.**

A self-contained static replay of the experimental `structured_events` lane in `appointment_leads/events.py` (commit `a70338c7`). All 13 turns in `leads-demo/structured/fixtures.json` are authored synthetic inputs (`@example.com`, invented clinics/people, synthetic UIDs) executed directly through `appointment_leads.events.structured_events()` by `leads-demo/structured/build.py` to produce `leads-demo/structured/results.json` and the bundled replay in `leads-demo/structured-package/`.

## Scenarios demonstrated (real `events.py` output)

| Turns | UID | Transition shown | Real returned state |
|---|---|---|---|
| `m01` | — | Free-text prose outside `VEVENT` | Ignored (0 events) |
| `m02` | `dental-001@example.com` | Inbound `REQUEST` claiming `STATUS:CONFIRMED` + `PARTSTAT=ACCEPTED` (`SEQ 0`) | `tentative` (`acknowledged=false`) |
| `m03` | `dental-001@example.com` | Valid trusted fixture `REPLY` (`mine=true`, `SEQ 0`, `PARTSTAT=ACCEPTED`) | `confirmed` (`acknowledged=true`) |
| `m04` | `dental-001@example.com` | Newer update `REQUEST` (`SEQ 1`, moved to Wed Feb 10 3:30 PM) | `tentative` (`action=reschedule`, `acknowledged=false`) |
| `m05` | `dental-001@example.com` | Stale `REQUEST` control (`SEQ 0`, out of order) | Ignored (no state or evidence change) |
| `m06`–`m07` | `tutor-002@example.com` | Inbound `REQUEST` (`SEQ 0`) -> valid trusted fixture `REPLY` (`mine=true`) | `tentative` -> `confirmed` |
| `m08`–`m09` | `physio-003@example.com` | Inbound `REQUEST` (`SEQ 0`) -> `METHOD:CANCEL` (`SEQ 1`) | `tentative` -> `cancelled` |
| `m10`–`m11` | `optom-004@example.com` | Inbound `REQUEST` (`SEQ 0`) -> conflicting duplicate `REQUEST` (same `UID` + `SEQ 0`, different time) | `tentative` -> `review_needed` (time withheld) |
| `m12`–`m13` | `vet-005@example.com` | Inbound `REQUEST` (`SEQ 0`) -> untrusted inbound `REPLY` (`mine=false`) | `tentative` -> `review_needed` (time withheld) |

## Fixture trust vs real authentication

`mine=true` in `leads-demo/structured/fixtures.json` is a simple synthetic fixture flag standing in for an owner-originated `METHOD:REPLY`. It is **not** sender authentication: there is no DKIM, S/MIME, OAuth, account access, or real mailbox/calendar verification. No messages are sent and no calendar actions are performed.

## Preserved historical results

This candidate does not invent accuracy metrics and preserves all existing records untouched:

- Approved social-invite release candidate: `leads-demo/release-package/` and `leads-demo/RELEASE.md` (untouched)
- Original UI and synthetic social-invite data: `web/demo_page.tsx` and `data/` (untouched)
- Challenge and holdout records: `challenge/` (`5/18` baseline, `18/18` post-fix) and `holdout/` (`6/16` first run, `11/16` dev retest 2) (untouched)
- Candidate-event free-text evaluation: `events_eval/` (`11/11` detected / `14/16` fully correct on separate-author threads; `0/12` fully correct on 12 new probes, `6 -> 1` confident wrong) (untouched)

## Build and check

```bash
cd leads-demo
uv run --offline --quiet --no-project --python 3.13 --with tzdata python structured/build.py
npx tsc --noEmit -p structured
npx vite build -c structured/vite.config.ts
uv run --offline --quiet --no-project --python 3.13 --with tzdata python structured/build.py --manifest
```

Or run `npm run structured` inside `leads-demo` when `python` has `tzdata` available.

## Package manifest

Serve `leads-demo/structured-package/` over HTTP; opening `index.html` directly via `file://` will not load the ES module script.

<!-- manifest -->
| Path (under `leads-demo/structured-package/`) | Bytes | SHA-256 |
|---|---|---|
| `assets/index-CWLd3GUl.js` | 178476 | `75264e89e6aed545a12719612aef9db2c667213fe940c0c3979472a3a3655d83` |
| `index.html` | 966 | `0435de615d40685bf3b0058dc821c223e43c67e2d759329b81511e400e36b180` |
| `NOTICES.txt` | 3486 | `b319eb1438d0394b5cb72c60c6cedeada8b759281d7116b26dc989ed03f95aa4` |
<!-- /manifest -->

## Reproducible source artifacts

- Fixtures: `leads-demo/structured/fixtures.json`
- Generator: `leads-demo/structured/build.py`
- Recorded `events.py` execution sequence: `leads-demo/structured/results.json`
- Deterministic tests: `tests/test_structured_candidate.py`
