# U1 — Minimal UI: detailed stage plan

Status: **approved 2026-12-24** (D1 a, D2 a), with the owner's change: use the laptop's full width. Built on `u1-minimal-ui`; see [U1-retro](U1-retro.md). Changes made while building are marked **As built**.

Inputs:
- [R1-retro](R1-retro.md): the previous stage's retro
- **Owner decisions, 2026-12-24:** direction A ("Next up") with direction B's week strip; one tick marks a chapter on Today; laptop first
- **Mock-ups:** the private canvas "CA Final study: UI directions" (screens listed under "Design")
- A review of the 0.3.1 UI at 1280 × 800 on a disposable copy of the dev database

This stage **replaces F0-1** (the ledger look), F0's margin-column rule and F12's P4 (phone menu).

## Goal
A calm app for someone studying all day: it opens on the next chapter, shows only what helps with that chapter, and keeps everything else one step away. No feature or stored data is lost.

## Findings
| # | Finding (real plan, 24 Dec 2026) | Fix |
|---|---|---|
| 1 | Today is 3,381 px tall with 116 links and buttons, for 32 topics in 9 chapters | One next chapter, then one row per chapter |
| 2 | Nine navigation entries, several about the same chapter | Four: Today, Study, Practice, Progress |
| 3 | A chapter's pages, sheet and questions are on three separate pages | One chapter page with Read, Summary and Questions |
| 4 | Mocks is 19,512 px tall (102 startable papers) | A grid: attempt and series by paper, latest two attempts first |
| 5 | Concept paths, block counts, scoring rules and extraction problems appear beside study content | Removed from study pages, or moved behind the account menu |

## Scope
**In:**
- new tokens, typeface, shell and layout
- every page restyled, light and dark
- the new Today, chapter page, Practice home, Progress and Calendar
- API **1.7.0**: marking and unmarking planned entries in one request (C1)
- every old address keeps working

