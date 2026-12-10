# F1 + F2 — Library, practice, calendar and planner: detailed stage plan

Status: **built 2026-12-09; see [F1-F2-retro](F1-F2-retro.md)** (exit 12, the owner's real-data session, and the owner's look review pending). F12-4 follow-up 2026-12-10: cheaper revisions, see the retro. Approved by the owner on 2026-12-09 with every recommended option (F12-1 a, F12-2 c from S2, F12-3 a, F12-4 a).

Inputs:
- [F0 retro](F0-retro.md): API 1.1.0, the `web/` app, 36 frozen `ui/` components, the route manifest, the browser-test server, and the lesson that layout rules need a test in L0
- [B4 retro](B4-retro.md): the planner doesn't fit at v1's defaults, mockability gaps, the leftover queue
- [docs/2.0-plan.md](../2.0-plan.md): F1 and F2 scope and their exit criteria, "F1 and F2 run as parallel lanes on top of F0"

F1 and F2 share one plan, one L0 and one integrator, because they share the concept tree, the item view and the browser seed. They're still separate lanes with separate files.

## Where the project stands
| Stage | Delivered | Open |
|---|---|---|
| B1–B4 | 12,010 published items, 1,502 concepts, API with 41 operations | the leftover queue (2,421), 75 extract-attention items |
| F0 | shell, design system, Settings, API 1.1.0, CI `frontend` job | none: the owner signed in for real and saved real settings on 2026-12-09 (exam date 3 May 2027, 50 h a week, 40 min a topic). S1 ran before that, with a placeholder date. |

Every rail entry except Settings is a stub.

## Goal
The app becomes usable for daily study:
1. **F1:** browse the library, read any item beside its source page, search, practise by concept or document, run timed mocks, and clear the "needs attention" list.
2. **F2:** see today's plan and revisions, mark concepts studied with the cascade, browse the calendar and past days, draft the plan with its overload report shown up front, and move plan entries by drag and drop or by keyboard.

## Scope
**In, F1 (Library, Practice, Mocks, Attention):**
- **Library** (`/library`):
  - papers, then the concept tree with item counts, weightage and progress fractions
  - a concept page: its items, and its corrigenda and statutory or judicial update links
  - the document list, filtered by category, paper and attempt
- **Reader:**
  - an item page (`/library/items/:id`): question and answer text in Plex Serif beside the source page (SplitPane)
  - MCQ options, marks, outdated badge, tags and their evidence, flag, notes
  - the source-page route frozen in F0: `/library/documents/:id/pages/:page`, with previous and next pages, the item's block highlighted from `ItemDetail.blocks` (bbox), and the next page prefetched
- **Search** (`/library/search?q=`): section-aware keys (`194J`, `Ind AS 115`) and words, concept hits and item hits, with the matched keys shown
- **Practice** (`/practice`):
  - pick a concept or document and a mode (`unattempted`, `weak`, `any`)
  - MCQs are scored automatically; descriptive questions are graded by you (got it / partly / missed) after revealing the answer
  - seconds per question are recorded
  - outdated items are hidden unless your `show_outdated` setting is on (B4 O5)
  - weak areas are listed with links into weak-mode practice
- **Mocks** (`/mocks`):
  - the 102 mockable papers, then a start dialog with a time limit
  - a running mock with a countdown from the server's `deadline`, question navigation, choice groups ("answer any 1 of Q2–Q3"), answers saved as you go, and finish
  - the result with awarded marks per question
  - resuming an unfinished mock after a reload, and the mock history (both need F12-1)
  - the 18 unmockable papers say why and link to practice by document (B4)
- **Attention** (`/attention`):
  - tabs for extract problems (75), leftovers (2,421) and your flags
  - one-click tagging of a leftover from its best guess, or with a concept picker (`PUT /items/:id/tags`)
  - resolve a flag
- **Sources view** (`/attention/sources`): ingest counts by category, recent runs, and the completeness matrix if F12-1 includes it

**In, F2 (Today, Plan):**
- **Today** (`/`), a ledger-style day list (F0 rejected a card dashboard), with the date in the margin:
  - today's planned entries with pass badges, rolled-over entries flagged in red
  - revisions due and overdue (`/revision-queue`)
  - what was learnt today
  - "Mark as studied" on each row
- **Topics** (`/plan/topics`): the concept tree per paper with pass progress (`7/12`), and marking at any depth:
  - Marking previews the cascade (`MarkIn.apply=false`), then applies it.
  - Unmarking previews the count (`DELETE /study/marks` without `confirm`), then confirms in the confirm-with-preview Dialog.
  - Marks are logged on a chosen day, which defaults to `Me.today`.
