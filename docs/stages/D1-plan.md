# D1 Cutover: plan

Status: **draft 2026-12-12; the owner decided O1–O3 and O6 on 2026-12-12** (O4 and O5 take the recommended option unless the owner objects). **Approved by the owner 2026-12-12** ("work at it and get it done"). S1–S3 ran the same day (results below). S4–S6 ran on the laptop, read only (results below).

## Inputs
- [2.0 plan](../2.0-plan.md), "Deploy" and "Known uncertainties":
  - a release bundle and a `caf-host`-style install on caf-home, with a recovery snapshot first
  - import the v1 data, then signed-in acceptance
  - stop v1's containers and keep its data
  - exit: the recovery snapshot's restore is verified before activation, then a signed-in browser acceptance on caf-home
- [B4 retro](B4-retro.md), "Production inputs for D1" (read only on caf-home, 2026-12-06):
  - v1 is at `https://caf-home.tailf901d2.ts.net`, where Tailscale Serve sends `/` to `127.0.0.1:8788`
  - the host has Docker 29.9 and Compose v5.6, 307 GB free disk, 12 GB available memory and 12 CPUs
  - v1 runs under `caf.service`, in `/opt/caf` and `/srv/caf`, with backup and watch timers
  - Auth0: the v2 callback is `/api/auth/callback`, separate from v1's
  - production environment variables, and serving bound to `127.0.0.1` behind Serve