**Out:** planner logic, content, extraction, revision-sheet text, new analysis, a database migration, and the release to caf-home (the owner's word, by the upgrade runbook).

## Design
| Token | Light | Dark | Use |
|---|---|---|---|
| ground | `#FFFFFF` | `#111815` | page |
| ink | `#16201B` | `#E8EEEA` | text |
| grey | `#5E6B64` | `#A3B0A9` | secondary text |
| line | `#E6EAE7` | `#26302B` | row dividers |
| tint | `#EEF4F0` | `#1E2B25` | the selected item |
| green | `#0B6B47` | `#6FD3A4` | actions and progress only |

- **Type:** Instrument Sans (OFL, self-hosted) for the interface. Plex Serif stays for ICAI text and sheets.
- **Layout:** the full laptop width (up to 1,680 px) in two columns, so a page rarely scrolls. No sidebar, margin column, panels or shadows. Text lines stay under about 80 characters: extra width goes to a second column or a larger source page, never to longer lines. Below about 1,000 px the columns stack.

  | Page | Left | Right |
  |---|---|---|
  | Today | week strip, next chapter | the day's other chapters |
  | Chapter | topics | the ICAI pages, two side by side when they fit |
  | Question | question or case text | options or answer |
  | Practice | questions from today | timed papers |
  | Progress | marks covered | what to study next |
  | Calendar | month | the chosen day's chapters |
- **One main action per screen.** Rows are links or checkboxes, never rows of buttons.
- **Copy:** verbs first ("Read Audit Evidence"), full units, no internal codes.

**As built:** a fifth entry, **Exam patterns**, was added after the owner's first look, for the per-paper analysis.

| Entry | Contains | Replaces |
|---|---|---|
| Today | week strip, next chapter, the day's other chapters, revisions due | Today |
| Study | papers and chapters; chapter page with Read, Summary, Questions | Library, Revise, Plan › Topics |
| Practice | questions by chapter, timed papers, results | Practice, Mocks |
| Progress | marks covered, what to study next, calendar, plan changes, per-paper analysis | Plan, Analysis |
| Account menu | Settings, content problems, sources, sign out | Settings, Attention |

Search is an icon in the header on every page. Choosing a day in the strip shows that day in place. Practice and mock sessions hide the navigation.

## Contracts (frozen in L0)
- **C1 Entry marks, API 1.7.0 (additive):** `POST /api/study/entry-marks` and `POST /api/study/entry-marks/undo`.
  - Body: `entry_ids`, `include_earlier` (default false), `apply` (default false: preview).
  - A mark logs only those entries' topics, dated today, in one transaction, by the existing rules in `castudy/study/rules.py`. Parents complete only when every topic under them is done.
  - A missing earlier pass returns `409 pass_order` and logs nothing, unless `include_earlier` is true.
  - Undo removes those topics' marks for that pass and reopens their parents. With `include_earlier` it also removes earlier passes logged today for the same topics. It refuses if a later pass depends on them.
  - Entries of another account return 404. `POST /api/study/marks` doesn't change.
- **C2 Chapter rows:** `chapterRows(entries)` groups by chapter and pass. The first unfinished row is the next chapter; order is the planner's.
- **C3 Navigation:** `manifest.ts` holds the four entries and the account menu. `lib/links.ts` stays the only way to link across pages. **As built:** no address was removed, so no redirects were needed. One was added: `/practice/choose`.
- **C4 Components:** `ui/index.ts` gains `WeekStrip`, `ChapterRow`, `NextUp` and `PaperGrid`; margin components go once no page uses them. **As built:** `ui` gains only `Columns`; the week strip, next chapter, chapter list and timed-paper grid each serve one or two pages and live there. The margin components stay as a right-hand notes column.
- **C5 Layout test:** `expectOneMarginColumn` is replaced by `expectPageGrid` (columns share their top and edges; no horizontal scroll). No behavioural test or golden fixture is weakened. **As built:** `expectPageGrid` is new; `expectOneMarginColumn` stays and checks each column separately.

## Lanes
The integrator builds these in order, with every check after each one (D2).

| Lane | Files | Delivers |
|---|---|---|
| L0 | `castudy/api`, `castudy/study`, OpenAPI and client, `web/src/{styles,ui,shell,lib}` | C1–C5, tokens, font, header, redirects |
| A | `pages/{today,plan}` | Today, calendar, plan changes |
| B | `pages/{library,revise}`, `features/` | Study, the chapter page, reader, search |
| C | `pages/{practice,mocks}` | Practice home, sessions, timed papers |
| D | `pages/{analysis,settings,attention,sign-in}` | Progress, account pages, removal of unused CSS |

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|---|
| U1 | What ticking a chapter does today | Unread topics get logged | **Checked:** `POST /api/study/marks` cascades to the whole chapter. Foreign Exchange has 1 topic planned today and would log 18. 600 of 751 planned chapter groups cover only part of a chapter. Hence C1 | One request per topic, which can half-finish | no |
| U2 | Revision rows whose earlier pass isn't marked | The tick is refused | **Checked:** all three Revise chapters on 24 Dec return `409 pass_order` | D1 (b) | **yes**, D1 |
| U3 | Page numbers per topic | "Page 1 of 12" may not be possible for every topic | **Checked:** every topic has a page range; 3 Paper 6 chapters have none | Open at the topic's first page, without a count | no |
| U4 | Chapters without a sheet (only Paper 1 has them) | An empty Summary tab | Show the tab only when a sheet exists | — | no |
| U5 | Bundle size with a new font | Over the 250 KB limit | Subset the variable font; `check:size` | Fewer weights | no |
| U6 | Lost features during the move | Something used daily disappears | **Checked:** see the inventory below | Keep the old page at its address | no |

## Inventory (U6)
Compared by script with the code before U1: no API call and no address was removed. Four labels are gone:

| Old action | Now |
|---|---|
| "Practise this topic" on a concept | "Practise these" on the chapter's Questions view |
| "Open the source page" in practice | "Show the source page", which opens it in place |
| "Show more papers" in Mocks | "Show earlier attempts" |
| "Back to mocks" | "Back to Timed papers" |

Moved: the per-pass progress table is under Progress, "Show details"; what was learnt on a day is in the calendar's day panel; Settings, content problems and Sign out are in the account menu.

## Owner decisions (2026-12-24: D1 a, D2 a)
- **D1 Ticking "Revise" when the first read isn't marked:** (a) ask once, "Mark the first read as done too?" *(recommended)*; (b) show no tick on that row until the first read is marked.
- **D2 Who builds:** (a) this session, lane by lane, without subagents *(recommended: your subagent CLIs are set up read-only, and these lanes write code)*; (b) subagents in worktrees, as the stage protocol describes.

## Exit criteria
| # | Criterion | Evidence |
|---|---|---|
| 1 | All checks green | ruff, strict mypy, pytest; web format, lint, types, API, Vitest, build, size; a fresh `build:test`, then Playwright in Chromium and WebKit |
| 2 | A chapter tick logs only that day's topics | API tests: partial chapter, all-or-nothing, pass order, undo, another account; browser test: tick, reload, untick |
| 3 | Nothing lost | The U6 inventory complete; every old address still opens (browser test) |
| 4 | Today fits | On a copy of the real plan with 9 chapters: no vertical scroll at 1440 × 820 or 1280 × 800, one primary button |
| 5 | Practice home is short | At most 1,200 px before "Show earlier attempts" |
| 6 | No internal wording | Browser test: no concept path or scoring rule on Today, Study or Practice |
| 7 | Accessible | axe: 0 serious or critical, light and dark; keyboard-only Today and practice; no horizontal scroll at 375 px |
| 8 | Look | Screenshots of every page against the mock-ups, then the owner's review |
| 9 | No side effects | Tests use disposable databases; dev row counts unchanged |
| 10 | Docs | Retro, stage table, web README |