- **Calendar** (`/plan/calendar`): a month grid of planned pages against learnt pages per day, a week list, and next/previous month. Every request stays within the API's 92-day limit.
- **A past day** (`/plan/days/:date`): planned, learnt and rolled over on that day
- **Draft** (`/plan/draft`):
  - Preview the draft. The overload weeks and the unplaced count lead the page, ahead of the entries (B4 carry-in). Links go to the Settings fields that change capacity.
  - Applying needs a confirmation that names what it replaces: future auto entries only; manual entries are never touched.
- **Editing the plan:** an opt-in "Edit plan" mode in the calendar week view.
  - Entries drag between days (`PATCH /plan/entries/:id`).
  - Each entry also has a "Move to…" date field for keyboard users.
  - A moved entry becomes manual and survives a redraft (checked in `study.py`).
- **Progress per paper** (`/progress`) on the Topics page, including vanished-progress rows.

**Out:**
- **R1:** revision sheets (the Revise stub stays)
- **D1:** deployment
- **Later:**
  - adding or deleting single plan entries (the API only moves them)
  - the attempt history of an item
  - editing a note's concept
  - the per-paper "how often examined" view (R1)
  - LLM explanations
- **No planner algorithm changes.** S1 shows the plan doesn't fit even at 35 h a week (see U4). F2 shows this clearly, and changing the planner is a separate decision (F12-4).

## Contracts (frozen in L0, after approval)
1. **API 1.2.0, additive (scope set by F12-1, option a shown):**
   - `GET /api/mocks?finished=&cursor=&limit=` returns a `MockList` of `MockSummary {id, document: DocumentRef, started_at, deadline, finished_at, score, max_marks}`, newest first. Mocks need it for resuming and for history.
   - `PlanDraft.unplaced_by_pass: [{pass_no, count}]` (B4 carry-in), kept beside `unplaced`.
   - `IngestStatus.completeness`: the `caf2 status` matrix (`castudy/acquire/report.build_report`) as typed rows `{category, row, column, have, discovered, state}`, where `state` is `ok`, `missing` or `not yet published`.
   - As in F0, the snapshot, the regenerated client and `API_VERSION` change in one commit, with backend tests for each addition.
2. **Query keys:** L0 adds the F1 and F2 sections of `api/keys.ts` for every operation the lanes use. A lane that needs a new key asks the integrator.
   - **Invalidation map (frozen):** a mark, unmark, move or draft invalidates `calendar`, `plan`, `progress`, `revisionQueue`, `conceptTree` and `today`. An attempt invalidates `weakAreas` and `practiceNext`. A tag or flag invalidates `attention`, `item` and `status`.
3. **Cross-lane links (`lib/links.ts`, frozen):**
   - `sourcePageHref` (F0)
   - `itemHref(id)`
   - `conceptHref(id)`
   - `practiceHref({concept | document, mode})`
   - `dayHref(date)`
   - `topicsHref(conceptId)`

   Lanes link to each other only through these.
4. **Shared feature code in `web/src/features/` (new):** L0 writes the props and a plain implementation, and the named lane owns the look and behaviour, the same pattern as F0's C7.
   - `features/concepts/ConceptTree`: one paper's tree from `/concepts/tree`, with expansion, `ProgressFraction` and weightage, plus a `rowActions(node)` slot. Owned by **lane A**. Library uses it to browse; Topics (lane C) puts its mark controls in the slot.
   - `features/concepts/ConceptPicker`: search and pick a concept, for attention tagging. Owned by **lane A**.
   - `features/items/ItemView`: question, options, answer (with reveal) and source page in a SplitPane, with slots for actions such as grade, flag and next. Owned by **lane A**; used by the reader (A) and by practice and mocks (B).
   - `features/items/AnswerText`: renders `question_text` and `answer_text` following the S2 rule (F12-2). Owned by **lane A**.
   - `useCursorList(key, fetchPage)` in `api/`: infinite cursor pages. Integrator-owned.
5. **Routes:** each owner keeps a nested route table inside its manifest entry: `/library/*`, `/practice/*`, `/mocks/*` and `/attention/*` for F1; `/` and `/plan/*` for F2. **The manifest doesn't change**, so the rail and `routes.spec` counts hold.
6. **Browser seed (backend, L0):**
   - `seed_library` grows enough data for every flow (see the sketch after this list)
   - `browser_server` gives each run temporary `blob_root` and `cache_root` directories
   - the seed stays neutral text: no ICAI content