- [F12 polish retro](F12-polish-plan.md#retro-2026-12-11): the app is feature-complete for cutover. Its open follow-ups are listed there; the mock answer-page leak is the only one that matters under exam conditions (see non-goals).
- v1's ops, read for reuse (read only): `compose.production.yml`, `deploy/` (`caf-host`, `install-host.sh`, `upgrade-host.sh`, `backup-host.sh`, `caf.service`, timers), and `docs/Application_releases.md`. v1's backup script says its database restore "has not been proven". D1 must prove v2's.

## Scope
1. **Image:**
   - one OCI image of v2, holding the API and the built `web/dist`
   - non-root, read-only root filesystem, and a health check
   - built for caf-home's architecture (`linux/amd64`)
   - code only: no ICAI material in the image, ever
2. **Release bundle:** the image `.tar`, plus a `manifest.json` (version, git commit, image ID, platform, API version and migration head) and a `.sha256`. It's verified on caf-home before loading.
3. **Content and account snapshot:** `caf2 snapshot create | verify | restore`.
   - It holds a `pg_dump` of the `castudy` schema (content, plus the owner's account, settings, plan and study log), the blob store, and a manifest with row counts and SHA-256s.
   - `verify` restores into a disposable Postgres and compares every count and hash.
   - It moves from the laptop to caf-home over the tailnet (`scp`), never through GitHub.
4. **Host install (coexisting with v1):**
   - Compose project `castudy2`, in `/opt/castudy2` and `/srv/castudy2/{postgres,data,backups}`
   - its own `postgres:16` container on an internal network
   - the app on `127.0.0.1:8800`
   - `castudy2.service`, and `/etc/castudy2/compose.env` (mode 0600, written by the owner)
   - nothing shared with v1's project, paths, ports, networks or volumes
5. **Staging:** Tailscale Serve sends `:8443` to `127.0.0.1:8800`. The owner signs in there and accepts it while v1 still serves `/`.
6. **v1 data:**
   - a fresh read-only export at cutover (`scripts/v1_export.py`, run by the owner as in B4)
   - imported with `caf2 import-v1`, which is idempotent through `import_record`
   - verified with the existing verifier
7. **Recovery and activation:**
   - Before the switch: a final v1 snapshot (v1's own `caf-host backup`), and a v2 snapshot restored into a scratch container on caf-home with every count and hash matching.
   - Then Serve sends `/` to `8800`.
8. **v1 stopped, data kept:** `caf.service` stopped, and its watch and backup timers disabled. `/srv/caf`, `/opt/caf`, the images and the encrypted backups stay. Rollback is one documented step.
9. **v2 backups:**
   - a daily `castudy2-backup.timer` (dump plus blob manifest), kept 14 days
   - encrypted with `age` when a recipient file exists, as v1 does
   - `caf2 snapshot verify` runs on each new backup weekly

## Non-goals
- Automatic deploys from CI.
- Tailscale Funnel or any public exposure.
- More users.
- ICAI downloads or ingest on caf-home: content keeps being built on the laptop and shipped as snapshots.
- R1.
- The F12 follow-ups, except as noted below.

**The mock answer-page leak:** during a mock, the source page shown is the Suggested Answers PDF. It's not a cutover blocker, but should be fixed before the owner relies on mocks in production. It's proposed as a separate small stage, or a lane here if O6 says so.

## Contracts (frozen in L0)
- **Runtime environment:** all variables from `castudy/settings.py`, as `CASTUDY_*`.
  - Production sets `ENV=production`, `PUBLIC_BASE_URL=https://caf-home.tailf901d2.ts.net` (staging: `:8443`), `OIDC_*`, `AUTH_ALLOWED_EMAILS`, `DATABASE_URL`, `BLOB_ROOT=/srv/castudy2/data/blobs`, `CACHE_ROOT=/srv/castudy2/data/cache` and `WEB_DIST=/app/web/dist`.
  - Secrets live only in `/etc/castudy2/compose.env`. Agents never read or write that file.
- **Health:** a new `GET /api/ready` (an unauthenticated 200 once the database answers and the migration head matches). API **1.4.0**, additive.
- **Serving:** `caf2 serve --host 127.0.0.1 --port 8800 --proxy-headers --forwarded-allow-ips <docker networks>`.
  - Cookies are already `Secure` when `env=production`.
  - "Today" is already fixed to Asia/Kolkata in code. The image needs `tzdata`.
- **Snapshot format, `castudy2-snapshot-<UTC stamp>-<commit>/`:** `db.dump` (`pg_dump -Fc -n castudy`), `blobs.tar` (by SHA-256), and `manifest.json`.
  - The manifest holds: format version, created time, git commit, Alembic head, per-table row counts, `db.dump` SHA-256, blob count, total bytes, and a SHA-256 of the sorted blob list.
- **Bundle format:** `castudy2-<version>-<platform>.tar.gz` and `.sha256`. Inside: `image.tar`, `manifest.json` and `compose.yml`.
- **Host layout:** `/opt/castudy2/releases/<version>/`, plus `current` as a symlink, and `/srv/castudy2/{postgres,data/{blobs,cache},backups}`.
  - The host keeps a receipt in `/srv/castudy2/installation.json`, recording the version, image ID, snapshot restored and time.
- **Ports:**
  - v1: `127.0.0.1:8788` (unchanged)
  - v2: `127.0.0.1:8800`
  - Serve staging: `:8443`
  - Postgres: not published

## Lanes (after L0)
| Lane | Owns | Model |
|---|---|---|
| L0 (integrator) | Contracts above, `/api/ready` and its test, API 1.4.0, the `serve` proxy options | — |
| A Image and bundle | `Dockerfile`, `.dockerignore`, `deploy/compose.yml`, `scripts/release_bundle.py` (build, verify), a CI job that builds the image for caf-home's platform on manual dispatch (O2), plus a smoke test: run the image against a disposable Postgres and get 200 from `/api/ready` and `/` | Sonnet |
| B Snapshot | `castudy/ops/snapshot.py`, the `caf2 snapshot create\|verify\|restore` commands, tests on a disposable database (round trip, a tampered blob fails, a count mismatch fails, a wrong Alembic head refuses) | Sonnet |
| D Mock answer pages (O6) | `web/src/pages/mocks/*`: no source page during a running mock; the source pages appear on the result page. Plus browser specs, and a check that no `/pages/` request is made while the mock is open. Also two small fixes from the F12 follow-ups in the same files: a clicked question scrolls into view, and the "QMCQ" label. | Sonnet |
| C Host scripts | `deploy/castudy2-host` (`install`, `stage`, `activate`, `rollback`, `backup`, `status`), systemd units and timers, and `docs/owner/d1-runbook.md`. Adapted from v1's `deploy/`, smaller and without v1's many roles, with shellcheck and dry-run tests | Sonnet |

Lanes A, B and D don't touch each other's files. C codes against A's bundle format and B's command names, both frozen in L0.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|---|
| U1 | caf-home's CPU architecture | Wrong image platform | Answered by v1's records: `docs/Host_preflight.md` observed **Ubuntu 26.04, amd64**, 12 threads, about 16 GB RAM. v1's release workflow builds `linux/amd64`. S1 reconfirms with `uname -m`. | — | — |
| U2 | Who can change Tailscale Serve and systemd on caf-home (`cafdeploy` may lack sudo) | Agent can't stage or activate | S2: `sudo -n true`, `tailscale serve status` (read only) | The owner runs the `stage` and `activate` steps from the runbook | O1 |
| U3 | Port 8800 and 8443 free; v1 timers' schedule | Clash during staging | S3: `ss -ltn`, `systemctl list-timers` (read only) | Pick other ports in L0 | O1 |
| U4 | Laptop can't build amd64 images (Colima is aarch64; buildx is installed at `/opt/homebrew/bin/docker-buildx` but has no QEMU) | No image | S4 (done): v1 built its production amd64 bundles in GitHub Actions, and v2's CI already runs on `ubuntu-24.04` | Build on caf-home from a source tarball | O2 |
| U5 | Snapshot size and transfer time | Slow cutover | S5 (done): the dev DB is 132 MB, the blobs 646 MB, and page renders (`data/cache`, 546 MB) are rebuilt on demand, not shipped | — | — |
| U6 | Restore fidelity (sequences, Alembic version, schema-only objects) | Prod drifts from dev | Lane B's round-trip test, then `verify` on caf-home before activation | Plain SQL dump | — |
| U7 | PyMuPDF rendering in a slim Linux image (fonts, wheels) | Source pages render differently | Lane A's smoke test renders one page and compares its PNG size and dimensions with the laptop's | Add `fonts-dejavu` | — |
| U8 | v1 data changed since the 2026-12-06 export | Lost notes or progress | A fresh export at cutover; the importer is idempotent | Manual diff of the two exports | O3 |
| U9 | Other accounts in the dev DB would be copied to prod | Junk accounts in prod | S6 (done, read only, 2026-12-12): the dev DB holds **one account**, the owner's (Google, created 2026-12-06), with all 5,268 plan entries, 1 study log and 4 mocks (3 imported from v1, plus the exit 12 mock). Browser tests use disposable databases. | — | — |

## Spikes
- **S1–S3 (done 2026-12-12, read only, as `cafdeploy`):**
  - **System:** `x86_64`, Ubuntu 26.04 LTS.
  - **sudo:** `sudo -n true` asks for a password. `cafdeploy` is in the `sudo` and `docker` groups but has no passwordless sudo. Tailscale has no operator set, and user lingering is off.
  - **Serve:** `https://caf-home.tailf901d2.ts.net (tailnet only)` sends `/` to `http://127.0.0.1:8788`.
  - **Listening:** 22, 127.0.0.1:8788 (v1), 127.0.0.1:631, DNS, and tailscale0:443. **8800 and 8443 are free.**
  - **Timers:** `caf-watch.timer` runs hourly, and `caf-backup.timer` daily at about 03:35 IST.
  - **Disk:** 306 GB free on `/`. **Memory:** 14 GiB, 12 GiB available.
  - **Docker:** `caf-web-1`, `caf-worker-1` and `caf-db-1` are up and healthy. Compose v5.6.0. `jq` and `age` are present; `uv` is not (not needed, since everything runs in the image).
  - **Ownership:** `/srv` and `/opt` belong to root, while `/srv/caf` and `/opt/caf` belong to `cafdeploy`. `/etc/caf` (root:cafdeploy, 0750) holds `compose.env` and `backup-recipient.txt`.
  - **Consequence:** **one owner `sudo` step, `castudy2-host prepare`.** It creates `/srv/castudy2` and `/opt/castudy2` (owned by `cafdeploy`) and `/etc/castudy2` (root:cafdeploy, 0750), installs the systemd units, and runs `tailscale serve` for staging. Activation and rollback also need `sudo` (Serve and units). Everything else runs as `cafdeploy` through Docker. Backups reuse `/etc/caf/backup-recipient.txt` when the owner copies it to `/etc/castudy2/`.
- **S4 (done):** this laptop (Colima, aarch64) can't build amd64 images without adding QEMU. v1 built its production `linux/amd64` bundles in GitHub Actions (`release-bundle.yml` on `ubuntu-24.04`). Its local arm64 bundle was only a test.
- **S5 (done):** a snapshot is about 780 MB before compression. Page renders are left out.
- **S6 (done):** one account in the dev DB, the owner's. A dev-DB snapshot carries nothing else.

## Owner decisions
**Taken 2026-12-12:**
- **O1:** an agent may run the read-only S1–S3 session, once the owner says caf-home is reachable. It isn't reachable now.
- **O2 (a):** GitHub Actions.
- **O3 (a):** a dev-DB snapshot plus a fresh v1 import.
- **O6 (a):** lane D in this stage.
- **O4 and O5:** recommended (a) by default.

- **O1 Read-only SSH for S1–S3.**
  - **(a, recommended)** Allow one read-only session as `cafdeploy`, with exactly the commands above.
  - (b) The owner runs them and pastes the output.
- **O2 Where the image is built.**
  - **(a, recommended)** A GitHub Actions job on manual dispatch builds for caf-home's platform and keeps the bundle as a 7-day artifact. It's code only, so the public repo is fine.
  - (b) Add QEMU to Colima and build on the laptop (a tooling change).
  - (c) Build on caf-home from a source tarball (needs internet and Node there).
- **O3 What production starts from.**
  - **(a, recommended)** A snapshot of the dev DB: content, plus your account, settings, the applied plan and today's marks. Then a fresh v1 export imported on top.
  - (b) Content only. You redo your settings and the draft in production.
- **O4 Staging first.**
  - **(a, recommended)** v2 on `:8443` beside v1 for your signed-in acceptance, then switch `/`.
  - (b) Switch `/` directly after the restore check.
- **O5 v1 after cutover.**
  - **(a, recommended)** Take a final v1 snapshot, stop `caf.service`, and disable `caf-watch` and `caf-backup` (a backup of a stopped database fails nightly). Keep every file, image and backup.
  - (b) Keep v1 running on another Serve port for a while.
- **O6 The mock answer-page leak.**
  - **(a, recommended, chosen)** Fix it as a small lane D in this stage, before the owner relies on mocks in production: hide the source page during a running mock, and show it on the result page.
  - (b) A separate stage after D1.

**Owner-only steps** (in the runbook, never done by agents):
- Add the Auth0 Allowed Callback URLs (`https://caf-home.tailf901d2.ts.net/api/auth/callback`, and the `:8443` one).
- Write `/etc/castudy2/compose.env`.
- Any `sudo` the S2 spike shows `cafdeploy` lacks (units, Serve).
- Run `scripts/v1_export.py` on caf-home.
- Give the final go for `activate`.

## Exit criteria
| # | Criterion | Evidence |
|---|---|---|
| 1 | Every check | ruff, format, strict mypy, pytest, and the web checks with full Playwright, after each merge, plus shellcheck on `deploy/` |
| 2 | The image | It builds for caf-home's platform, runs as non-root with a read-only root filesystem, has no `data/` or `*.pdf` inside (checked by listing the image), passes the smoke test (`/api/ready`, `/`, one source page renders), and is within 600 MB |
| 3 | The bundle | `verify` passes on caf-home (hash, manifest, platform, image ID) before `docker load` |
| 4 | The snapshot round trip | `create` on the laptop, then `verify` (laptop) and `restore` plus `verify` on caf-home. Every table count and the blob-list hash match, and the Alembic head matches the image. |
| 5 | Coexistence | During staging, v1 still answers on `/` with no change to its containers, volumes or ports (`docker ps` and `ss` before and after) |
| 6 | Staging acceptance | The owner signs in at `:8443` with Google (Auth0) and checks Today, a source page, practice, the calendar and Settings. The integrator watches read only in Claude in Chrome. |
| 7 | The v1 import | The fresh export imports and the verifier reports 0 mismatches. The counts are recorded. |
| 8 | Recovery before activation | A final v1 snapshot exists. A v2 snapshot taken on caf-home is restored into a scratch container and verified, before `activate`. |
| 9 | Activation | `/` serves v2, and the owner signs in at `https://caf-home.tailf901d2.ts.net`, with the same checks as exit 6 |
| 10 | v1 stopped, kept | `caf.service` is inactive and its timers are disabled. `/srv/caf` and `/opt/caf` are unchanged (sizes and file count before and after). `rollback` is documented and dry-run tested. |
| 11 | Backups | The first `castudy2-backup` run produces a snapshot that `verify` accepts, encrypted if a recipient exists |
| 12 | No secrets or ICAI material leak | No secret in git, logs, the bundle or CI artifacts, and no PDF or `data/` in the image or the repo |
| 14 | The mock answer pages (O6) | During a running mock, no source page shows and none is fetched. The result page shows them. A clicked question scrolls into view, and "QMCQ" no longer appears. |
| 13 | Docs | The runbook, the retro, the README row, and the 2.0 plan's D1 marked done |

## Rough size
- L0: half a day.
- Lanes A, B, C and D: about a day each, in parallel. A, B and D don't need caf-home. C's scripts can be written and dry-run tested before S1–S3, then adjusted.
- Staging, import, recovery and activation: half a day with you present, because several steps are yours.
- Branch: `d1-cutover`, merged into `v2`.

## Cutover log (2026-12-12)
- **Steps 1–8:** the owner did steps 1–6 and 8. The 0.1.1 bundle failed `load`: caf-home's Docker 29 uses the containerd image store, where the image ID is the OCI manifest digest, not the config digest CI records. Fixed in `bc1bc8b` (verify accepts the manifest digest only when `image.tar`'s index lists it with the recorded config; `load` records the ID the host reports). Bundle **0.1.2** (tag `castudy2-v0.1.2`, CI smoke test passed) loaded; `current` → `releases/0.1.2`.
- **Step 9 (exit 4, caf-home half):** the snapshot `castudy2-snapshot-20261212T082041Z-c065101` (Postgres 160016) was restored into `postgres:16.16-bookworm`. Head `0005_study_api`, every count matches, and 3 auth sessions and 9 login transactions were cleared.
- **Steps 10–12 (exits 5, 6):** v2 is healthy on `127.0.0.1:8800`, API 1.4.0. Serve: 443 `/` → 8788 (v1), 8443 → 8800 (v2). The owner signed in with Google at `:8443`. Logs show 200s for Today, Settings, calendar, library, attention, mocks and progress, a source page (`documents/60/pages/15`), practice and an attempt (201), and no 5xx. v1's three containers stayed up and unchanged.
- **Steps 13–14 (exit 7):** v1 now has 2 active users. User 1 is the owner (same Google subject as the v2 account, counts unchanged since B4). User 2 is another Google account (created 2026-11-05, 3 progress rows) and isn't migrated (non-goal). Exported user 1 read-only inside `caf-web-1` as the backup role: progress 4, progress_events 79, notes 1, revision_events 6, mock_tests 3, study_sessions 0, nodes 7,061. Import: 0 new and all 93 rows already present (carried over in the snapshot), count check ok, verifier 0 mismatches.
