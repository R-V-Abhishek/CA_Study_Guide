# R1 Revision sheets (FR): retro (2026-12-22)

R1 is built, merged into `v2` and released. All 45 FR (Paper 1) sheets are published on caf-home as release **0.3.1** (API 1.6.0, migration `0007_revision_sheets`). Plan, spikes and owner decisions are in [R1-plan](R1-plan.md).

## Delivered
- **L0 contracts (`29d7519`):**
  - migration `0007_revision_sheets`: `sheet`, `sheet_block`, `sheet_cite`, and `flag.sheet_block_id` for block flags
  - the sheet schema (`docs/sheets/sheet.schema.json`, `format_version` 1)
  - API **1.6.0**
  - the `caf2 sheets` CLI skeleton
- **Lane A, tooling:**
  - `caf2 sheets brief`: unit pages, topics, unit-level exam history, examiner comments and the character budget
  - `caf2 sheets render`: page PNGs on demand
  - `caf2 sheets check`: K1–K7, with Temml for formulas
  - `caf2 sheets load`: the publish gate
  - `caf2 sheets status`
  - folds: chapter 13 units 1–2 fold into unit 3, and the 74-page Conceptual Framework is one chapter-level sheet
- **Lane A2, read path:**
  - the sheet API bodies
  - the unit-level exam rollup
  - printed folios, so a citation shows the page number printed in the book
- **Lane B, content pack:** published sheets travel in the content pack (format version 2). Documents, items and comments are keyed by natural keys, not database ids.
- **Lane C, web (`2ee7219`):**
  - Revise pages, with every block kind on F0 components
  - recall mode, the source split and print styles
  - block flags
  - "Revision sheet" links from the Library tree and from Today
  - Playwright spec `r-revise.spec.ts`
- **Lane D, unit sweep (O2):** Haiku proposed a unit for each chapter-level FR exam leaf. The owner accepted them all, and they're stored as 65 `manual` tags. The pack now carries 177 manual tags: 112 from A1 and 65 from R1.
- **Drafting guide:** `docs/sheets/drafting-guide.md`.
- **The 45 sheets:** drafted at development time in five waves, roughly one a day under O4, between 2026-12-14 and 2026-12-21. All model work went through external CLIs at the owner's request (2026-12-17), never Claude subagents.

| Wave | Sheets | Drafting and verifying model |
|---|---|---|
| 1 | Ind AS 110, 101, 115, 103; then Ind AS 1, 16, 19, 113, FI equity | agy Gemini 4 Hydrogen; wave 1b verified at *high* |
| 2 | Ind AS 102, 20, 116, 36, 33, 34, 40, derivatives, Accounting and Technology | Hydrogen medium |
| 3 | Ind AS 8, 38, 21, 2, 105, 12, 28, FI classification, disclosures (C13) | agy Gemini Helium medium |
| 4 | Conceptual Framework, C1, C15, C16, Ind AS 23, 7, 37, 108, 24 | Helium medium |
| 5 | Ind AS 10, 41, FI scope, derecognition, hedge accounting, FI disclosures, C13 unit 3, Ind AS 111, Ind AS 27 | opencode `amagi/coding#medium` |
| Re-verify | all 36 sheets from waves 1–4 | `amagi/coding#medium` |

- **Each sheet went through these steps:**
  1. brief and renders
  2. drafter
  3. K1–K7 repair loop
  4. independent verifier, one verdict per block
  5. fixes for each verified flag
  6. golden check of every example, formula, entries, printed and table block, every fixed block, and a random fifth of the rest
  7. fixes, then a golden recheck
  8. the integrator recomputing the arithmetic in the examples by hand
  9. `load` behind the publish gate