7. **Layout rule as a test (F0 lesson):** L0 adds a `layout.spec` case for every new page skeleton, checking that margin cells share the one column. Lanes keep it green.
8. **Test ports:** lane A uses 8766, lane B 8767 and lane C 8768 (`CASTUDY_BROWSER_PORT`), so lanes run Playwright in parallel.

**Browser seed sketch (C6):**
- **Pages:** generated PDFs with numbered neutral pages, stored in a temporary blob root, so page rendering works on the disposable server. Today every seeded blob is missing.
- **Account:** test settings with an exam date.
- **Concepts:** a paper with at least one chapter that has more than 3 topics, for the cascade test.
- **Practice and mocks:**
  - a mockable document with a choice group, MCQ and descriptive items
  - an item with no answer text
  - an item with a space-aligned table answer
- **Attention:** a leftover with a best guess, and a flag.

## Lanes (after L0)
| Lane | Owns | Model |
|---|---|---|
| **L0** (integrator, serial) | C1–C8: API 1.2.0 and the client; keys, links and `useCursorList`; the `features/` props and plain implementations; the seed and browser-server changes; the layout tests; the S2 and S3 outcomes written into C4 | integrator |
| **A — library and attention (F1)** | `pages/library/**`, `pages/attention/**` (including Sources), `features/concepts/**`, `features/items/**`, and their unit and browser tests | Sonnet |
| **B — practice and mocks (F1)** | `pages/practice/**`, `pages/mocks/**`, and their tests. Uses `ItemView` and `ConceptTree` through their frozen props. | Sonnet |
| **C — today and plan (F2)** | `pages/today/**`, `pages/plan/**`, and their tests | Sonnet |

Merge order: A (it owns the shared features), then B, then C. Every check runs after each merge, and the integrator reviews screenshots of every new page (F0 lesson) before the owner does.

The 2.0 plan describes F1 and F2 as two lanes. This plan splits F1 into A and B, because F1 is about twice F2's surface (decision F12-3).

## Spikes
### S1 Real-data payloads and latency: done (2026-12-09)
**Method:**
- In-process against the dev DB, as account 5, inside one transaction that was rolled back.
- Page renders went to a scratch cache.
- Counts of `study_log`, `plan_entry` and `attempt` were the same before and after the run (0/0/0; 617 plan entries existed only inside the transaction).
- Evidence is in the session scratchpad. It moves to `data/spikes/F1-F2/` in L0.

**Placeholder:** your exam date isn't set, so the draft used **1 May 2027** inside the transaction, with your other settings unchanged: 20 h a week, all 6 papers, intervals 3/7/21/60.

| Request | Size | Time | Note |
|---|---|---|---|
| `/concepts/tree` P1 / P5 / P4 | 199 / 128 / 108 KB | 24 / 41 / 16 ms | 549 / 337 / 280 nodes. P6 has 4. |
| `/plan/draft` preview, 20 h a week | 277 KB | 20 ms | 617 entries, **1,177 unplaced, 10 overload weeks**, 28 pages a day, 143 study days |
| `/plan/draft` preview, 35 h a week | — | — | 1,055 entries, **1,066 unplaced**, 3 overload weeks, 49 pages a day |
| `/plan/draft` apply (20 h) | 277 KB | 240 ms | inside the rolled-back transaction |
| `/calendar`, 92 days | 109 KB | 44 ms | 429 planned entries. A month is 32 KB in 15 ms. |
| `/plan`, 92 days | 102 KB | 16 ms | |
| Page PNG, cold (study material / question paper) | 105–221 KB / 349–848 KB | 69–83 / 56–107 ms | warm: 4 ms |
| `/search` (`section 194J`, words) | 13 KB | 15–26 ms | |
| `/practice/next`, `/items/:id` | 4 / 3 KB | 30 / 8 ms | |
| `/attention`, first 50 | 28 KB | 42 ms | counts: extract 75, leftover 2,421, flag 0 |
| `/documents?mockable=true` | 38 KB | 51 ms | 102 papers |

**What the data shows:**
- **Answers are hard-wrapped PDF lines.** Lists keep their `(i)` markers. Computation answers keep their columns as runs of 3 or more spaces (`Amt. payable … ₹ 31,06,079`), but fraction layout is lost (`1+ 12 0.10 3`), as F0's S5 found for formulas.
- **1,724 of 6,237 published questions have no answer text, and 1,536 have no answer pages either.** Practice needs an honest "No answer extracted" state, and self-grading still works by checking the source.
- **Pages are heavy:** up to 850 KB per question-paper page. This is fine on the laptop, but at D1 over the tailnet the reader should prefetch only one page ahead.
- **Everything else is small and fast.** No API paging or caching work is needed for F1 or F2.

