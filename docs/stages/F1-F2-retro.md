# F1 + F2 — Library, practice, calendar and planner: retro (2026-12-09)

## Delivered
- **API 1.2.0** (additive; snapshot, client and `API_VERSION` in one commit, `c0c44f8`):
  - `GET /api/mocks` (`MockList` of `MockSummary`, newest first, `finished` filter, cursor pages)
  - `PlanDraft.unplaced_by_pass`, counted by the planner: a concept stuck at pass p leaves passes p–4 unplaced, minus held and logged ones
  - `IngestStatus.completeness`: the `caf2 status` matrix as typed cells (`ok`, `partial`, `missing`, `not_published`)
- **Server fix at integration** (`80ee1c7`): a v1-imported mock (no document) gave a 500 on `GET /api/mocks/{id}`; it now gives 409 `imported_mock` for open, answer and finish. It still appears in the list. No schema change.
- **Browser seed** (`castudy/testing/browser_seed.py`, used by `browser_server`): `seed_library` plus
  - a generated neutral PDF per document in a temporary blob root, so source pages render
  - a highlight block on every item
  - an item with no answer, and one with a space-aligned table answer (S2)
  - a second leftover, so both browsers tag one
  - `item_citation` rows, so `194J` search finds items

  `seed_library` is unchanged, because the API tests assert its counts.
- **Frontend contracts (L0):**
  - query keys for F1 and F2, plus `STALE_AFTER` and `invalidate`
  - cross-owner links in `lib/links.ts`
  - `useCursorList`
  - `web/src/features/`:
    - `ConceptTree` and `ConceptPicker`
    - `ItemView`, `AnswerText` (the S2 layout, with "Show as printed") and `SourcePage` (bbox highlight at 150/72, next-page prefetch)
    - added at integration: `itemLabel`
  - `expectOneMarginColumn` and `setSettings` test helpers
- **Lane A (library and attention):**
  - `/library`: papers and trees, search, concept, documents, document, item reader, and the source page `/library/documents/:id/pages/:page`
  - `/attention`: extract problems, leftovers with one-click tagging and the concept picker, and flags; `/attention/sources` shows counts, runs and the completeness matrix
- **Lane B (practice and mocks):**
  - `/practice`: by concept, document or weak area, with the mode
  - `/practice/session`: MCQs scored automatically, descriptive answers self-graded, seconds recorded, the outdated toggle
  - `/mocks`: history with resume, mockable and unmockable papers, the start dialog
  - `/mocks/:id`: countdown from the server deadline, question navigation with parts and choice groups, answers saved as given, resume on reload, `mock_expired` handling, finish and result
- **Lane C (today and plan):**
  - Today: the day list with planned entries, revisions, learnt today and progress
  - `/plan/calendar`: month grid, and a weeks view with "Edit plan" (native drag and drop plus "Move to…")
  - `/plan/days/:date`, `/plan/topics` (mark and unmark with cascade previews, pass and day fields), and `/plan/draft` (fit report first, then the summary and the entries, then apply with confirmation)
- **Build:**
  - L0 serial (`c0c44f8`, `f9efb28`).
  - Lanes A, B and C in parallel worktrees on Sonnet; merged in that order with every check after each merge (`f5b7da8`, `ca02f2e`, `2daae0e`).
  - Integration fixes (`80ee1c7`, the seed commit, `395f060`).

