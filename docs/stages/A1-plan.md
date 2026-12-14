# A1 Exam analysis: plan

Status: **approved 2026-12-13.** The owner decided O1–O3 on 2026-12-13 (below). Spikes S1, S2 and S4 ran the same day and S3 followed (results below). The owner approved the plan the same day and took the recommended option for O4–O7.

## Why this stage
Students asked for an analysis of past CA Final papers: which question number covered which topic, for how many marks, and how that pattern moves between attempts. With that they can rank topics by how much they are actually examined, not only by ICAI's declared weightage. The owner also asked for a researched set of further analyses that help exam preparation. A1 builds them as deterministic computations over data we already hold.

## Inputs
- [2.0 plan](../2.0-plan.md): no LLM produces content, every number links back to its source page, and R1 needs "how often each topic is examined" and "exam hooks taken from ICAI examiner comments". A1 produces both.
- [D1 retro](D1-retro.md): v2 is live on caf-home at release 0.1.2, with API 1.4.0. Its follow-ups that touch A1:
  - image headroom is 3 MB, so A1 adds no Python dependency without first looking at the 409 MB layer
  - redact the `/api/auth/callback` query string in access logs (a small fix; it rides along in L0)
- What we hold (dev DB, 2026-12-13):
  - **Exam papers:** QP/SA items for 6 attempts per paper (2024-05, 2024-11, 2025-05, 2025-09, 2026-01, 2026-05). The 6 Nov 2026 papers are `excluded: awaiting SA`.
  - **Structure:** `item.number` (`Q1`, `MCQ 3`, `CS I`…), parts through `parent_item_id`, `marks`, `blocks.or_group` and `blocks.choices`, and the paper blueprint in `document.max_marks` and `document.choices`.
  - **Tags:** `item_concept` (primary, method, score; B3 golden precision 0.896) and `item_citation` keys (Ind AS, SA, Section…).
  - **Declared weightage:** ICAI's section-wise ranges, in `concept.weightage_low` and `concept.weightage_high`.
  - **RTPs and MTPs:** 54 RTP files and 84 MTP question/answer pairs, all as items.
  - **Examiner's comments:** 10 files (Group I/II × 2024-05 … 2026-01), role `reference`, today `excluded`. None held yet for 2026-05.
  - **Personal data:** attempts (grade, seconds), mock sessions, study log, and weak areas (`castudy/study/weak.py`).
- **Market check** (2026-12-13):
  - Studycaller, CA Test Series and PW publish chapter-marks heatmaps, ABC classes, repeat lists and an opaque "hot score".
  - None analyses by question number or personalises anything, and none discloses its formulas.
  - We do both, transparently, with every cell linking to the source page.

## Owner decisions (2026-12-13)
- **O1 Audience:** owner only. Inviting students stays a later stage.
- **O2 Order:** A1 before R1. R1 takes its frequency and exam-hook inputs from A1.
- **O3 Data:** current-scheme exam papers are the primary signal, and RTPs and MTPs form a separate layer. Every view shows n (the attempts behind it). Old-scheme papers are out.

## Scope: the analyses
All of them are deterministic. Counts, n and disclosed rules are shown, never probabilities or "hot scores".

**Exam pattern (from exam papers)**
1. **Slot map (the request):** one grid per paper, question number × attempt.
   - Each cell holds the chapter(s), marks, type (MCQ / case-scenario MCQ / descriptive), parts (a)(b)(c), and OR and choice markers.
   - Each cell links to the item and its source page.
   - Each row ends with a slot summary, for example "Q1 (compulsory): chapter X in 4 of 6".
2. **Chapter × attempt heatmap.** For each chapter:
   - asked in k of n
   - mean, min and max marks
   - last asked, and attempts since then
   - trend, the last 3 attempts against the earlier ones, shown only when n ≥ 4
3. **Actual against declared:** observed mark share beside ICAI's section-wise range, with chapters outside the range flagged.
4. **ABC classes with a disclosed rule:**
   - Sort chapters by mean marks. A = the chapters making up the top 50% of cumulative marks, B = the next 30%, C = the rest (cutoffs: O5).
   - **Marks per study page**, from each chapter's page span.
5. **Topic and provision level:**
   - the units and topics examined most (from tags)
   - the provisions examined most (`item_citation`: Ind AS 115, SA 701, s.194J…), by marks and by attempts
6. **Question type mix per chapter:**
   - MCQ against descriptive
   - question sizes, for example "only ever 4-mark parts"