### S2 Answer-text layout: done (2026-12-09)
- Take 40 sampled answers (computation, lists, prose, MCQ) from the dev DB, read-only, into `data/spikes/F1-F2/`.
- Render three treatments in the S5 template:
  - (a) verbatim with `pre-wrap`
  - (b) lines reflowed into paragraphs, keeping list markers
  - (c) (b) plus lines with 3 or more space runs laid out as table rows
- Screenshot them for you in light and dark. This decides F12-2.

**Result** (40 answers: 16 computation, 12 list, 12 prose; `data/spikes/F1-F2/s2/`, with `layout.mjs` as the reference algorithm):
- (b) destroys computation tables (every row runs into one paragraph), so it's out.
- **(c) is chosen.** Space-aligned lines become table rows with right-aligned figures; a plain line between two table rows continues the row's label (a wrapped cell); list markers followed by spaces are not tables; a short capitalised line with no closing punctuation is a heading. Journal entries keep Dr./Cr. columns, though credit lines sit one column left, as printed.
- Remaining loss: an occasional merged paragraph where the source's lines are full width.
- Because it's a heuristic, `AnswerText` has a "Show as printed" toggle (verbatim, `pre-wrap`), and the source page stays beside it.

### S3 Drag and drop: done (2026-12-09)
- Try native HTML5 drag events on a day grid, driven by Playwright `dragTo` in Chromium and WebKit, plus the keyboard "Move to…" path.
- Fallback: `@dnd-kit/core`, if its release is old enough for the 14-day age guard, or keyboard and "Move to…" only.

**Result** (`data/spikes/F1-F2/s3/`): native HTML5 drag and drop (`draggable`, `dragover`, `drop`, `dataTransfer`) moves an entry in Chromium and WebKit through Playwright's `locator.dragTo`. Step-by-step `mouse.move` drags work in Chromium only, which is a Playwright WebKit limitation, so browser tests use `dragTo`. **No new dependency.** The keyboard path is "Move to…".

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|---|
| U1 | Reading hard-wrapped answer text | Computation answers are unreadable, so the reader is useless for P2–P4 | **Resolved (S2):** treatment (c) plus "Show as printed" | Verbatim `pre-wrap` | decided |
| U2 | Items with no answer (1,536) | Self-grading feels broken | "No answer extracted. Check the source." Grading stays available, and a flag is one click away. | — | no |
| U3 | Page weight (up to 850 KB) | A slow reader at D1 over the tailnet | Prefetch one page ahead; the browser cache keeps `private, max-age=86400` | A lower-dpi page variant (API change, D1) | no |
| U4 | The plan doesn't fit | Every draft shows red, even at 35 h a week, with all 6 papers and 4 passes by 1 May 2027 (S1) | F2 shows the overload and unplaced report first, linked to the Settings fields | Planner options such as fewer passes or a group-wise plan, decided separately | **yes** (F12-4) |
| U5 | Native drag and drop in WebKit | The drag-edit exit criterion fails | **Resolved (S3):** native, tested with `dragTo` | dnd-kit, or "Move to…" only | no |
| U6 | Mock timing and reloads | Losing a running mock, or a client clock that drifts from `deadline` | The countdown is computed from the server `deadline`; answers save immediately; resume uses `GET /mocks` (C1) | Resume by URL only (`/mocks/:id`) | via F12-1 |
| U7 | Lanes colliding on the tree and the item view | Merge conflicts or duplicated components | C4: frozen props in `features/`, owned by lane A, merged first | — | no |
| U8 | A 549-node tree (P1) | Slow rendering or noisy reading | Collapsed by default, rendering only expanded rows; measure in lane A | Virtualise | no |
| U9 | Rollover writes on GET (`/calendar` and `/plan/draft` call `_rolled`) | Background refetches write rows | L0 tests that a repeated `GET /calendar` writes no further rows; tests use only the disposable DB | — | no |
| U10 | Tests that check nothing (F0 U11) | Green suites over empty lists | Every list test asserts its denominator against the seed (>0) | — | no |
| U11 | Real data unlike the seed | Bugs only the owner hits | Exit 12: you run a real-data session after your exit 3 sign-in | — | yes (your time) |

