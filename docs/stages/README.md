# Stages: status and how to run one

The design is in [../2.0-plan.md](../2.0-plan.md). The protocol every stage follows is in [AGENTS.md](../../AGENTS.md#stage-protocol-every-stage).

## Status
| Stage | Plan | Retro | State |
|---|---|---|---|
| B0 Bootstrap | [B0-plan](B0-plan.md) | [B0-retro](B0-retro.md) | done 2026-12-02; CI green on `v2` |
| B1 Acquisition | [B1-plan](B1-plan.md) | [B1-retro](B1-retro.md) | done 2026-12-02; 384 files fetched; +176 MTP files (May 2024 – Nov 2026, 14 series) on 2026-12-04 |
| B2 Extraction and verification | [B2-plan](B2-plan.md) | [B2-retro](B2-retro.md) | done 2026-12-04; 12,085 items (12,010 published, 75 attention) from 560 documents; Haiku 10% audit resolved |
| B3 Concept tree and tagging | [B3-plan](B3-plan.md) | [B3-retro](B3-retro.md) | done 2026-12-05; 1,502 concepts, 12,010 items: 9,589 tagged (golden precision 0.896, audited 0.871), 2,421 leftover; owner chose P6 citation-only (U5); CI green on `v2` |
| B4 Study domain and API | [B4-plan](B4-plan.md) | [B4-retro](B4-retro.md) | done 2026-12-06; FastAPI app, 41 operations, OpenAPI 1.0.0 frozen in `docs/api/openapi.json`; study rules, planner, mocks (102/120 papers), search p95 35 ms; Auth0 sign-in tested on the real tenant (local); real v1 import done (4 rows, verifier 0 mismatches); CI green on `v2` |
| F0 Shell and design system | [F0-plan](F0-plan.md) | [F0-retro](F0-retro.md) | built 2026-12-09; API 1.1.0, `web/` app served by `caf2 serve`, 36-component design system, shell, Settings; pytest 494, Vitest 54, Playwright 76 (Chromium + WebKit); look accepted (exit 8); real sign-in and settings done by the owner 2026-12-09 (exits 3, 5) |
| F1 Library and practice / F2 Calendar and planner | [F1-F2-plan](F1-F2-plan.md) | [F1-F2-retro](F1-F2-retro.md) | built 2026-12-09; API 1.2.0, library, reader, search, attention, practice, mocks, Today, calendar, topics marking, draft, drag-edit; pytest 498, Vitest 93, Playwright 164 (Chromium + WebKit); initial JS 115 KB; exit 12 done 2026-12-12 (see the retro); look review closed with F12 polish; 2026-12-10 (F12-4): revisions cost 25/10/10% of a first read, the real plan fits all 6 papers at 101 h/week and is applied (5,268 entries) |
| F12 polish (look review fixes, Today grouping) | [F12-polish-plan](F12-polish-plan.md) | [retro in the plan](F12-polish-plan.md#retro-2026-12-11) | built 2026-12-11 on `f12-polish`; API 1.3.0; 18 look-review findings fixed; Today grouped by paper and chapter; pytest 501, Vitest 128, Playwright 230; real-data Chrome pass done 2026-12-12 (3 fixes); merged into `v2` 2026-12-12 (`a65b38e`) |
| D1 Cutover | [D1-plan](D1-plan.md) | [D1-retro](D1-retro.md) | done 2026-12-12; v2 release 0.1.2 serves `https://caf-home.tailf901d2.ts.net` since 22:08 IST; v1 stopped, data kept; recovery verified before activation; v1 import 0 mismatches; first backup verified and encrypted; staging turned off (runbook step 21) |
| A1 Exam analysis | [A1-plan](A1-plan.md) | [A1-retro](A1-retro.md) | built 2026-12-13 on `a1-exam-analysis`; API 1.5.0, migration 0006, `caf2 analyse`; 100% of P1–P5 exam marks attributed (131 owner-approved manual tags), link precision 1.00 at ≥ 0.3, 379 examiner's comments; pytest 625, Vitest 171, Playwright 248; real-data browser pass done; merged into `v2` 2026-12-14; released as 0.2.0 by the [upgrade runbook](../owner/upgrade-runbook.md) |
| R1 Revision sheets (FR first) | [R1-plan](R1-plan.md) | [R1-retro](R1-retro.md) | done 2026-12-22; API 1.6.0, migration 0007; all 45 FR sheets published (K1–K7, every block verified, golden checks 0 open failures), drafted in 5 waves (agy Gemini, then opencode `amagi/coding#medium`) and re-verified on one model; 97.5% of FR exam marks at unit level; pytest 749, Vitest 180; released as 0.3.1 by the [upgrade runbook](../owner/upgrade-runbook.md) (0.3.0's pack check failed on ambiguous comment keys); owner's sheet check (exit 6) open |
| U1 Minimal UI | [U1-plan](U1-plan.md) | [U1-retro](U1-retro.md) | built on `u1-minimal-ui`; waiting for the owner's look review (exit 8), then the merge to `v2` |

Update this table at the end of every stage.

## Starting a stage in a fresh Claude session
1. Open a new Claude Code session with **`/Users/rva/Projects/ca-study-2`** as its folder.
2. Attach the stage's plan file, e.g. `docs/stages/B1-plan.md`.
3. Paste the matching prompt below.

**Build a stage whose plan you approve:**
> I approve the attached stage plan. Read AGENTS.md and docs/2.0-plan.md, the attached plan, and the previous stage's retro. Then build the stage following the stage protocol.
> - Lock the shared contracts first.
> - Run the lanes in parallel, as subagents in separate git worktrees.
> - Integrate one lane at a time, with every check after each merge.
> - Verify every exit criterion with evidence, then write the retro and update docs/stages/README.md.
> - Commit to branch `v2` and push. Stage branches use plain names, no `codex/` prefix.
>
> Ask me only for decisions the plan marks as owner decisions.

**Finish a drafted plan (spikes, decisions, approval):**
> Read AGENTS.md, docs/2.0-plan.md, docs/stages/README.md, the latest retro and the attached draft plan. Run its spikes (offline, cheapest model that fits), update the plan with the results, then stop and ask me for its owner decisions and approval.

**Plan the next stage:**
> Read AGENTS.md, docs/2.0-plan.md, docs/stages/README.md and the latest retro. Write the next stage's detailed plan, following the stage protocol: contracts, parallel lanes, an uncertainty register and exit criteria. Run cheap spikes for its top uncertainties first. Then stop and ask me to approve it.

## Things a fresh session should know
- **Git:** the repo is the `v2` branch of the **public** repo `R-V-Abhishek/CA_Study_Guide`. Push via the remote `origin` (`git@github-personal:…`, personal identity). Never commit PDFs, `data/` or full ICAI pages.
- **v1** lives at `/Users/rva/Projects/CA_Study_Guide`. Since D1 (2026-12-12) it is stopped on caf-home, with its data kept for rollback. Don't touch its data, containers or volumes. Its dev container `ca_study_guide-db-1` starts on its own whenever Colima starts; that is expected.
- **Docker** uses the `colima` context. Colima may be stopped: start it with its existing profile (no resize or reset) for DB tests, and stop it again afterwards if it was stopped before.
- **Subagent models:** pick the cheapest model that fits (global agent rules). Haiku for audits, data collection and checks against fixed criteria; Sonnet for lanes that code or label against a frozen plan; Opus only for genuinely new design work. B2's general-purpose subagents exhausted the owner's usage budget.
- **Credentials:** agents never take passwords, session cookies or tokens, even with the owner's permission. For login-gated files (MTPs), follow [docs/owner/mtp-access.md](../owner/mtp-access.md).
- **Spike evidence:** stored locally in `data/spikes/<stage>/` (ignored by git).
- **Web (from F0):** the app lives in `web/` (pnpm, TypeScript 5.9.3, React Router 8, Tailwind 4); commands and ownership in [web/README.md](../../web/README.md). `caf2 serve` serves `web/dist` at `/` once `pnpm build` has run. Browser tests (`pnpm build:test && pnpm test:browser`) start their own disposable database. Vite binds `127.0.0.1` because the dev sign-in trusts loopback. The S5 design proof in `data/spikes/F0/s5/` is the approved visual reference. ICAI-derived text, including drafted revision sheets, never goes into the repo.
- **API:** `uv run caf2 serve` serves the API on `0.0.0.0:8000`, with docs at `/api/docs` and a dev sign-in at `POST /api/auth/dev-login` (loopback only, never in production). The contract is `docs/api/openapi.json`; after an approved contract change, regenerate it with `uv run caf2 api-schema --write`. `CASTUDY_ROUTE_COVERAGE=1 uv run pytest tests/api` lists routes no test exercises.
- **Acquisition:** `uv run caf2 fetch` (owner-triggered; ~6 min when nothing is new, network) then `uv run caf2 status`. Add `--recheck` to also re-check every held file with conditional GETs (~25 min). Dev DB must be up (`docker compose up -d db`). Blobs live in `data/blobs/`.