7. **Choice and skip risk:** apply each paper's choice rules ("Q1 compulsory, any four of Q2–Q6", OR groups). For each chapter, show the marks a student who skipped it would have lost in each past attempt, after using the choices optimally. This is history, labelled as such.

**Exam ↔ practice material**

8. **"Asked in exam" links:** RTP, MTP and study-material items that reproduce an exam question get a badge naming the attempt and question number. Exam questions that repeat an earlier exam question get a "repeat of" link. See S3 for why the link runs this way round.
9. **RTP/MTP and exam overlap, by chapter:** of the chapters an attempt's RTP or MTP covered, the share that appeared in that exam, against the chapter's base rate. Chapter level only; S3 shows that question-level hits are close to zero.

**Examiner feedback**

10. **Examiner's comments:** extract the comment files by attempt, paper and question number, and link each comment to its exam item. They show:
    - beside the question, in practice and in the reader
    - as "common mistakes" per chapter
    - as R1's exam hooks

    Each comment's topic phrase ("This question is based on Ind AS 21") also serves lane D as an extra check on the item's tag.

**Personal**

11. **Marks at risk:** for each chapter, expected marks (mean from analysis 2) × (1 − mastery). Mastery comes from graded attempts and study-log passes (rule in contract 4). It gives:
    - a coverage % of expected marks
    - a ranked "highest value next" list (where it shows: O6)
12. **Mock analytics:** for each mock, score by slot and by chapter, and time per mark against the 1.8 min/mark budget (3 h / 100 marks), from `attempt.seconds`.

## Non-goals
- pass-rate data, predictions, likelihood scores
- old-scheme papers and new acquisition (O3)
- other users (O1)
- changing the planner's weights; that is O7 and off by default
- LLM-written commentary. Examiner comments are ICAI's own text, extracted, and they stay out of the repo.

## Contracts (frozen in L0)
1. **Migration `0006_exam_analysis`:**
   - **`exam_slot`:** one row per top-level question of an exam paper: `document_id`, `paper`, `attempt`, `number`, `ordinal`, `item_id`, `marks` (as printed), `choice_group` (null when compulsory), `or_group`, and `kind` (mcq | case_scenario | descriptive).
   - **`exam_mark`:** the attribution of each leaf's marks: `slot_id`, `item_id`, `concept_id` (null when unattributed), `chapter_id`, `marks`, `alt_set` (non-null for OR alternatives), and `rule_version`.
   - **`item_link`:** `item_id`, `other_item_id`, `kind` (asked_in_exam | repeat_of), `score`, `method` (`shingle5-v1`).
   - **`examiner_comment`:** `document_id`, `paper`, `attempt`, `number` (top-level or part label), `item_id` (null at paper level), `text`, `page_start`, `page_end`, and `topic_phrase`.

   These tables are derived and rebuilt by `caf2 analyse`. Owner data never lives in them.
2. **Mark attribution rule (`rule_version` 1):**
   - A leaf's marks go to its primary concept's chapter.
   - A parent with printed marks whose children carry none passes its marks evenly to the children.
   - OR alternatives share one `alt_set`. Stats count the slot's marks once, credited to every chapter in the set and marked "either".
   - Items without marks are counted but carry no marks.
   - Analytics count only leaves with `status = 'published'`. Attention items show as "k items not counted".