## Owner decisions (taken by the owner on 2026-12-09: every recommended option)
- **F12-1 API 1.2.0 scope.**
  - (a) **Recommended:** the mock list, `unplaced_by_pass` and completeness in `/status`.
  - (b) The mock list only: the Sources view shows counts and runs without the have/missing matrix.
  - (c) No API change: mocks resume only by URL and have no history.
- **F12-2 Answer text: (c)**, reflowed with tables, plus "Show as printed" (S2). The alternatives were (a) verbatim and (b) reflowed without tables.
- **F12-3 Lanes.**
  - (a) **Recommended:** L0, then A, B and C in parallel worktrees on Sonnet.
  - (b) L0, then two lanes, F1 and F2, as 2.0-plan says. Slower, because F1 is about twice F2's size.
- **F12-4 The plan doesn't fit (U4):** F2 will show this either way. Your options for what follows:
  - (a) **Recommended:** set realistic settings yourself after exit 3 (exam date, hours, daily pages, papers), and decide on planner changes after F2, with the real report in front of you.
  - (b) Add a planner change to this stage now, such as fewer revision passes for low-weightage topics. This needs its own design and moves the stage end later.

## Exit criteria
| # | Criterion | Evidence |
|---|---|---|
| 1 | All checks green locally and in CI | ruff, strict mypy and pytest (with the 1.2.0 and seed tests); `pnpm format:check`, `lint`, `type-check`, `check:api`, Vitest, build, `check:size`, test build; Playwright on Chromium and WebKit. Exit codes are captured before any pipe. |
| 2 | Contract | The 1.2.0 snapshot test passes; `check:api` is fresh; no hand-written API shapes |
| 3 | Practise and view the source | Browser test: practise one MCQ (auto-scored) and one descriptive item (self-graded), open its source page, and see the highlighted block. The attempt count rises by exactly 2. |
| 4 | Timed mock | Start a mock with a short limit, answer an MCQ and a choice-group question, then reload and resume. Finish at or after the deadline, and see a result whose awarded marks match the server's `MockResult`. |
| 5 | Cascade on today | Mark a chapter: the preview names its N > 0 topics, applying shows all N learnt on Today and today's calendar cell, and unmarking with confirmation removes exactly N |
| 6 | Past day | Navigate to a past day from the calendar; it shows that day's marks and none of today's |
| 7 | Drag-edit | In Chromium and WebKit, drag an entry to another day, and also move one with "Move to…" by keyboard. Both persist after a reload, show as manual, and survive a re-applied draft. |
| 8 | Attention | Tag a leftover in one click: the leftover count drops by 1 and the item shows a manual tag. Raise a flag on an item, see it on Attention, and resolve it. |
| 9 | Search | `194J` returns the seeded section-194J item with the key shown; a word query returns concept and item hits |
| 10 | Accessibility and layout | axe finds 0 serious or critical violations on every new page, light and dark, in both browsers. Keyboard-only runs of practice, marking and "Move to…". 375 px: no horizontal scroll. Margin cells share one column on every new page. |
| 11 | Speed | Initial JS ≤ 250 KB gzip, with every page lazy. Locally against the dev DB, read only: the P1 tree is interactive in under 1 s, a cold source page appears in under 500 ms, and the calendar month in under 1 s. |
| 12 | Real data (owner) | With your real settings (saved 2026-12-09), you preview and apply a draft, mark one topic, practise one question and run a short mock on your account. The integrator checks the rows that were written, read-only. |
| 13 | No side effects | Browser tests use only disposable databases. Dev DB counts before and after the agents' runs are equal; the owner's exit 12 writes are expected. |
| 14 | Look | The integrator reviews screenshots of every new page, light and dark, then the owner. Red appears only for overdue, rolled-over, outdated and the margin rule. |
| 15 | Retro | `docs/stages/F1-F2-retro.md` and the README row |

## Lessons carried in
- **Freeze layout rules as tests in L0** (F0): C7.
- **The integrator looks at the screenshots before the owner does** (F0): exit 14.
- **Clean up on every exit path:** check for leaked `castudy.disposable` containers after each run.
- **Read a test duration past 30 s as a suspended laptop, not as flakiness** (F0).
- **Real data finds what fixtures miss** (B2, B4): S1 found the missing exam date, the overload at 35 h and 1,536 items without answers.
- **Cheapest model that fits:** the lanes are Sonnet. No Haiku audit, because the stage creates no content.

## Rough size
- L0: about a day (API 1.2.0, the seed with generated PDFs, `features/` props, keys and links).
- Lanes A, B and C: about a day each, in parallel.
- Integration, screenshots and evidence: about a day, plus your exit 12 session.
- Stage branch: `f1-f2`, merged into `v2`.
