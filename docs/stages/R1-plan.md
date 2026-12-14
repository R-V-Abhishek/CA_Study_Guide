# R1 Revision sheets (FR first): plan

Status: **approved 2026-12-14.** The owner decided P1–P4 and O1–O4 the same day (below), after spikes S1–S6. **The release plan changed:** A1 ships now as release 0.2.0 on its own (P4 revised), and the FR sheets follow in a later release.

## Why this stage
The 2.0 plan's one labelled exception to "no LLM produces content" ([2.0 plan](../2.0-plan.md), "Exception, revision sheets"): one condensed, cited and verified sheet per study unit, like the owner's college revision pages. Agents draft them at development time from the unit's own source pages, and the app never calls an LLM. A1 supplies the deterministic inputs: how often each topic is examined, and ICAI's examiner's comments as exam hooks.

## Inputs
- [A1 retro](A1-retro.md): API 1.5.0 and migration 0006, merged into `v2` (`79125fb`, 2026-12-14). It is **not yet released**. The owner wants A1 and the FR sheets released together.
- A1 follow-ups carried into this stage (see "A1 follow-ups"). The owner chose to **skip** the 98 lane D disagreements (2026-12-14): the current tags stay.
- F0's preparation for R1:
  - the sheet components in `web/src/ui/sheet/` (SheetSection, SheetBlock, TermGrid, ComparisonTable, Flow, Formula, WorkedExample, WeightBar, ExamHook, SourceCite)
  - the amber exam-hook token, the `/revise` stub and the `/design` gallery
  - Temml to MathML, decided in F0 U12
  - the S5 lessons:
    - page text garbles formulas, so formulas are checked against the render
    - the source has its own errors, so a `printed` note is needed
    - the weight bar needs a stated scale
- **The owner's format references** (2026-12-14): three college revision pages (AgenticAI, CYS, EPM; local HTML, not in the repo). They share these features:
  - numbered sections, each with a one-line subtitle
  - term grids with a **recall mode** that blurs the definitions until tapped
  - comparison tables
  - flowcharts and diagrams for processes
  - an amber **exam hook** per topic, often with a mnemonic
  - "key idea", "common pitfall" and "analogy" callouts
  - small bar charts, and module chips for navigation
- **FR, May 2027 edition** (dev DB, 2026-12-14):
  - 70 study-material files and 3,007 pages: 17 chapters, 48 units and 549 concepts
  - About 2,450 pages are unit text. The rest are initial pages, practice questions and crosswords.
  - The material is about 3.3× the size of AFM (901 pages)
  - A1 gives FR 674 attributed exam marks over 6 attempts and 62 examiner's comments, all linked to items

## Owner decisions taken (2026-12-14)
- **P1 Subject:** FR (Paper 1) first, replacing the 2.0 plan's "AFM first". The other papers follow one at a time, in later stages.
- **P2 Sheet size:** **one sheet per study unit**, which is mostly one Ind AS each (Ind AS 16, Ind AS 116 …). In practice that means one sheet per unit file of the study material: 47 files, after leaving out initial pages, practice questions, crosswords, the Schedule III annexure, and chapter 11's "Comprehensive Illustrations" and "Test Your Knowledge". Two adjustments apply:
  - Chapter 2 (Conceptual Framework) is a single 74-page file. Its 9 short units become sections of one sheet.
  - Chapter 13's units 1 and 2 (introduction and definitions, 5 pages) fold into unit 3's sheet.

  That makes **45 sheets** for FR.
- **P3 Format:** the owner's three college sheets are the reference, on top of the F0 components.
- **P4 Release** (revised the same day): **A1 is deployed now** as release 0.2.0, carrying contract 5's manual-tag part (the content pack) and a host `upgrade` path ([upgrade runbook](../owner/upgrade-runbook.md)). The FR sheets come in a later release, which needs the owner's word.