## Exit criteria — evidence
| # | Criterion | Result |
|---|---|---|
| 1 | All checks green | Local, after the final commit: ruff, ruff format and strict mypy clean; **pytest 498 passed**; `format:check`, `lint`, `type-check`, `check:api` clean; **Vitest 93 passed**; build and test build; **Playwright 164 passed** (82 per browser, Chromium and WebKit, 5.9 min). CI on `v2`: run 48362199601 on `65d1625` green (backend and frontend; Vitest 93, Playwright 164 passed in 6.0 min on ubuntu). |
| 2 | Contract | The snapshot test passes at 1.2.0. `check:api`: "api client fresh; 73 schema names, no hand-written shapes". New backend tests cover the mock list (order, filter, cursor, other accounts), per-pass unplaced counts (planner and API), completeness cells, and imported mocks. |
| 3 | Practise and view the source | `b-practice.spec`: one MCQ (scored) and one descriptive item (self-graded) in a session; `remaining` drops by exactly 2; the source-page link opens. `a-library.spec`: the reader shows the highlighted block and moves between pages. |
| 4 | Timed mock | `b-mocks.spec`: a 15-second mock; Q1 and the choice-group Q3 graded; answers kept after reload; a late answer gets 409 `mock_expired`; after finishing, the result table equals the server's `MockResult` (15/20). |
| 5 | Cascade on today | `c-topics.spec`: marking a chapter previews N = 3 topics; after applying, all 3 are learnt on Today and today's calendar cell shows the learnt pages; unmarking with confirmation removes exactly 3. Also the pass-order problem, and keyboard marking. |
| 6 | Past day | `c-topics.spec`: a chapter marked on a past day through the day field, and a topic today; the calendar's link to the past day shows only that day's marks; next-day navigation works. |
| 7 | Drag-edit | `c-plan.spec`, in Chromium and WebKit: after applying a draft, one entry is dragged (`dragTo`) and another moved with "Move to…" by keyboard. Both are on their new days after reload, show as manual, and stay after a re-applied draft (`origin = manual`). |
| 8 | Attention | `a-attention.spec`: one click tags a leftover (count drops by exactly 1; the item shows a manual tag), in both browsers. A flag raised in the reader shows on Attention and is resolved. |
| 9 | Search | `a-library.spec`: `194J` finds the seeded section-194J item with the key shown (the page sends a bare section number as `section 194J`); a word query returns concept and item hits. |
| 10 | Accessibility and layout | axe finds 0 serious or critical violations on every new page in light and dark, in both browsers (`a-*`, `b-a11y`, `c-pages`). Keyboard runs: practice answering, marking and unmarking, "Move to…", tree toggles, search, tabs. 375 px: no horizontal scroll. `expectOneMarginColumn` holds on every new page, and on Today, Settings and the gallery. |
| 11 | Speed | Initial JS **115.4 KB gzip** (budget 250); every page is lazy. Real payloads from the dev DB (read-only, rolled-back transaction) replayed into the app on the disposable server, measured from a cold navigation over 3 runs: P1 tree (549 nodes) interactive in **824–889 ms**, calendar month (246 planned entries, from a draft on the owner's settings) in **817–827 ms**, the 848 KB question-paper page in **374–412 ms**. Expanding all 548 rows took 68 clicks in 2.4 s (about 35 ms each). Server times are in S1. |
| 12 | Real data (owner) | **Open: the owner's session.** Steps under "Open items". |
| 13 | No side effects | Browser tests, screenshots and timings used only disposable databases; no `castudy.disposable` container was left. The dev DB was read in rolled-back transactions only (S1, the exit 11 dump): `plan_entry`, `study_log` and `attempt` were 0/0/0 before and after. |
| 14 | Look | **Integrator reviewed** the 19 pages in light (8 in dark too) in `data/spikes/F1-F2/build-shots/` (made with `web/scripts/shots-f12.mjs`). Fixed from the review: "Illustration Illustration 2" titles (`itemLabel` keeps printed numbers), a margin word broken mid-word on Practice, and a full page reload from the draft toast. Red appears only for rolled-over entries, missing sources, outdated items and the margin rule. **The owner's review is open.** |
| 15 | Retro | This file and the README row. |

## Measured numbers
- **Your plan on real data** (exit 11 dump, settings as you saved them: exam 3 May 2027, 50 h a week, 40 min a topic, all 6 papers): the draft places **1,637 entries**, and **940 topics are unplaced**. 897 of them never get a first read (`unplaced_by_pass`: 897 / 897 / 897 / 940). S1 at 20 h a week had 617 entries and 1,177 unplaced. This is F12-4: the planner, not the UI, decides what follows.
- **Lanes:** A took 24 min (82 tool calls), B 22 min (67), C 19 min (53), in parallel.
- **Full browser suite:** 164 tests in 5.9 min locally (F0: 76 in 1.6 min).
- **Browser server:** ready in 1.6 s, including generating and storing the seed PDFs.

## Surprises
- **openapi-fetch widens the `bbox` tuple to `number[]`** in responses, so a fetched item doesn't type-check as `Schemas["ItemDetail"]`. Lanes A and B cast at the fetch sites.
- **The API reads a bare "194J" as words, not a key.** Search sends a bare section number as `section 194J`.
- **axe rules the lanes met:** `link-in-text-block` (Tailwind's preflight removes link underlines, so links in running text get one) and `label-content-name-mismatch` (accessible names must contain the visible text). Both were handled inside lane files. A shared text-link style in `ui/` would remove the duplication.
- **A plain `nav` or tab panel around margin rows breaks the subgrid again,** the F0 rule. Lane B made its `nav` a `margin-grid`; lane A set `display: contents` on the tab panel. `expectOneMarginColumn` caught both before merge, as intended.
- **The seed's single leftover** made lane A skip WebKit for tagging, and the seed had no citation rows, so `194J` search found nothing. Both were fixed in the seed at integration, and no spec is skipped.
- **The first debug run of an S2 check scanned from `/`** (`vitest --root /`) and was stopped. Run Vitest only inside `web/`.

## Contract changes during the stage
- API 1.2.0 as planned (C1). The `imported_mock` 409 is a new error code with no schema change.
- C4 addition at integration: `itemLabel` in `features/`. Its users moved off lane A's `KIND_LABELS`, which was removed.
- `features/index.ts` doesn't re-export schema-named types: `check:api` counts a re-export as a hand-written shape.
- `setSettings` in the test fixtures is typed from the generated `StudySettings-Input`. Lane C kept its own helper in `c-support.ts`.

## Open items and inputs for the next stages
- **Exit 12 (owner):**
  1. Build and serve: `cd web && pnpm build && cd .. && uv run caf2 serve`.
  2. Open `http://localhost:8000` signed in.
  3. On Plan, then Draft: preview, read the fit report, apply.
  4. On Plan, then Topics: mark one topic.
  5. Practise one question.
  6. Start a short mock, answer one question, finish it.

  The integrator then checks the rows written, read-only.
- **The real draft doesn't fit** (940 unplaced at 50 h a week). F12-4 (a) stands: decide on planner changes with the real report, for example fewer passes for low-weightage topics, a group-wise plan, or fewer papers. **Resolved 2026-12-10:** see "Follow-up: cheaper revisions".
- **Small follow-ups (not blocking):**
  - a `page` filter on `/api/items` (the source page currently fetches up to 60 item details to find the items on a page)
  - Settings field anchors for the draft report's links
  - `lib/links` helpers for `/plan/draft` (done in F12 polish: `draftHref`) and `/plan/calendar`
  - ~~a shared text-link style in `ui/`~~ done in F12 polish (`ui/TextLink`)
  - an untimed mock option (the server always sets a limit)
- **Housekeeping:** the lane worktrees and branches were deleted on 2026-12-09 with the owner's OK.
- **Unchanged carry-ins:** `authlib.jose` → `joserfc`; the v1 themed-chapter mapping.

## Follow-up: cheaper revisions (2026-12-10, owner decision on F12-4)
- **Why:** every revision pass was planned as a full re-read. On the real tree (1,317 topics, 9,728 pages, 144 study days to 3 May 2027), all 4 passes needed about 210 h a week. With the old planner, a single group needed 90 h (P4–P6) or 115 h (P1–P3), and at 50 h only small sets fit (P2 + P3 + P6 at most).
- **Options measured** (read-only sweeps, 5 h steps): revisions at 50/25/25% of a first read fit all 6 papers at 120 h; 33/20/10% and 25/10/10% at 105 h. Group II alone fits at 50 h with 25/10/10%, Group I at 65 h.
- **Chosen:** all 6 papers, pass 2/3/4 at **25% / 10% / 10%** of a first read (at least 1 page): `planner.REVISION_SHARE` and `pass_weight`. Every capacity count uses it: the draft, held entries, rollover and calendar pages (`Context.weight(concept, pass)`). `PlanEntryOut.pages` is now the planned pages for that pass. No schema change; the OpenAPI snapshot is unchanged.
- **Applied to the owner's account** on the owner's instruction, in-process with the API's own `draft_plan` (no credentials): the smallest whole hours that fit is **101 h a week** (100 leaves 67 unplaced). Settings now say 101 h; the plan has **5,268 auto entries**, 10 Dec 2026 to 2 May 2027, 160 pages a day, 0 unplaced, 0 overload weeks. It fits with no slack, so missed days roll forward.
- **Checks:** ruff, format, strict mypy clean; pytest 499 (a new test for revision shares; the overload test's manual entry went from 20 to 40 pages, since cheaper revisions no longer fill that week); Playwright 164 passed.
- **Exit 12 now:** the draft preview and apply are done (by the integrator, as above). Marking a topic, practising a question and the short mock remain for the owner, as does the look review (a separate Claude in Chrome review).
- **Exit 12 done (2026-12-12):** on the owner's instruction the integrator did the remaining steps in Claude in Chrome on the owner's signed-in account (no credentials handled). It marked "Mechanism of Securitization" (P2/C7/T5) as a first read from Today, practised its MCQ 4 (chose C; the key is D), and ran a 10-minute Paper 1 (May 2026) mock with one MCQ answered (D, correct), finished at 2 / 100. Checked read only: study_log +1 (id 564, `via=direct`), attempt +2 (ids 30 and 31, the latter tied to mock 8), mock_session +1 (id 8, 600 s, 2.00 / 100.00, finished). plan_entry, flag and note are unchanged. The look review closed with F12 polish (merged into `v2` as `a65b38e`).

## Lessons
- **Frozen props plus a layout test in L0 again gave conflict-free merges:** three lanes and zero merge conflicts. The cross-lane problems were seed gaps and a shared label, both found at integration.
- **Build the seed for every flow in L0, including multiple-use resources.** A shared database across two browsers needs two of anything a test consumes.
- **Replaying real payloads into the app on the disposable server** gives real-size timings without signing an agent into the dev DB.
- **The integrator's screenshot pass found three issues** that 164 tests didn't. Keep it.