3. **CLI:** `caf2 analyse [--paper N] [--dry-run]`. It is idempotent, writes in one transaction, and records an `ingest_run` report: per paper, slots, leaves, % of marks attributed, links and comments. `caf2 extract` extends to the examiner-comment family.
4. **Stats rules:**
   - n is the number of attempts that hold that paper.
   - On item-level endpoints (exam links, examiner's comments), n is the number of distinct exam attempts among the rows returned (A1 retro).
   - May 2024 counts as a descriptive-only attempt (S1), so MCQ stats use n − 1.
   - Mastery for a chapter is the mean of the latest grade per attempted item (got it 1, partly 0.5, missed 0), shrunk towards 0 by k / (k + 5) for k attempts. A chapter whose first pass is logged counts as at least 0.3. This is a disclosed rule, tunable in a later stage.
5. **API 1.5.0 (additive):**
   - `GET /api/analysis/papers/{paper}/slots`
   - `GET /api/analysis/papers/{paper}/chapters` (heatmap, declared range, ABC, type mix, skip risk)
   - `GET /api/analysis/papers/{paper}/provisions`
   - `GET /api/analysis/papers/{paper}/overlap` (RTP/MTP by chapter)
   - `GET /api/analysis/me/risk`
   - `GET /api/analysis/mocks/{id}`
   - `GET /api/items/{id}/exam-links`
   - `GET /api/items/{id}/examiner-comments`

   Every response carries `n`, `rule_version` and `generated_at`. `docs/api/openapi.json` is regenerated and frozen.

### L0 as frozen (2026-12-13, branch `a1-exam-analysis`)
Refinements made while freezing, all within the plan's intent:
- **Exam papers** are the suggested-answer files (`category suggested_answer`, `role answer`) with `extract_status` ok or attention: 36 files, 6 per paper (`castudy/analysis/common.py: exam_papers`).
- **`item_link.kind`** also takes `similar` (0.15–0.3, S3). `item_id` is the later item (MTP, RTP, study material or a later exam), `other_item_id` the exam question it reproduces.
- **Examiner comments** are parsed from the `document_page` text already held (10 files, 201 pages), inside `caf2 analyse`. `caf2 extract` needs no change.
- **A ninth endpoint**, `GET /api/analysis/papers/{paper}/comments?chapter=`, serves "common mistakes" per chapter (lane C).
- **Shared code:** `castudy/analysis/common.py` (rule versions, `exam_papers`, report types) and `castudy/analysis/run.py` (orchestration and `ingest_run`) belong to the integrator. Each lane fills one `rebuild_*` function, which replaces its own rows for the given papers and never commits.
- **Routers:** `castudy/api/analysis.py` (lane A), `exam_links.py` (B) and `examiner.py` (C). They answer `501 not_built` until filled.
- **D1 follow-up:** `castudy/api/logs.py` redacts the `/api/auth/callback` query in uvicorn's access log.

## Lanes (after L0)
| Lane | Owns | Model |
|---|---|---|
| A Pattern engine | `castudy/analysis/slots.py`, `attribution.py`, `stats.py`: analyses 1–7 and contracts 2 and 4 | Sonnet |
| B Exam links | `castudy/analysis/links.py`: analyses 8–9, thresholds from S3 | Sonnet |
| C Examiner comments | `castudy/extract/families/examiner.py` with golden files: analysis 10 | Sonnet |
| D Tag sweep | Haiku audit of every exam leaf's chapter at development time, cross-checked against comment topic phrases (after C); disagreements go to "needs attention", and owner fixes are stored as `manual` | Haiku (audit), Sonnet (glue) |
| E Web | `web/src/pages/analysis/` (slot grid, heatmap, ABC, provisions, overlap), the comments and "asked in exam" panels in practice and the reader, the marks-at-risk widget, mock analytics | Sonnet |

A, B and C run in parallel on L0. D needs A's attribution report and C's topic phrases. E codes against the frozen API using fixtures. The integrator merges A → C → B → D → E, running every check after each merge.

## Spikes (2026-12-13, dev DB; scripts and output in `data/spikes/A1/`)
- **S1: attribution today.** Leaves under exam papers, primary concept to chapter:
  - **P1–P5:** 60–100% of each paper's leaf marks resolve to a chapter (median about 88%). The rest are `leftover` tags (P1 100 marks, P2 87, P3 31, P4 143, P5 60, across 6 attempts).
  - **P6 (IBS):** only 8–33%. B3 made P6 citation-only (U5), and its multidisciplinary cases don't map to one chapter (O4).
  - **May 2024:** the held QP and SA are the 70-mark descriptive part only. The 30-mark MCQ booklet isn't in the store, so May 2024 P1–P5 give 88 leaf marks and no MCQs.
  - **P5 2025-05:** 15 leaves without marks (the QP holds Part II only, known since B2).
  - **Leaf marks exceed 100** (118) because of choices and OR groups. That is expected: contract 2 counts them as slots, not as a sum.
- **S2: examiner comments key cleanly.**
  - Every file names `PAPER – N` and `Question N.(a)`. Group I files give 18 question keys (3 papers × 6), and Group II files give 26–27.
  - The paper header regex finds 2 of 3 papers in each Group I file, so one header variant needs handling.
  - The comments name the topic ("This question is based on Ind AS 21 …") in 3–29 places per file.
  - **Anomaly:** the 2024-11 Group II file has 140 pages, more than comments alone. Lane C inspects it.
  - No 2026-05 comment file is held.
- **S3: similarity** (5-word shingles, numbers masked, Jaccard, same paper):
  - 884 exam leaves with at least 120 characters of question text were compared with 7,017 RTP, MTP, study-material, case-scenario and digest items.
  - Of 97 strong MTP matches (≥ 0.3), **95 are MTPs for a later attempt than the exam**: the MTPs reuse past exam questions. Study material (editions 2026-05 and 2027-05, 117 strong matches) also postdates most exams.
  - So "asked in exam" runs from exam to practice material (analysis 8), and question-level "the RTP predicted it" is close to zero (analysis 9 stays at chapter level).
  - **Labelled sample:** 60 pairs, 12 per score band, labelled repeat / similar / different by Haiku:
    | Score band | Repeat | Similar | Different |
    |---|---|---|---|
    | ≥ 0.5 | 12 | 0 | 0 |
    | 0.3–0.5 | 12 | 0 | 0 |
    | 0.15–0.3 | 7 | 5 | 0 |
    | 0.08–0.15 | 2 | 6 | 4 |
    | < 0.08 | 0 | 5 | 7 |

    At **≥ 0.3**, precision is 1.00 and in-sample recall 0.73. At ≥ 0.15, precision is 0.86 and recall 0.94.
  - **Proposed thresholds:** "asked in exam" / "repeat of" at ≥ 0.3, and "similar" at 0.15–0.3.
  - **Caveat:** the labels are Haiku's and have not been checked by Claude. Lane B re-checks a fresh labelled set against the pages for exit 4.
- **S4: choice rules.** Every exam paper has `document.choices` (1 group each) and a `max_marks`. OR groups appear on 26 of 36 papers (none on P4 or P6). Skip-risk (analysis 7) can therefore apply the printed rules to every paper.

## Uncertainty register
| Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|
| Tag errors in exam leaves | wrong chapter marks | S1 measured: 60–100% attributed. Lane D audits every leaf and cross-checks comment topics | show "k marks unattributed" per paper | no |
| P6 has no chapter structure | a meaningless slot map | S1: 8–33% | O4 | **yes (O4)** |
| May 2024 MCQ booklet missing | biased MCQ stats | S1 | count May 2024 as descriptive-only (contract 4). A later owner-triggered fetch may find the booklet | no |
| Comment headers vary | comments on the wrong paper | S2 | key by Group + paper order, else link at paper level only | no |
| Similarity false positives | wrong "asked in exam" badges | S3 labelled sample | below the precision bar, show "similar", never "asked in exam" | no |
| n = 6 attempts per paper | noisy trends | contract 4 | trends only at n ≥ 4; n always shown | no |
| ICAI says patterns change | over-reliance | every page says "history, not a forecast" | — | no |
| Image headroom (3 MB) | a failed release | no new Python dependency; stdlib shingles | look at the 409 MB layer first | no |

## Owner decisions O4–O7 (2026-12-13: the recommended option for each)
- **O4 P6 (IBS): (a).** IBS cases are multidisciplinary.
  - (a, chosen) The P6 slot map shows the case → the source papers it draws on, from citation keys (Ind AS → FR, SA → Audit, sections → DT/IDT). No chapter heatmap.
  - (b) Leave P6 out of A1.
- **O5 ABC cutoffs: (a).**
  - (a, chosen) 50 / 30 / 20 of cumulative mean marks
  - (b) thirds by rank
- **O6 Marks at risk on Today: (a).**
  - (a, chosen) a compact "highest value next" card on Today, with the full list on the analysis page
  - (b) the analysis page only
- **O7 Planner blend: (a).**
  - (a, chosen) not in A1. Revisit after R1, with the A1 numbers in hand.
  - (b) add an opt-in setting that blends observed exam share 50/50 with declared weightage in `castudy/study/planner.py`

## Exit criteria
1. All checks pass after each merge: ruff, format, strict mypy, full pytest, Vitest, Playwright (Chromium + WebKit), and `pnpm type-check` and `build`.
2. **Golden slot maps:** P2 and P3 × 6 attempts, checked by Claude against the rendered pages. 0 failures.
3. At least **98% of P1–P5 exam marks** are attributed to a chapter after lane D and the owner's fixes. The rest are listed in "needs attention".
4. "Asked in exam" precision is at least 0.9 on the labelled set. The threshold is recorded.
5. Comments are linked at question level for every held comment file, or the paper-level fallback is recorded per file.
6. API contract tests cover attribution (OR, choice, unmarked parents), stats n, skip risk and marks at risk. `openapi.json` is at 1.5.0.
7. A browser pass on real data:
   - open the P2 slot grid and click a cell through to its source page
   - see an examiner comment beside a practice question
   - see "asked in exam" on an MTP question
   - see marks at risk
8. No ICAI text in git (examiner comments live in the DB only).
9. Docs: the retro, the README row, the 2.0 plan.
10. A release is deployed to caf-home by the runbook, once the owner gives the word.

## Rough size
L0 is about half a day. Lanes A–C run in parallel at about a day each, then D, which waits on the owner's fixes in "needs attention", and E at about 1.5 days.
