# D1 Cutover: retro (2026-12-12)

v2 serves `https://caf-home.tailf901d2.ts.net` since **2026-12-12 16:38 UTC (22:08 IST)**. v1 is stopped, with its data kept. The plan and the step-by-step evidence are in [D1-plan](D1-plan.md) (see "Cutover log"); the procedure is in the [runbook](../owner/d1-runbook.md).

## Delivered
- **L0:** `GET /api/ready` (API **1.4.0**, additive), and the `caf2 serve` proxy options.
- **Lane A:**
  - one `linux/amd64` image (`castudy2:<version>`): API plus `web/dist`, uid 10001, read-only root filesystem, health check
  - `deploy/compose.yml`, `scripts/release_bundle.py` (build and verify, stdlib-only verify)
  - the smoke test `scripts/smoke_image.sh`
  - the `release-bundle.yml` workflow, run on a pushed `castudy2-v*` tag
- **Lane B:** `caf2 snapshot create | verify | restore`. Snapshots record the Postgres server version, and restore refuses an older server.
- **Lane C:** `deploy/castudy2-host` (`prepare`, `load`, `restore`, `start`, `stage`, `verify-recovery`, `activate`, `rollback`, `backup`, `status`, all with `--dry-run`), the systemd units and timer, and the owner runbook.
- **Lane D (O6):**
  - no source page shows or is fetched during a running mock; the result page shows them
  - a clicked question scrolls into view
  - one label rule, so "QMCQ" no longer appears
- **On caf-home:**
  - release **0.1.2** (`bc1bc8b`), restored from the dev-DB snapshot `castudy2-snapshot-20261212T082041Z-c065101`, plus a fresh v1 import
  - Serve `/` → `127.0.0.1:8800`
  - `castudy2.service` and `castudy2-backup.timer` (04:17 IST daily, 14 days kept)

## Exit criteria
| # | Result |
|---|---|
| 1 Checks | After lanes A–D: integrated with every check. After the two fix commits (`bc1bc8b`, deploy only): ruff, format, strict mypy, full pytest (552 passed, 8 skipped), shellcheck (via `uvx shellcheck-py`). The web code is unchanged since lane D's merge. |
| 2 Image | CI builds `linux/amd64` and passes the smoke test (ready, `/`, one PyMuPDF render, uid 10001, read-only root). Listing the image on caf-home: 0 `*.pdf`, no `/app/data`. **597 MB** of layers against the 600 MB limit. |
| 3 Bundle | 0.1.1 failed `load` (see below). 0.1.2 passed `verify` on caf-home (hash, manifest, platform, image ID) and loaded. |
| 4 Snapshot round trip | Laptop: `create` and `verify`. caf-home: `restore` (every count matched, head `0005_study_api`), then `verify-recovery` (22 tables, 560 blobs, trial restore matched). |
| 5 Coexistence | During staging, v1's three containers stayed up and v1 still answered on `/` (443 → 8788). v2 used only 8800 and 8443, its own Compose project, network and paths. |
| 6 Staging | The owner signed in with Google at `:8443`. The logs show 200s for Today, Settings, calendar, library, attention, mocks and progress, a source page (`documents/60/pages/15`), practice, and an attempt (201). No 5xx. |
| 7 v1 import | A fresh export of user 1: 93 user rows, 7,061 nodes. Import: 0 new, all 93 already present (carried over in the snapshot), count check ok, verifier **0 mismatches**. |
| 8 Recovery first | Final v1 backup `caf_20261212_163506_941796_f431be31` (encrypted, verified by v1). `verify-recovery` passed at 16:34 UTC, after the restore at 16:21. |
| 9 Activation | `/` → v2. The owner signed out (204) and signed in again through the main URL's Auth0 callback. |
| 10 v1 stopped, kept | `caf.service` is inactive, `caf-watch` and `caf-backup` are disabled, and v1's containers exited cleanly. `/opt/caf` has 2,590 files (96 MB) and every encrypted backup is present. **Gap:** no "before" sizes were taken, and `/srv/caf/{backups,data,postgres}` are unreadable to `cafdeploy`. Rollback is dry-run tested by lane C, and the receipt records the previous Serve target and timers. |
| 11 Backups | First run: `castudy2-snapshot-20261212T164047Z-nogit`, verified, encrypted with v1's recipient. |
| 12 No leaks | No secret in git or the bundle, and the image holds no ICAI material. **Finding:** uvicorn's access log records the OAuth `code` and `state` of `/api/auth/callback` (one-time and already exchanged, but they shouldn't be logged). |
| 14 Mock answer pages | Lane D's browser specs (no `/pages/` request while a mock is open). |
| 13 Docs | This retro, the runbook (corrected as run), the README row, the 2.0 plan. |

## What went wrong, and what we learned
- **Image IDs differ by image store.** CI's Docker (classic store) records the config digest. caf-home's Docker 29 uses the containerd store, where `docker image inspect .Id` is the OCI manifest digest. Neither the laptop nor CI could show this, so 0.1.1 failed only on the real host.
  - Fix: `verify` accepts a manifest digest only when `image.tar`'s index lists it and its config is the recorded `image_id`. `load` records the ID the host reports.
  - Lesson: verify on the target host's Docker before the cutover evening, for example in a read-only spike that loads an image.
- **v1 had grown a second active user** (another Google account, 2026-11-05, 3 progress rows), so the export refused to choose. User 1 (the owner, same OIDC subject as the v2 account) was exported. The other account wasn't migrated (more users is a non-goal); its rows stay in v1's kept data.
- **The import dry run crashed writing its report** to the image's read-only root. It had already rolled back. The runbook now passes `--report` for the dry run.
- **A staging tab couldn't sign out after step 18.** Production accepts writes only from `PUBLIC_BASE_URL`, and cookies are shared across ports, so `:8443` stayed signed in but read-only. The runbook now ends staging with `tailscale serve --https=8443 off` (step 21).
- **v1's plaintext backups are unreadable to `cafdeploy`** (uid 10001, 0700). The runbook's `ls` there showed nothing, so `activate` was given the encrypted backup instead, which it already accepted.

## Follow-ups
- Runbook step 21 done by the owner on 2026-12-12: the `:8443` listener is off, and only `/` on 443 → v2 remains.
- Redact the query string of `/api/auth/callback` in access logs (exit 12 finding).
- Snapshots made in the image are named `…-nogit`: pass the release revision from the receipt.
- Image headroom is 3 MB under the 600 MB limit. Look at the 409 MB layer (Python dependencies) before it grows.
- Record before/after sizes of `/srv/caf` with sudo, if exit 10 is to be exact (`sudo du -s /srv/caf/*`). Nothing writes there while v1 is stopped.
- v1's second account stays in v1's archive and is not migrated (owner, 2026-12-12).
- Next stage: **R1** revision sheets (AFM first).