## Scope
**Sheet content (drafted, development time only):**
- Section blocks follow the unit's own topic order. Each one carries a number, a title, a subtitle and citations.
- Drafted blocks (contract 2):
  - `terms`: a term grid
  - `table`: a comparison table
  - `flow`: steps, a tree or a decision chart
  - `formula`
  - `example`: a condensed worked illustration
  - `entries`: journal entries
  - `key_idea`
  - `pitfall`
  - `hook`: an exam hook
  - `memory_aid`: a mnemonic or analogy (O1)
  - `printed`: what the source prints, against the standard form

**Deterministic additions (composed by the API, never drafted):**
- an **exam strip** per sheet and per section: attempts asked, marks, and question numbers that link to the items (A1 `exam_mark`, rolled up to the unit; see S4 and O2)
- **"Examiner said"**: ICAI's examiner's comments shown verbatim, each linked to its question (A1 `examiner_comment`)
- the declared weightage range of the unit's section, beside its observed share. The bar states its scale.

**The app:**
- `/revise`: papers, then units, with each unit's status and exam frequency
- the sheet view:
  - section chips for navigation
  - recall mode
  - every citation opens the source page beside the sheet (the reader's split)
  - "Drafted summary, check against source" on every sheet
  - flag any block
  - a print stylesheet
- links into the sheet from the Topics tree and from Today's revision entries

**Delivery:**
- a **content pack**: dev-made content (sheets and manual tags) moves to caf-home without overwriting the owner's study data there (contract 5)
- the A1 + R1 release, deployed by the runbook on the owner's word

## Non-goals
- Papers 2–6. AFM comes next, then the others, each in its own stage. P6 gets no topic sheets (2.0 plan).
- LLM calls in the app, or in any automated pipeline the app depends on
- Editing sheets in the app. The owner flags a block, and a later development pass redrafts it.
- Spaced repetition or a quiz built from the sheets (recall mode only)
- The planner blend (A1 O7, revisited after R1)
- The 98 lane D disagreements (P-decision, 2026-12-14)

## Contracts (frozen in L0)
### 1. Migration `0007_revision_sheets`
- **`sheet`:**
  - `id`, `concept_id` (the unit or chapter; unique per edition), `paper`, `edition`, `title`, `format_version`
  - `status`: draft | checked | verified | published | withdrawn
  - `drafted_by` and `verified_by`: model ids
  - `source_signature`: a SHA-256 over the cited pages' text, so a re-extraction or a new edition marks the sheet stale
  - `checks` (jsonb), `omitted` (jsonb: topics left out, each with a reason)
  - `drafted_at`, `verified_at`, `published_at`
- **`sheet_block`:** `id`, `sheet_id`, `ordinal`, `section_no`, `kind`, `body` (jsonb, validated per kind), and `verify` (jsonb: verdict, note, model)
- **`sheet_cite`:** `block_id`, `document_id`, `page_no`. The foreign key goes to `document`, not to `document_page`, because re-extraction replaces page rows. The checks confirm that each page exists.
- **`flag`:** `item_id` becomes nullable, and a new `sheet_block_id` column is added. A check constraint requires exactly one of the two.

These are not derived tables. `caf2 analyse` never touches them. Only `caf2 sheets load` and `caf2 content import` write them.

### 2. Sheet file format (`format_version` 1)
Drafts are JSON files in `data/sheets/P<paper>/<concept-path-slug>.json`, ignored by git. They are validated by Pydantic models in `castudy/sheets/schema.py`, and a JSON Schema is exported to `docs/sheets/sheet.schema.json`. The schema contains no ICAI text.

```text
Sheet   { concept_id, title, format_version: 1, sections: [Section], omitted: [{topic_id, reason}] }
Section { number "1", title, subtitle, cites: [Cite], blocks: [Block] }
Cite    { document_id, page }           # page = file page (1-based); the app shows the printed folio (S6)
Block   = one of
  terms      { label, terms: [{term, definition, cites}] }
  table      { caption, row_header, columns[2..4], rows: [{label, cells}], cites }   # columns exclude the row-label column
  flow       { label, layout: row|tree|decision, steps: [{id, text, edge?, children?}], cites }   # edge = label on the arrow into this step
  formula    { label, tex, where: [{symbol, meaning}], cites }      # MathML is added by the loader (Temml)
  example    { title, given, grid?, steps[], answer, cites }   # grid: an optional small table {columns, rows}
  entries    { caption, lines: [{side: dr|cr, account, amount?}], narration?, cites }
  key_idea   { text, cites }
  pitfall    { text, cites, comment_ids? }   # may point at examiner_comment rows
  hook       { text, cites, exam_item_ids? }
  memory_aid { form: mnemonic|analogy, text, encodes: "<section>.<block>" }   # 1-based; O1; no page cite of its own
  printed    { printed, standard, cites }    # source error: what is printed vs the standard form
```

Text fields are plain text with `**bold**` only, so the format has no raw HTML.

### 3. Checks (deterministic; `caf2 sheets check`)
| # | Check | Fails when |
|---|---|---|
| K1 | Schema | the file isn't valid `format_version` 1 |
| K2 | Citations resolve | a cited page doesn't exist, or lies outside the unit's documents and pages (other units only through an explicit `cross_ref`) |
| K3 | Grounding | a figure (number, %, ₹ amount, date) or a reference (para, Ind AS, section, Schedule) in a block is absent from the text of its cited pages. Numbers are normalised for Indian grouping. In `example.steps` and `example.answer`, ungrounded figures are allowed only when the verifier marks them `computed_ok`. In `hook` blocks, the marks and attempts of the referenced exam items also count as grounded. |
| K4 | Formulas | `tex` doesn't render with Temml. Formulas are always verified against the render (S5: page text garbles them). |
| K5 | Coverage | a topic with exam marks has no block citing a page in its span, or a topic is neither covered nor in `omitted` |
| K6 | Size | the sheet goes over its budget (S1 sets it, about 1 sheet page per 10 source pages), or a block goes over 600 characters |
| K7 | Not a copy | a block shares a run of 25 or more words with its source. Sheets condense, they don't paste. |

### 4. Drafting and verification (development time)
1. **`caf2 sheets brief <concept>`** writes `data/sheets/briefs/<slug>/`. The brief holds:
   - the page text, with page markers
   - the topic tree and its page spans
   - the unit-level exam history: items, attempts and marks
   - the linked examiner's comments
   - corrigenda and outdated flags
   - the citation rules

   Renders are made on demand.
2. **Draft:** a Sonnet subagent writes the sheet JSON from the brief and the renders.
3. **`caf2 sheets check`:** the K1–K7 checks. The drafter fixes any failures.
4. **Verify:** a fresh Sonnet subagent, which never sees the drafter's reasoning, reads each block beside its cited page renders. It **must view the render** for every `formula`, `table`, `example` and `entries` block (S3: it skipped some). It gives each block one verdict: `ok`, `wrong`, `unsupported`, `incomplete`, `printed_error` or `computed_ok`. A non-ok block goes back to the drafter and is verified again.
5. **Integrator golden check:** Claude checks at least 10% of each sheet's blocks against the renders, including every `printed` block, every formula and every `example`. In S1–S3 this check caught a defect the verifier passed.
6. **`caf2 sheets load`:** an idempotent upsert into the DB. The sheet is published only when K1–K7 pass, every block is verified ok, and the golden check found 0 failures.

The model rule: start with Sonnet, and move to Opus only after a verified failure (global agent rules). S1 measures whether Sonnet is enough.

### 5. Content pack (`caf2 content export | import`)
- **The problem:** caf-home's DB was restored from the dev snapshot on 2026-12-12 and has the owner's study data since then. Dev holds content that caf-home lacks: A1's 131 lane D `manual` tags, and now the sheets.
- **The pack:** a JSON file keyed by **natural keys** only:
  - items by document SHA-256 plus their number chain
  - concepts by edition plus path
  - comments by document SHA-256 plus number
- **What it carries:** `manual_tags` and `sheets` (with their blocks, citations and verdicts).
- **Import:**
  - It fails when a key doesn't resolve, and it lists every unresolved key.
  - It runs in one transaction, is idempotent, and offers `--dry-run`. It records an `ingest_run`.
  - It never touches attempts, logs, plans, notes or flags.
- **On caf-home,** after the release loads: `content import`, then `caf2 analyse`. This adds runbook steps.

### 6. API 1.6.0 (additive)
- `GET /api/sheets?paper=`: the units with their status, block count, exam marks and attempts, and `updated_at`
- `GET /api/sheets/{id}`: sections, blocks, citations, the exam strip, "Examiner said" and the weightage
- `POST /api/sheets/blocks/{block_id}/flags`
- `sheet_id` is added to the concept and Today revision-entry responses, null when there is no published sheet

Only `published` sheets are served. Every response carries `format_version` and `generated_at`. `docs/api/openapi.json` is regenerated and frozen.

## A1 follow-ups (done first, on `a1-followups`, merged into `v2` before L0)
- Test hermeticity: the API test fixtures clear the `CASTUDY_*` environment variables
- SQLAlchemy `.tuples()` deprecation warnings
- `practice.blueprint.build` mutates the shared `Q.children` when called twice
- Contract 4 wording: `n` for item-level endpoints
- Snapshot names made in the image end in `-nogit`: pass the release revision (D1 follow-up)
- **B2 extraction gaps** shown as cells without a total. Each one is fixed if the fix stays local, or else recorded:
  - P2 2024-11 Q4 and P2 2026-01 Q5 (attention items with no parts)
  - P3 2025-09 Q2(b), Q2(c) and Q4(a) (marks printed on their own line)

## Lanes (after L0)
| Lane | Owns | Model |
|---|---|---|
| L0 Integrator | migration 0007; `castudy/sheets/schema.py` and the JSON Schema; API 1.6.0 schemas and stubs (`501 not_built`); the content-pack types; the CLI skeleton (`caf2 sheets brief / check / load / status`, `caf2 content export / import`) | Claude |
| A Sheets backend | `castudy/sheets/{brief,checks,load}.py`, `castudy/api/sheets.py`, unit-level exam rollup (S4), printed folios per page (S6) | Sonnet |
| B Content pack | `castudy/content/`: adds sheets to the pack. The manual-tag part, `caf2 content export / import`, the host `upgrade / downgrade / analyse / content-import` commands and the upgrade runbook were built ahead of the stage for the A1 release (branch `a1-release`). | Sonnet |
| C Web | `web/src/pages/revise/`, new `ui/sheet` blocks (Entries, KeyIdea, Pitfall, MemoryAid, Printed, ExamStrip, ExaminerSaid), recall mode, print CSS, block flags, Topics and Today links, neutral fixtures only | Sonnet |
| D Unit sweep (O2) | a Haiku audit proposing a unit for each FR exam leaf tagged at chapter level only | Haiku |
| E Drafting | FR's 45 sheets, in waves ordered by exam marks; each sheet is drafted and then verified by separate subagents, with up to 4 sheets in flight | Sonnet |

A, B, C and D run in parallel on L0. E starts once A is merged (it needs `brief` and `check`). **Every lane prompt names the base branch and commit, and the lane checks `git log -1` first** (A1 retro: the worktrees started from v1's history).

## Spikes (2026-12-14, dev DB; evidence in `data/spikes/R1/`)
- **S1 Draft one unit** (done): Ind AS 33 "Earnings per Share" (60 pages, 25 with tables, 16 exam marks over 3 attempts, 2 examiner's comments). A Sonnet subagent drafted it in the contract 2 format.
  - **Cost and size:** about 4 minutes and **130k subagent tokens**. It read all 60 pages' text and 6 renders, and produced 10 sections, 65 blocks and 18.3k characters (about 6 A4 pages).
  - **Content:** every topic is covered except the listed-entity extracts (pp. 51–54, image-only pages), which went into `omitted`. All 5 exam items and both examiner's comments are referenced.
  - **Format gaps,** fixed in contract 2 above:
    - table columns exclude the row label
    - `encodes` is 1-based
    - the flow edge label sits on the child
    - `example` gets an optional small `grid`
    - hooks may state marks as digits (K3 accepts the exam data)
  - **Left out on purpose:** the end-of-unit "Test your knowledge" Q&A. Those questions are already items.
- **S2 Grounding prototype** (done; `data/spikes/R1/s2/ground.py`): 252 figures and 3 references in 65 blocks. **2 blocks were flagged (3 figures)**, all printed elsewhere in the unit: a cite that was too narrow, and a figure the verifier then confirmed as computed. That is low noise, so K3 is kept as specified.
- **S3 Verify** (done): a fresh Sonnet verifier (about 20 minutes) reported 61 ok, 2 `computed_ok`, 1 `incomplete` (a rights issue treated like a bonus issue from the start of the period) and 1 `unsupported` (a disclosure point read as a measurement rule). It viewed 8 renders.
  - **Claude's spot check of the formulas against the renders** found one more defect, which the verifier had passed: the TERP numerator in block 4.9 needs the fair value of **all outstanding** shares, while the sheet defines FV per share.
  - **So:** about **3 defects in 65 blocks (5%)** before fixes. The verifier caught 2 of the 3. Both reviews stay, and step 4 now makes renders mandatory.
- **S6 Printed folios** (done): students know pages by the printed folio ("8.55"), not the file page (21). 2,754 of FR's 3,007 pages have a folio-like token in their first line, but some carry two (p. 21 reads "10.55 … 8.55", a leftover from an earlier edition). Lane A derives one folio per page by sequence consistency within the document, and falls back to "p. 21 of the file".
- **S4 Unit-level exam frequency** (done):
  - Of FR's 674 attributed marks, **345 sit on a chapter-level concept**, 239 on topics and 90 on units. A1 tagged to the chapter, which was enough for A1 but not for unit sheets.
  - In multi-unit chapters, an `INDAS:n` citation key resolves to exactly one unit for 23 leaves (95 marks), to two units for 3 leaves, and to none for 3 leaves.
  - So the rollup goes: tag below the chapter, then a unique citation key, then the comment topic phrase, then lane D's proposal (O2), and failing those, "chapter-level only".
- **S5 Content-pack keys** (done):
  - `(document_id, parent_item_id, number)` and `(edition, path)` are unique in dev.
  - No item has been re-extracted since 2026-12-04, so caf-home's restored rows share dev's ids. The pack still uses natural keys, so that later re-extraction can't break it.
  - `document_page` is replaced on re-extraction, so `sheet_cite` references `document` (contract 1).

## Uncertainty register
| Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|
| Sonnet's drafting quality on FR | wrong or thin sheets | **S1 + S3: 3 of 65 blocks defective before fixes, none wrong outright.** Verifier, then integrator check | Opus for drafting only, after a verified Sonnet failure | no |
| Drafting cost for 45 sheets (about 2,450 pages) | uses up the shared usage budget | **S1: about 2.2k drafting tokens per source page. Projection: about 5–6M tokens to draft, a similar amount to verify, plus fixes: roughly 12M subagent tokens for FR** | waves by exam weight, paced over days (O4) | **yes (O4)** |
| Tables in FR pages (journal entries, schedules) | garbled figures in the drafts | S1 (25 of 60 pages have tables); drafts read renders for table pages | cite the page and the table, don't transcribe | no |
| Grounding check noise | real errors buried, or blocks failing for nothing | S2 | narrow K3 to `given` figures and references | no |
| Unit-level frequency | strips that say "chapter only" | S4: 345 marks at chapter level | lane D sweep (O2) | **yes (O2)** |
| Mnemonics and analogies can't cite a page | unverifiable content | O1: `memory_aid` must encode a cited block, and is labelled | leave them out | **yes (O1)** |
| Errors in the source itself | sheet and source disagree | `printed` block and its verdict (F0 S5) | — | no |
| Edition drift (new Ind AS amendments after the edition) | outdated statements | 66 corrigenda held; the brief includes them; `source_signature` marks a sheet stale | label the block "check current law" | no |
| Moving dev content to caf-home | overwriting the owner's live data | contract 5: natural keys, touches content tables only, round-trip test | a fresh snapshot after the owner exports their data (not wanted) | no |
| ICAI text in the public repo | a rights breach | sheets live in `data/` and the DB only; the A1 shingle check again; neutral fixtures | — | no |

## Owner decisions O1–O4 (2026-12-14)
- **O1 Memory aids: (a).**
  - (a, chosen) allowed as `memory_aid` blocks, labelled "Memory aid", each encoding a cited block. Your samples lean on them.
  - (b) not allowed. Sheets carry only what the pages state.
- **O2 Unit-level exam strip: (a).**
  - (a, chosen) lane D: Haiku proposes a unit for each chapter-level FR exam leaf, the proposals are accepted as `manual` tags (like A1 lane D), and the 98 skipped disagreements stay untouched
  - (b) show chapter-level frequency where the unit can't be resolved
- **O3 Sheet budget** (taken as proposed): about **300 characters per source page** (S1 used 18.3k for 60 pages, about 6 A4 pages), with a minimum of 2 A4 pages and a maximum of 10. Ind AS 116 (158 pages) gets about 10.
- **O4 Pacing: (b).** About 12M subagent tokens for FR in all.
  - (a) 5 waves of about 9 sheets by exam weight, up to 4 in parallel, run back to back, finishing in about 2 days
  - (b, chosen) one wave a day over about a week, leaving room for the owner's own Claude use

## Exit criteria
1. All checks pass after each merge: ruff, format, strict mypy, full pytest, Vitest, Playwright (Chromium + WebKit), and `pnpm type-check` and `build`. The initial JS stays within budget (the sheet route is lazy).
2. **Every one of FR's 45 sheets is `published`:**
   - K1–K7 pass
   - every block is verified ok
   - the integrator's golden check (at least 10% of blocks, plus every `printed`, formula and `example` block) has 0 open failures
   - the counts are recorded per sheet
3. The unit-level exam strip resolves at least 90% of FR's exam marks to a unit, or under O2(b) the remainder is labelled "chapter-level".
4. Contract tests cover: the sheet schema (every block kind, with fixtures), K1–K7 (each with a failing fixture), load idempotence, the publish gate, the flags, and content-pack export and import (round trip, unresolved keys, owner rows untouched). `openapi.json` is at 1.6.0.
5. Content pack: a round trip onto a restored copy of the latest caf-home-style snapshot moves the 131 manual tags and the 45 sheets, and changes 0 owner rows.
6. A browser pass on real data:
   - open the FR Ind AS 116 sheet from Topics
   - recall mode
   - a citation opens its page
   - "Examiner said" and the exam strip link to their questions
   - flag a block
   - print preview
   - light and dark, with no console errors and no axe violations
7. No ICAI text in git: the A1 shingle check over every line added, with 0 matches.
8. Docs: the retro, the README row, the 2.0 plan, and the runbook steps for the content pack.
9. The A1 + R1 release is deployed to caf-home by the runbook once the owner gives the word. Then `content import` and `caf2 analyse` run, and a signed-in check opens one sheet.

## Rough size
- A1 follow-ups: half a day. L0: half a day. Lanes A–C: about a day each, in parallel.
- Drafting is the long part: 45 sheets, paced by O4. S1 gives the time per sheet.