- **Cost of the opencode runs** (exact, from opencode's per-step JSON):
  - wave 5: $0.51, 12.5M tokens, 50 calls
  - re-verify: $1.67, 37.2M tokens, 130 calls
  - most of the tokens were cache reads
- **Cost of the agy waves:** about 16–18% of the weekly Gemini quota per wave.

## Exit criteria
| # | Result |
|---|---|
| 1 Checks | **Met at release (`df4f8c8`):** ruff, format, strict mypy, pytest **749 passed, 1 skipped**, Vitest **180**, `pnpm type-check` and `build`, and CI green (backend and frontend). Initial JS is 122.8 KB gzip (budget 250); the Revise route is lazy (5.6 KB gzip). Playwright **262 passed, 2 skipped** (131 Chromium + 131 WebKit; the 2 skips are screenshot captures), run after rebuilding `dist-test`. |
| 2 Sheets | **Met.** All 45 are `published`. K1–K7 pass under the corrected K3, and every block is verified ok. The golden checks end with 0 open failures, and each sheet's checked count is recorded as `golden.checked` in its verdicts. That check covers every printed, formula, example, entries and table block plus at least a fifth of the rest. |
| 3 Exam strip | **Met: 97.5%** of FR's exam marks resolve to a unit (705 unit-level against 18 chapter-only marks in `caf2 sheets status`). The rest are labelled "chapter-level" (O2). |
| 4 Contract tests | **Met.** They cover the sheet schema, K1–K7, load and the publish gate, flags and the pack round trip. `openapi.json` is at 1.6.0. Three regression tests were added after the stage's own tests: K3 with a comma after a number, K3 with layout spacing, and comment keys repeated across papers. |
| 5 Pack round trip on a caf-home-style snapshot | **Not done before the release, and that's why 0.3.0 failed** (see "What didn't"). The real import on caf-home under 0.3.1 serves as the round trip: 45 sheets applied, 0 unresolved; manual tags 46 applied, 112 unchanged and 19 kept as the owner's own picks. By design, the import writes only content. |
| 6 Browser pass, real data | **Open.** No agent browser pass was run on real data. The owner signed in on caf-home after the release (Library shown). Opening a sheet, recall mode, citations, flagging and print in light and dark are still to be checked. |
| 7 No ICAI text in git | **Met.** 8-word shingles of every line R1 added (9,139 lines, from `castudy2-v0.2.0` to `v2`) were checked against 36,546 page, question, answer and comment texts in the dev DB: 0 matches. The sheets themselves live only in `data/` (git-ignored) and in the databases. |
| 8 Docs | This retro, the README row, the 2.0 plan, the drafting guide, and the runbook's release rows. The runbook's content steps were written ahead of the stage for A1. |
| 9 Release | **Met 2026-12-22** on the owner's word, by the [upgrade runbook](../owner/upgrade-runbook.md). 0.3.0 upgraded at 02:44 UTC, with backup `castudy2-snapshot-20261222T024331Z-444daeb`; its pack check failed and changed nothing. 0.3.1 upgraded at 03:06 UTC, with backup `castudy2-snapshot-20261222T030548Z-df4f8c8`; then the pack was imported and `analyse` re-ran (P1 at 100% attributed, 62 comments). |

## What went well
- **The gates caught real errors.** K1–K7, an independent verifier and a separate golden check each found mistakes the drafter made confidently. Examples:
  - a derecognition gain whose sign was reversed
  - an inducement rule attributed to the wrong person
  - a "given" missing the year-end, or the NCI fair-value assumption, its answer depended on
  - a misquoted examiner comment ("many" where the comment says "some")
  - a dividend shown as paid while the answer assumed it awaited AGM approval
- **Hand recomputation was cheap and worth it.** It confirmed the figures in every example the integrator recomputed, and it caught a journal entry whose narration didn't explain its figures.
- **Exact cost visibility.** opencode reports tokens and dollars per step, so each wave's cost is known to the cent.

## What didn't
- **Verifier strength varied by model and effort, and it showed.** Gemini at medium passed blocks that Hydrogen at high, and later `amagi/coding#medium`, flagged. Re-verifying waves 1–4 found **74 verifier flags and 45 golden failures** across 36 sheets that had already been published. Next time: pick the verifier with a planted-error control first, and use one verifier for every wave.
- **K3 had two false-failure bugs:**
  - a number before a comma on the page didn't count ("Ind AS 115, Revenue")
  - "Ind AS 109" written with layout spacing on the page didn't match
  Until the fixes (`7c79fef`, `444daeb`), waves 1–3 worked around them by rewording, for example "the provisions standard" instead of "Ind AS 37". Some of that vaguer wording may still be in sheets (see "Follow-ups").
- **Exit 5 was skipped, and the release paid for it.** One examiner-comments document covers every paper, so the pack's key of document plus "Q2(a)" matched one comment per paper. caf-home's import check reported 49 ambiguous keys, so a fix release (0.3.1, `df4f8c8`) and a second owner sudo step were needed. Running the pack check against a caf-home-shaped database before tagging would have caught it in a minute.
- **Pipeline scripts lived in a session scratchpad.** A reboot wiped them, along with the stopped Colima. They were recovered from the session transcript.
- **Smaller defects found on the way:**
  - `caf2 sheets render` names files by page only, so a folded unit's pages from different files overwrote each other (worked around with a prefix)
  - `caf2 sheets status` leaves chapter-level sheets out of its count (it shows 44 of 45)
  - `load` failed on a verifier label longer than the 64-character `verified_by` column, after the checks had passed
  - `pnpm test:browser` doesn't rebuild `dist-test`. The first full run used a build from 2026-12-13, so all 14 `/revise` tests failed until `pnpm build:test` was rerun
- **The size budget cost memory aids.** Completeness fixes pushed three sheets over K6. Weak memory aids were dropped to make room: 7 in Ind AS 101, 2 in Ind AS 110 and 3 in FI disclosures. Long units are thin for their length (Ind AS 116 has 43 blocks for 158 pages) though within budget.

## Follow-ups
- **Owner:** the signed-in check of one sheet (exit 6, runbook step 9). Open Revise, then Ind AS 116. Try recall mode, a citation, "Examiner said", flagging a block and print preview, in light and dark.
- **Restore wording reworded around the K3 bugs:** find blocks from waves 1–3 that name a standard by its subject ("the provisions standard") where the cited page has the Ind AS number. Restore the numbers, then recheck.
- **Add a pack check to the release path:** before tagging, run `caf2 content import --check` on a restored copy of the latest caf-home-style snapshot (exit 5), so it is part of the release rather than a stage exit item.
- **Commit the drafting pipeline** (prompts, the repair loop, the verifier and golden runners, the usage ledger) under `scripts/r1/`. It holds no ICAI text.
- **Small fixes:**
  - prefix render file names with the document id
  - count chapter-level sheets in `caf2 sheets status`
  - validate the `verified_by` length before `load` writes anything
  - make `test:browser` build `dist-test` first, or fail when it is older than `src/`
- **Next papers:** R1's AFM-first order was changed to FR first (P1). The next paper's stage should start from this retro: one verifier for every wave, chosen with a planted-error control first.
