# F1/F2 polish — Today grouping and the look review fixes: detailed plan

Status: **built 2026-12-11 on branch `f12-polish`** (approved by the owner 2026-12-11; P1 a, P2 a, P3 a, P4 a). See the retro at the end. The Claude in Chrome pass on real data and the owner's look review (exit 10) are still to do.

Inputs:
- [F1-F2 retro](F1-F2-retro.md): F1 and F2 built; the owner's look review (exit 14) still pending; small follow-ups listed under "Open items"
- **The look review on 2026-12-11** (Claude in Chrome, the owner's real account, read only, 1440 px and 425 px, light and dark): every page renders with no console errors and no horizontal scroll at narrow width, and the S5 look holds. The problems are density, unlabelled numbers, detached labels and internal wording. The findings are listed below as R1–R18.
- [F0-plan](F0-plan.md): the design system and the margin-column rule (C7)

The F1-F2 retro already covers what happened in F1/F2, so this follow-up has no separate retro. It runs before D1, and the stage table in the README gets an "F12 polish" note.

## Goal
Fix what the look review found so that daily use on real data reads cleanly. Today is grouped by paper and chapter. Every number says what it counts, every label sits next to its value, and no internal term reaches the screen. The S5 tokens, typefaces and components stay as approved.

## Findings this plan fixes (from the 2026-12-11 review)
| # | Page | Finding | Fix |
|---|---|---|---|
| R1 | Plan › Draft | Summary numbers (143, 160, 5,268) sit in the margin, about 75 px from their labels. "16109 pages" has no thousands separator. "fits" floats alone in the margin. | A `dl` of value + label pairs inside the panel. The fit result becomes a status line at the top of "Does it fit?". All counts go through `formatCount`. |
| R2 | Practice | "340 itemsPractise": no gap between the item count and the action. | The row actions move to the tree row's action slot (C3). |
| R3 | Practice › By document | Question papers with 0 items still offer Practise. | Hide documents with 0 practisable items, with a count line saying how many are hidden. |
| R4 | Plan › Weeks | Renders the whole month: 1,084 rows, about 39,000 px. Opens on 11 empty past days. | One summary line per day (pages planned and learnt, topic count), opened on click. Past days with nothing planned fold into one line. The view starts at the current week. |
| R5 | Today | A flat list of about 33 topics (160 pages). | Grouped by paper, then chapter (C1, C2). |
| R6 | Today | "rolled over from 10 Dec 2026" repeats in red on every rolled-over row. | One line per group, "4 rolled over from 10 Dec". Each row keeps a short red "rolled over" marker (F1-F2 exit 14 allows red for rolled-over). |
| R7 | Today | Long titles push Practise and Mark onto a second line, so row heights jump. | A fixed row grid: title and code wrap in their own column, and the actions stay right-aligned on the first line. |
| R8 | Today | The margin's "1 / page" stacks on two lines and looks attached to the row above. | One line, "1 p", baseline-aligned with the row's title. |
| R9 | Today › Progress | A run-on sentence for each paper. Paper 6 reads "0 of 0 pages read". | A table: paper × pass, topics done / total, then pages. Paper 6 (citation-only, B3 U5) shows "cited by section, no page count". |
| R10 | Library, Topics, Practice | Tree counts "0/122" and "1.75%" have no unit. Paper 1 says "17 chapters" but lists 5 modules. | A column header row in `ConceptTree` ("Topics studied", "Exam weight"). The paper line counts what it lists ("5 modules, 17 chapters"). |
| R11 | Topics | The cascading "Mark as studied" link sits right beside the chapter name. | It moves to the row's right-hand action slot, as a quiet button, and keeps the existing preview and confirmation. |
| R12 | Mocks | The imported mocks all read "Imported from v1", with no paper and a fake "00:00". | Use the v1 label and paper (C4): "MTP Series 1 (Sep 2026), Paper 4". Show the date only, no time. |
| R13 | Mocks | The startable papers wrap unevenly with the button inline. Dates show as "2026-05". | A table with columns Paper, Attempt ("May 2026") and Start. |
| R14 | Reader | The source page (1,241 px image shown at 422 px) is unreadable and scrolls away. No mark between the question and the answer. | The source panel sticks within the viewport. A "Larger page" toggle switches the columns from 55/45 to 40/60. "Answer" becomes a subheading above the answer text. |
| R15 | Search | "Matched keys: INDAS:115". No concepts found for "Ind AS 115", although 2 concept titles name it. | Show keys as printed ("Ind AS 115"). Concept search matches titles by the key's printed forms (C5). Results get row separators and lose the repeated key chip. |
| R16 | Settings, Revise, Attention | Dev wording: "At v1's 20 hours … (measured in B4)", "cutover (stage R1)", raw codes like "mcq: no key although…". | Plain copy (C6). Settings shows the live fit from the last draft instead of a B4 number. Attention maps each problem code to a sentence. |
| R17 | Shell | "Signed in as Admin" (the Auth0 profile name). At 425 px the rail takes three rows. | P2 decides the name. At narrow widths the rail becomes a top bar with the app name and a Menu button that opens the rail as a sheet. |
| R18 | Small things | The calendar shows "/0 learnt" on future days and doesn't dim other months' days. The margin note wraps one word per line. The Library Search button sits below the field's line. The number fields are full width. Chapter titles are in ALL CAPS. | Future days show planned pages only, and other months' days are dimmed. The note moves under the month heading. The Search button aligns to the input. Number fields get a width fitted to their content. Title casing per P1. |

## Scope and non-goals
**In:** R1–R18. API **1.3.0**, additive and read-only (C2, C4), plus the concept-search change (C5, no contract change). Browser specs for each fix, an axe run and the integrator's screenshot pass.

**Out:**
- **New tokens, fonts or components beyond C3:** this is a fix-up pass inside the approved S5 system.
- **Bulk "mark this chapter group" on Today:** the existing cascade marks the whole chapter, not just today's topics, and a second meaning would confuse.
- **The F1-F2 retro's small follow-ups** (`page` filter on items, an untimed mock, Settings anchors): they stay listed there. The exception is the shared text-link style, which C3 covers.
- **Planner logic, D1 and R1.**

## Design direction (inside the S5 system)
The S5 tokens and type stay. The one new idea is that **Today reads like a day's reading list for a desk, not a feed**:
- **Hierarchy comes from structure, not decoration.** Each paper is a panel heading with its day total. Each chapter is a subheading carrying its count and pages. Topic rows are plain and quiet. The paper totals are the only bold figures in the margin, so the margin reads as a running page count down the day.
- **Red stays rare:** rolled-over and overdue only, as F1-F2 exit 14 already says.
- **One motion:** opening a Weeks day or a Today group shows its rows with the existing disclosure transition, and respects reduced motion. Nothing animates on load.

```
 margin | Today
        | 143 days to the exam on 3 May 2027
 160 p  | Planned today                        33 topics
        | ─────────────────────────────────────────────
  71 p  | Paper 2  Advanced Financial Management
        |   Securitisation · 4 topics · 4 rolled over from 10 Dec
   1 p  |   First read  Introduction       P2/C7/T1   Practise  Mark
   1 p  |   First read  Concept and Def…   P2/C7/T2   Practise  Mark
        |   Foreign Exchange Exposure and Risk Management · 18 topics
   3 p  |   First read  Introduction       P2/C10/T1  Practise  Mark
```
Copy rules: name things the way a CA student does ("Exam weight", not "weightage share"). Counts always carry their unit. Dates follow `lib/format` everywhere, including months ("May 2026").

## Contracts (frozen in L0, after approval)
- **C1 Today grouping, client side:** `groupEntries(entries) → Paper[] → Chapter[] → Entry[]` in `pages/today/grouping.ts`. Papers come in paper order. Chapters keep the planner's order (the earliest `planned_day`, then the path). Totals are the sum of `pages`. Unit tests use the seed and the real payload shape. Each group opens by default and can be collapsed, and the collapsed state lasts only for that page view.
- **C2 `PlanEntryOut.chapter: ConceptRef | null`** (API 1.3.0, additive): the entry's nearest chapter-kind ancestor, or the module where a paper has no chapters, or `null` for a paper-level entry. It's filled by one join on `concept.path` prefixes in the same query; the test checks query counts. Calendar and Today both receive it.
- **C3 `ui/` additions (design system owner):**
  - `TextLink`: the shared text-link style the retro asked for
  - `TreeRow` gets an `actions` slot that stays right-aligned, with a gap
  - `ConceptTree` gets a `columns` header prop
  - `StatList`: a `dl` of value + label pairs

  Props are frozen in `ui/index.ts`, and the `/design` gallery gets entries for them.
- **C4 `MockSummary.imported: {label: str, paper: int | null} | null`** (API 1.3.0, additive): read from `composition.v1`. The three real imported rows have `label` and `paper` (checked 2026-12-11, read only). New mocks return `null`.
- **C5 Concept search with citation keys:** when a query has keys and no ranking words, `search_concepts` matches titles against each key's printed forms (Ind AS 115 → `ind\s?-?as\s?-?115`), using one regex per key. The response shape doesn't change. On the dev DB, "Ind AS 115" matches 2 concept titles today (checked read only).
- **C6 Copy table:** `lib/copy.ts` maps Attention problem codes to sentences, with a unit test asserting that every code the API emits has an entry. Settings and Revise copy change in place.
- **C7 Layout tests stay:** `expectOneMarginColumn` runs on every changed page. A new `expectRowActionsOnFirstLine` check for Today, Topics and Practice rows runs at 1440 px and 1024 px.

## Lanes (after L0)
| Lane | Owner (model) | Files | Covers |
|---|---|---|---|
| L0 | integrator | `castudy/api` (C2, C4), the OpenAPI snapshot and generated client, `ui/` (C3), `lib/format` (`formatCount`, `formatMonth`), `lib/copy.ts` (C6), the browser seed (chapter titles, an imported mock with a v1 label, a 0-item question paper, a rolled-over entry across two chapters) | C1–C7 frozen; R10 (`ConceptTree` is shared) |
| A Today and Plan | Sonnet, worktree `polish-a` | `pages/today/`, `pages/plan/` | R1, R4–R9, R11, the calendar parts of R18 |
| B Library, Practice, Mocks, Attention | Sonnet, worktree `polish-b` | `pages/{library,practice,mocks,attention}/`, `castudy/library/search.py` (C5) | R2, R3, R12–R15, the Attention part of R16, the Search button in R18 |
| C Shell and Settings | integrator, after A and B are merged | `shell/`, `pages/{settings,revise}/` | R17, the Settings and Revise parts of R16, the field widths in R18, title casing (P1) |

A and B share no files, and both code only against C1–C7. The integrator merges A, then B, rerunning every check after each merge, then does C, then the screenshot pass.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner decision? |
|---|---|---|---|---|---|
| U1 | Where chapter titles for Today come from | Grouping needs a title the entry doesn't carry | **C2**, an additive API field | Build a path → title map from the cached concept tree on the client | **yes**, P3 (contract change) |
| U2 | Imported mocks' paper and label | The list still reads "Imported from v1" | **Checked:** `composition.v1` has `label` and `paper` on all 3 rows. C4. | Show "Imported from v1, Paper n" from the client | covered by P3 |
| U3 | Concept search with keys | The fix might match nothing on real titles | **Checked:** a regex on titles matches 2 concepts for Ind AS 115 | Concepts of the matched items (top 5 by `item_concept` count) | no |
| U4 | Source page zoom | Too blurry at 2× | **Checked:** the image is 1,241 px wide and shown at 422 px, so it has about 3× headroom | Link to "Open this page on its own" | no |
| U5 | Chapter titles in ALL CAPS (as printed) | A display transform could mangle acronyms ("IND AS", "FTP", "NBFCS") | **Checked 2026-12-11 (read only):** only 16 of 1,502 titles are ALL CAPS, all P1/P3/P5 chapter or module titles. Display-time sentence case applies only to all-caps titles, with a short acronym list (Ind AS, FTP, NBFCs, GST, SA) unit-tested on those 16. The stored titles don't change. One title ends in "LEARNING OUTCOMES", an extraction leftover; it goes to the B3 carry-ins and isn't fixed here. | Leave them as printed | **yes**, P1 |
| U6 | The rail's account name | "Admin" is the Auth0 profile name, not editable in the app | Drop the name from the rail. Show "Signed in as <email>" in Settings. | An editable display name (API change) | **yes**, P2 |
| U7 | Weeks view with every entry collapsed | Losing the drag-edit target days | Drag and "Move to…" still work: opening a day shows its rows as now, and a collapsed day is still a drop target (Playwright in both browsers) | Keep the current day open by default | no |
| U8 | Phone navigation | A top bar plus a menu sheet is one more pattern to keep accessible | The rail becomes a sheet with the same links, focus trap and Escape. Axe checks it at 375 px. | A plain wrapped rail, tightened to two rows | **yes**, P4 |
| U9 | Today grouping on a light day | One topic under one heading looks heavy | Groups with a single entry render without the chapter subheading | — | no |

## Owner decisions (taken 2026-12-11: every recommended option)
- **P1 Chapter title case:** (a) display in title case with an acronym list, stored text unchanged *(recommended)*; (b) leave as printed.
- **P2 Rail name:** (a) drop it from the rail and show the email in Settings *(recommended)*; (b) keep the profile name; (c) an editable display name (API change, more work).
- **P3 API 1.3.0:** (a) the additive `PlanEntryOut.chapter` and `MockSummary.imported` *(recommended)*; (b) no contract change, client-side fallbacks for both.
- **P4 Phone navigation:** (a) a top bar with a Menu sheet *(recommended)*; (b) a bottom tab bar with Today, Plan, Library and Practice, plus More; (c) keep the wrapped rail, tightened.

## Exit criteria
| # | Criterion | Evidence |
|---|---|---|
| 1 | All checks green locally and in CI | ruff, strict mypy and pytest (with the 1.3.0 snapshot); `pnpm format:check`, `lint`, `type-check`, `check:api`, Vitest, build, `check:size`, test build; Playwright on Chromium and WebKit. Exit codes are captured before any pipe. |
| 2 | Today grouped | Browser spec on the seed: one heading per paper and per chapter, and the counts and page totals match the seed (> 0). Rolled-over entries show one group line plus a marker on each row. Single-entry groups have no chapter subheading. |
| 3 | Rows hold their shape | `expectRowActionsOnFirstLine` passes for Today, Topics and Practice at 1440 px and 1024 px. No text runs together (R2): the accessible name of each Practice row's link is exactly "Practise". |
| 4 | Weeks view is short | The seeded month renders ≤ 1 summary row per day plus the folded past line. Opening a day shows its entries. Drag and "Move to…" still pass (F1-F2 exit 7). |
| 5 | Numbers carry units and sit with their labels | The Draft summary is a `dl` whose `dt`/`dd` pairs share a row. The tree header names both columns. Every count of 1,000 or more has a separator (unit test on `formatCount` and a spec on the Draft). |
| 6 | Mocks and search read plainly | An imported seeded mock shows its v1 label and paper. The startable list is a table with "Month YYYY" attempts. "Ind AS 115" on the seed returns ≥ 1 concept, and the keys show as printed. |
| 7 | Reader | The source panel stays in view after scrolling the answer by 1,000 px. "Larger page" changes the split. "Answer" is a heading. |
| 8 | No internal wording | A spec asserts that "INDAS:", "stage R1", "measured in B4", "v1's" and raw `mcq:`/`pairing:` codes are absent on Search, Revise, Settings and Attention. The C6 unit test covers every problem code. |
| 9 | Accessibility and phone | Axe: 0 serious or critical issues on every changed page, light and dark, in both browsers. At 375 px: no horizontal scroll, navigation per P4, keyboard-only use of the menu, and calendar cells don't clip. |
| 10 | Look | The integrator's screenshot pass on every changed page (light, dark, 1440 px, 375 px), then a Claude in Chrome pass on the owner's real account, read only, with the owner signed in. Then the owner's look review, which also closes F1-F2 exit 14. |
| 11 | No side effects | Tests use only disposable databases. Dev DB row counts before and after the agents' runs are equal. |
| 12 | Docs | A retro section in this file, the README stage row, and the F1-F2 retro's follow-up list updated |

## Lessons carried in
- **The screenshot and real-data passes find what tests don't:** F1-F2 found 3 issues that way, and this review found 18 on real data. Exit 10 keeps both.
- **Freeze layout rules as tests in L0** (C7).
- **The cheapest model that fits:** the lanes are Sonnet. The integrator does L0 and lane C.

## Rough size
- L0: about half a day.
- Lanes A and B: about half a day to a day each, in parallel.
- Lane C, integration and screenshots: about half a day, plus your look review.
- Branch: `f12-polish`, merged into `v2`.

## Retro (2026-12-11)
**Built:** L0 (`62a8c12`, `42cddda`), lane C (`6cb57ba`), lane A (`168afee`, merged `fcf6217`), lane B (`075d004`, merged `828db4e`), and integration fixes (`7de250a`, `355afde`, `eab47ac`).

**Exit criteria**
| # | State | Evidence |
|---|---|---|
| 1 | met | ruff, format and strict mypy clean. pytest 501. Vitest 126. lint, type-check, format, `check:api` and the build pass. Initial JS is 117 KB gzip. Playwright: 230 passed after both merges (7.7 min), then the affected specs again after each integration fix. See "Final run" below. |
| 2 | met | `c-polish.spec`: paper and chapter headings, totals computed from `/api/calendar`, the "2 rolled over" line, no subheading for single entries |
| 3 | met | `expectRowActionsOnFirstLine` on Today, Topics and Practice at 1440 and 1024 px. Practice links are named exactly "Practise". |
| 4 | met | Weeks: one row per day plus the folded past line. The drag-edit specs pass in both browsers (a collapsed day is still a drop target). |
| 5 | met | The Draft summary is a `StatList` (`dl`). The tree column header comes from L0. `formatNumber` is used throughout. |
| 6 | met | The imported mock shows its v1 label and paper with no Resume. Start and "cannot be a mock" are tables with "Nov 2026" attempts. "Ind AS 116" lists concepts. Citations are printed with their Act and only when matched. |
| 7 | met | The reader's source panel is sticky, "Larger page" changes the split, and "Answer" is a heading, while the MCQ key is still highlighted |
| 8 | met | Specs assert there's no `INDAS:`, `stage R1`, `measured in B4`, `v1's` or raw check codes. The C6 test reads every check name from `castudy/extract/checks.py`. |
| 9 | met | Axe passes on every changed page, light and dark, in both browsers. 375 px: no sideways scroll, and the menu rail works by keyboard (Escape and focus return). |
| 10 | partly | Integrator screenshots of the merged build are in `data/spikes/F12-polish/build-shots/` (plus lane shots in `lane-a/` and `lane-b/`). The Claude in Chrome pass on the owner's real data (read only, 2026-12-12, 1440 px) covered Today, Calendar, Topics, Draft (preview only, not applied), Search, Library, Documents, Practice, Mocks, Attention and Settings, and found three issues, now fixed (see below). The window wouldn't resize, so 375 px rests on the Playwright specs. **Open:** the owner's look review. |
| 11 | met | Browser tests use disposable databases. The agents ran only read-only queries against the dev DB (title, mock and check-code distributions). |
| 12 | met | This retro, the README row, and the F1-F2 follow-up list (the shared text-link style is done) |

**Deviations from the plan**
- **P4:** the narrow-width menu is a disclosure (the links show in place under the bar) instead of a sheet with a focus trap. It has the same links, Escape returns focus to the button, and it closes on navigation, with less code and nothing to trap. WebKit doesn't focus a clicked button, so Escape is listened for on the document while the menu is open.
- **R16:** Settings shows plain advice linking to the draft (`lib/links.draftHref`) instead of "the live fit from the last draft": no API keeps the last draft's result, and adding one was out of scope.
- **U5:** the unit test uses invented titles in the same shape as the 16 real ALL CAPS ones; the real titles stay out of the repo. A local spike on the 16 real titles found that "Indian" needed keeping, and it was added. "India" and "Indian" are kept along with the acronyms.
- **R14:** lane B first rendered the answer outside `ItemView`, which lost the MCQ key highlight. The integrator added `ItemView.answerHeading` instead. The MCQ line now reads "Correct option: B" everywhere.
- **R3 and R13:** lane B also made "Papers that cannot be a mock" a table. That table still lists documents with 0 items (practice hides them); left as is.

**Found at integration (none by the lanes' tests)**
- **The reader's lost MCQ highlight:** fixed with `answerHeading`.
- **The imported mock offered "Resume":** the seed lacked `finished_at`, unlike the importer. Imported mocks now never count as open.
- **A bare "194J" printed six citations:** one for every default Act. Only matched keys are shown now, once each, with the Act.

**Found on real data (Claude in Chrome, 2026-12-12; none by the tests or the seeded screenshots)**
- **One-topic chapters had no heading on Today**, so "Drawbacks of Mutual Fund" (C8) and "International Working Capital Management" (C11) read as part of "Securitization" (C7), whose heading said 5 topics above 7 rows. C1's "no subheading for single entries" was wrong whenever a paper had several chapters. Now every chapter has a heading; only a paper's lone one-topic chapter goes without. `c-polish.spec` now asserts a one-topic chapter's heading.
- **Mock history dates wrapped to two lines** ("30 Sep / 2026") beside one-line rows, so each year sat beside the next mock. `formatShortDate` drops the current year, and `b-polish.spec` counts the note's lines (it fails on the old page). Buttons no longer wrap ("Start / mock").
- **Documents' margin notes ran to three lines** ("Paper 4, / Nov / 2026") and drifted away from their rows. Documents is now a table (Document, Kind, Paper, Attempt, Items, Pages), like Practice's.
- **Not a bug:** question papers show 0 items because questions are filed under the suggested answers. Worth a word on the page later.

**Lessons**
- **The integrator's screenshot pass found three issues again** that 230 tests didn't, and the real-data pass found three more that the seed couldn't show (several chapters in one paper on one day, a run of dated rows, long document notes). Keep both passes in every stage. A seed shape should cover "many of them in a row", not just one of each.
- **Lanes that can't edit a shared component will route around it.** Lane B reimplemented the answer block instead of asking. The brief should say "if a fix needs a shared prop, report it instead of reimplementing".
- **Parallel lanes need their own browser-server ports** (`CASTUDY_BROWSER_PORT`): lane B's first full run reused lane A's server on 8765.
- **The session ended mid-lane:** both lanes resumed from their uncommitted worktrees with no loss. Lanes should commit once early (a WIP commit on their branch) so a restart is cheaper.
- **The running `caf2 serve` on :8000 must be restarted after an API change:** the integrator's attempt to stop it was blocked, so the owner restarts it before the real-data pass.

**Final run** after the real-data fixes (2026-12-12): format, lint, type-check, `check:api`, Vitest 128, build, size and `build:test` all exit 0. Playwright **230 passed** (7.8 min, Chromium and WebKit), exit 0. No backend change since pytest 501. An earlier run on `eab47ac` also passed 230. No disposable containers were left behind (only `castudy2-db-1` and v1's `ca_study_guide-db-1` running).

**Follow-ups found while doing F1-F2 exit 12 on real data (2026-12-12)**
- **Fixed now (`6070cf9`):** after answering an MCQ in practice, every option looked the same, because disabled buttons lost the chosen style. The chosen option and the key are now marked ("your answer", "correct"), and the key is stated once.
- **Open, worth a small stage before or alongside D1:**
  - **A mock shows the source page from the Suggested Answers PDF beside each question,** which can reveal answers under exam conditions. Hide the page during a running mock, or show the question paper's page instead.
  - **Clicking a question in a running mock doesn't bring it into view:** it sits below a list of about 30 rows.
  - **Some mock labels read "QMCQ 13"** in the running mock but "MCQ 13" in the result.
  - **Some MTP document titles are garbled** ("Series â€" I"): UTF-8 read as Latin-1 where the titles were captured.
  - **Once a topic is marked on Today, "Practise" jumps sideways** into the button's slot.
  - **Question papers list "0 items"** because questions are filed under the suggested answers. Say so on the page.
  - **"no marks" wraps in the mock's margin.**

