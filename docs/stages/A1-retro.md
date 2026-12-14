# A1 Exam analysis: retro (2026-12-13)

A1 is built and integrated on branch `a1-exam-analysis`. Plan, spikes and owner decisions are in [A1-plan](A1-plan.md). Not yet deployed: the release to caf-home waits for the owner's word (exit 10).

## Delivered
- **L0 (`4b4f473`):**
  - migration `0006_exam_analysis`: `exam_slot`, `exam_mark`, `item_link`, `examiner_comment`
  - API **1.5.0** (additive): nine read endpoints, `docs/api/openapi.json` regenerated
  - `caf2 analyse [--paper N] [--dry-run]`: one transaction, recorded as an `ingest_run`; a full rebuild takes about 2 s
  - D1 follow-up: uvicorn's access log no longer records the `/api/auth/callback` query
- **Lane A, pattern engine:** slots and mark attribution (contract 2), slot maps, the chapter heatmap, actual against declared, ABC (O5: 50/30/20), type mix, skip risk (reuses the mock blueprint's choice and OR logic), provisions and topics, marks at risk (contract 4) and mock analytics.
- **Lane B, exam links:**
  - stdlib 5-word shingles, inverted index; all six papers link in 0.8 s
  - "asked in exam" / "repeat of" at ≥ 0.3, "similar" from 0.15 to 0.3
  - RTP/MTP overlap at chapter level
- **Lane C, examiner's comments:**
  - all 10 held files parse; 379 comments, 376 at question level
  - the 3 paper-level ones are P6 "General" remarks
  - 14 comments link to the whole question because the exam item has no matching part (recorded per file)
  - the 140-page 2024-11 Group II file is ICAI's full suggested-answers volume; the comments are pages 132–140
- **Lane D, tag sweep (Haiku audit):**
  - every P1–P5 exam leaf (859) was labelled against its paper's chapter list
  - the owner chose to **accept every proposal for the 131 untagged leaves** (421 marks). They are stored as `manual` tags, with evidence `source: a1-lane-d`.
  - the 98 tagged leaves where Haiku disagrees (371 marks) keep their tags and are listed for review in `data/spikes/A1/d/disagreements.json` (git-ignored)
- **Lane E, web:**
  - `/analysis` (lazy, about 4 KB gzip), with tabs for each paper
  - item panels in practice and the reader: exam history badges and examiner's comments (hidden in practice until the answer is shown)
  - Today's "Highest value next" card (O6)
  - mock pace and chapters
  - a browser seed that runs the real `caf2 analyse`

## Exit criteria
| # | Result |
|---|---|
| 1 Checks | After every merge and at the end: ruff, format, strict mypy, pytest **625 passed, 1 skipped**, Vitest **171**, Playwright **248** (124 Chromium + 124 WebKit), type-check, build, initial JS 116.4 KB gzip (budget 250). See the environment note below. |
| 2 Golden slot maps | **Met.** P2 and P3 × 6 attempts checked against the question papers: slot numbers, kinds, marks, parts, choice groups and OR. Each descriptive slot is 14 marks and each attempt's MCQs total 30. Pinned in `tests/analysis/golden_slots.json` (structure only; a dev-DB test skips without it). Integration fixed two defects: a partial total showed when a part lacked marks, and parts came out in row order. The upstream gaps in "Follow-ups" show as cells without a total. |
| 3 Attribution | **Met: 100%** of published leaf marks on P1–P5 attributed (from 78.6–95.2% per paper before lane D). Attention leaves stay "not counted": P1 2, P2 3, P3 1, P4 1, P5 17. P6 has no chapter level (O4). |
| 4 Link precision | **Met.** On a fresh labelled set of 60 pairs, precision at ≥ 0.3 is **1.00** (30 pairs; 95% lower bound about 0.89), with in-sample recall 0.65. At ≥ 0.15 precision is 0.91. Recorded in [A1-links-eval](A1-links-eval.md). |
| 5 Comments | **Met.** Question-level linking for every held file; the fallbacks are recorded per file in the run report. The golden structure is in `tests/analysis/golden_examiner.json`, with keys, counts and hashes only. |
| 6 Contract tests | **Met.** They cover attribution (OR, choice, unmarked parents, attention), n and n − 1, trend, ABC, skip risk, marks at risk, mock analytics, links and comments. `openapi.json` is at 1.5.0. |
| 7 Browser pass, real data | **Met.** Headless Chromium against `caf2 serve` on the dev DB, with a temporary dev account (deleted afterwards). The P2 slot grid cell led to its source page (document 180, page 1). MTP item 11799 shows "Asked in exam: Nov 2024 Q3(a)" and "Sep 2025 Q2(b)", with two examiner's comments shown through them. Marks at risk appear on Today and in full. No console errors. The pass found and fixed: link badges showing only "(a)", and P6 labelled "unattributed" and "descriptive only". The exit-7 Playwright specs run on seeded data on both engines. |
| 8 No ICAI text in git | **Met.** 8-word shingles of every line this stage added (33,658) against all comment and item texts in the DB: 0 matches. |
| 9 Docs | This retro, the README row and the 2.0 plan. |
| 10 Release | **Met 2026-12-14:** release 0.2.0 on caf-home by the [upgrade runbook](../owner/upgrade-runbook.md): a verified, encrypted backup first, migration 0006, then the content pack (131 manual tags, 0 conflicts) and `analyse`. The results match dev: P1–P5 at 100%, 379 comments. Before that it waited for the owner's word. No dependency changed (`pyproject.toml`, `uv.lock` and the web lockfile are untouched), so the 3 MB image headroom is unaffected. |

## What went well
- With frozen contracts, three backend lanes ran in parallel and merged with no conflicts. Each merge passed every check first time.
- Real data caught what the synthetic tests missed: the golden slot maps found the part order, and the browser pass found the short badge numbers and the P6 labels.
- The comment parser solved the spike's "2 of 3 papers" mystery: one header used the minus sign U+2212 in "PAPER − 2".

## What didn't
- **Worktrees started from the wrong base.** All four lane worktrees started at `8952205` (v1 `main` history), not at the stage branch. Each lane noticed, reset to `4b4f473` and used its own branch name. Next stage: state the base commit and branch in every lane prompt, and check `git log -1` first.
- **Lanes read `n` differently.** B and C used link and row counts, not attempts; the integrator aligned B. Contract 4 should state `n` for item-level endpoints too (C's per-item `n` counts the attempts among the returned comments).
- **Environment.** Colima stopped once mid-stage and was restarted with its profile. Later, `CASTUDY_OIDC_*` and related variables appeared in the shell environment, and `test_login_unconfigured` failed until they were unset: the tests skip `.env`, but `Settings` still reads environment variables.

## Follow-ups
- **Owner:** review the 98 lane D disagreements (`data/spikes/A1/d/disagreements.json`, ordered high confidence first). The Haiku auditors flagged their medium-confidence calls as chapter conventions from memory: P3 SA placements and P4 penalty sections. The P4 auditor read truncated text for most leaves.
- **Extraction gaps (B2) that A1 shows as cells without a total:**
  - P2 2024-11 Q4 and P2 2026-01 Q5 are attention items with no parts; their marks were not found
  - P3 2025-09 Q2(b), Q2(c) and Q4(a) have no printed marks, because each mark sits on its own line
- **P2 has no `item_citation` rows,** so its provisions view is empty.
- **Test hermeticity:** clear `CASTUDY_*` variables in the API test fixtures, so a developer's shell cannot change results.
- **Small code debts:** SQLAlchemy `.tuples()` deprecation warnings (`common.exam_papers` and others); `practice.blueprint.build` mutates shared `Q.children` when called twice on one list.
- **O7 (planner blend):** revisit after R1 with these numbers.
- **Release:** cut and deploy by the runbook when the owner says so.

## Follow-up status (2026-12-14, branch `a1-followups`)
- **Merged:** `a1-exam-analysis` into `v2` (`79125fb`).
- **Lane D disagreements:** the owner chose to skip the review. The 98 tags stay as they are.
- **Done:**
  - API test fixtures clear `CASTUDY_*` variables (except `CASTUDY_ROUTE_COVERAGE`)
  - the `.tuples()` calls are removed
  - `blueprint.build` resets `children` (regression test added)
  - contract 4 now states `n` for item-level endpoints
  - the image bakes `CASTUDY_REVISION`, so snapshots taken there are named after the release commit, not `nogit` (D1 follow-up)
- **Extraction gaps, re-checked on the dev DB:**
  - **P3 2025-09 Q2(b), Q2(c) and Q4(a):** not a gap. Those parts have sub-parts (i)/(ii) with marks, and the slot map now shows their totals.
  - **P2 2026-05 CS II and P3 2024-11 CS II:** these totals are withheld by design. Each contains an attention MCQ with no key (contract 2).
  - **P2 2024-11 Q4 and P2 2026-01 Q5:** a stray "(b)" inside a data table defeats part splitting, so neither gets parts or marks. These are **left in Attention**. Fixing them means changing B2's QP segmenter and re-extracting on caf-home as well, for two 14-mark questions whose marks show on the source page. Revisit if more cases turn up.
- **P2 provisions view:** AFM has one citation rule in all (P1 has 79), because AFM questions rarely cite a standard. An empty view is the expected result.
