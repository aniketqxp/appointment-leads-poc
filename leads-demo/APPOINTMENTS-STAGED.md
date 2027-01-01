# Appointment leads replay: staged on Vercel (not promoted)

The owner confirmed rights to publish this narrow, sample-only Grokbot hackathon replay. That does not cover the source
repository or a licence. `release-package/RELEASE.md` predates the confirmation and was not changed.

## IDs

| Item | Value |
|---|---|
| Team | `aniketqxps-projects` (`team_BSEzGUO22gwTJ9Px4ylzG8vS`, Hobby) |
| Project | `aniket-appointment-leads` (`prj_9xYFrdstUDvn8vzBoQItYqzQkMFs`), created for this stage |
| Deployment | `dpl_Tj1vrSdKaQ5G1M5Q8wBrWieb2JZc` |
| Deployment URL | https://aniket-appointment-leads-hqokc7fn5-aniketqxps-projects.vercel.app |
| State / target | `READY` / `production`, source `cli` |
| Git connection | none (project `link` null, deployment `gitSource` null) |

Source: commit `c3732f6cd5315345c29978d623706b89be2cbfc5`, `leads-demo/release-package/`. Bytes were read with
`git cat-file blob` into a new empty folder, `D:\Desktop\Main\Projects\appt-leads-stage-0G8QxO` (kept). No rebuild, no code
changes. Command: Vercel CLI 69.11.1, `deploy --prod --skip-domain --yes`, with `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID`
set; no `link` or `env pull`.

## Inventory and hashes

SHA-256 is local, compared with the `RELEASE.md` manifest. SHA-1 is local, compared with the file UID from
`GET /v6/deployments/{id}/files`.

| Path | Bytes | SHA-256 (= manifest) | Local SHA-1 | Vercel UID | Match |
|---|---|---|---|---|---|
| `index.html` | 951 | `89aa4c220b93da8d9a24bd12038c847621a86a45f4394cfa96c7ace1d1f36b48` | `a5b2f56474b71cfad8308c8b24f91154ec070eca` | `a5b2f56474b71cfad8308c8b24f91154ec070eca` | yes |
| `assets/index-DxSwVhKA.js` | 161852 | `ce3f6443973f7f08d3ce24f392ec9fc5ec3ec4fbe7bc243dd45eb13d6d7cd8c3` | `43febc19aea30b07372307e4d4491c4921a492b7` | `43febc19aea30b07372307e4d4491c4921a492b7` | yes |
| `NOTICES.txt` | 3477 | `855fe4fcd1e930f9301cf8314b17d6741828cecf9e79477e1428c251f03a7208` | `e1ae3b138a2a5a2316eebf58a48f3f5761005a15` | `e1ae3b138a2a5a2316eebf58a48f3f5761005a15` | yes |

The Vercel source tree holds exactly these three files. The project has one deployment.

## Domain and protection state

- Deployment `alias` is `[]` and `autoAssignCustomDomains` is false. (The record also reports `aliasAssigned: true`.)
- Vercel added the default `aniket-appointment-leads.vercel.app` to the project when it was created. It serves no
  deployment: anonymous request returns 404 `DEPLOYMENT_NOT_FOUND`.
- Default Vercel Authentication is on (`all_except_custom_domains`). The deployment URL returns 302 to anonymous requests.
- No promotion, domain, alias or protection changes; no cleanup or deletion.

## Not verified

The hosted page was not opened in a browser, and served response bytes and headers were not checked (protection was left
in place). The match above is between local files and Vercel's stored source UIDs.
