# B2 — Extraction and verification: detailed stage plan

Status: **draft, spikes done 2026-12-04**. The owner decided D1–D3 on 2026-12-04 (below). Spikes S1–S6 ran on 2026-12-04 and this plan now reflects them ([Spike results](#spike-results-2026-12-04)). Next: owner decision D4 and approval of the whole plan. Nothing gets built before approval.

Inputs:
- [B1 retro](B1-retro.md), including the MTP follow-up of 2026-12-04
- [docs/2.0-plan.md](../2.0-plan.md): stage outline, trust model, data model
- an offline inventory of the 560 downloaded documents (2026-12-04, below)
- a read of v1's `caf_l2` (`/Users/rva/Projects/CA_Study_Guide/packages/l2_extract`)

## Where the project stands

**Why 2.0 exists.** v1 needed an LLM classification step and a human approval gate before anything was published. It reached 3,009 CA Final questions from 94 of ~494 inventoried PDFs and was hard to trust. 2.0 is a deterministic rebuild for the owner's **CA Final May 2027** attempt:
- No LLM produces content.
- Items publish automatically when they pass checks.
- The source page is always shown next to the extracted text.

**Done so far:**

| Stage | Delivered | Evidence |
|---|---|---|
| B0 Bootstrap (2026-12-02) | `castudy` package (uv, Python 3.12, strict mypy). 15-table core schema (migration `0001_core`). SHA-256 blob store. Disposable-Postgres test sandbox. `caf2` CLI. Dev DB on `127.0.0.1:55432`. CI. | [B0-retro](B0-retro.md) |
| B1 Acquisition (2026-12-02) | `caf2 fetch`: one polite, rate-limited client; 12 seed listings on boslive and icai.org; pure parsers with 50 trimmed fixtures; manifest with scope rules; incremental downloads; `caf2 status` completeness report; `caf2 import` for owner-downloaded files. | 384 files in 25.5 min unattended. Rerun downloads 0. A Haiku hand list for Paper 4 matched 81/81. 30-row spot check agreed after one fix. [B1-retro](B1-retro.md) |
| MTP follow-up (2026-12-04) | Parser for owner-saved MTP details pages. The PDFs are public by URL, so no credentials were involved. Status report per attempt. | 176 MTP files: 14 series, May 2024 – Nov 2026. 12/12 paper-series for every attempt, plus 8 corrigenda. Every series, paper and date cross-checked against each PDF's first page. |

**Status now:**
- **Code:** 182 tests pass, on branch `v2` (local; push when the owner asks).
- **Waiting on ICAI (re-run `caf2 fetch` when they appear):** the May 2027 RTPs, question papers and suggested answers; P2's May 2027 study material; corrigenda for the downloaded editions.
- **Waiting on the owner:** save the May 2027 MTP details pages once released ([mtp-access.md](../owner/mtp-access.md)).

## Goal
One offline command, `caf2 extract`, turns every question-bearing document in the blob store into `item` rows. Each item has its question, answer, marks, MCQ options and key, and exact source pages. Every item passes automated checks or lands on a **needs-attention** list with the reason.

The design target is a full CA Final ingest **in under 1 hour, unattended**. Trust comes from:
- a golden set verified against rendered pages, kept as permanent regression tests
- Haiku audits of a 10% sample

## What the inventory established (facts, 2026-12-04)
Text per page was read with PyMuPDF. A page with fewer than 50 characters counts as having no text layer. The full scan took 56 s.

| Category | Docs | Pages | Pages without text | Notes |
|---|---|---|---|---|
| study_material | 184 | 10,681 | 62 (in 61 docs) | Likely blank or separator pages: one per doc. Classify in S1. |
| mtp | 176 | 2,942 | 1 | 84 question + 84 answer + 8 corrigendum files |
| rtp | 57 | 2,658 | 10 | 45 per paper, 12 group-wise (`paper` NULL) |
| suggested_answer | 54 | 2,462 | 7 | 44 answers (18 group-wise), 10 examiner's comments (`reference`) |
| case_scenario | 11 | 1,891 | 5 | booklets with MCQ case scenarios |
| model_test_paper | 2 | 1,141 | 2 | |
| ibs_case_digest | 2 | 1,045 | 4 | P6 case studies |
| **question_paper** | **42** | **891** | **891** | **All scanned images: OCR is required** |
| updates, notices, syllabus, weightage | 32 | 371 | 1 | Not question-bearing (see scope) |
| **Total** | **560** | **24,082** | | 25.1 M characters of native text |

Other facts:
- **Suggested answers reprint the questions.** Checked on Paper 4, May 2026: the case facts come first, then "choose the most appropriate answer…", then the answer. So for the 7 QP attempts, the native-text SA can be the primary source of question text, and the OCR'd question paper serves as a cross-check and page link (S2 confirms this across attempts).
- **OCR is available locally:** `tesseract 5.5.3` (Homebrew). PyMuPDF's `get_textpage_ocr` uses it, so no new Python dependency is needed.
- **v1's extractor exists to port:** `caf_l2` is 3,243 lines: `blocks` (PyMuPDF and OCR), `segmenter`, `pairing`, `validators`, `render`, `profiles`. It ships **16** `s2023.*` YAML profiles, the 2023 scheme 2.0 targets: rtp (+P1), mtp_question, mtp_answer, question_paper (+P3), suggested_answer, answer_only, case_scenarios, ibs_case_study, ibs_collection, and model_question/model_answer/model_collection (+P1). The design said 17; there are 16. v1's code is coupled to its ORM, so we port the logic, as in B1.
- The schema already has `item` (kind question|mcq|illustration|case_scenario, nested parts via `parent_item_id`, question and answer pages, marks, MCQ options and key, `checks` JSONB, status published|attention, outdated flag) and `document.profile`. Its unique key (document_id, parent_item_id, number) is already `NULLS NOT DISTINCT`.

## Spike results (2026-12-04)
All offline. Scripts and raw evidence are in `data/spikes/b2/` (ignored): `scripts/`, `manifest.tsv`, `text/`, `ocr/`, `renders/`, `s1_v1_results.json`.

**S1: v1's profiles fit none of the families.** v1's `caf_l2` was run read-only (imported from the v1 path) on one recent document per family:

| Document | v1 profile | Result |
|---|---|---|
| MTP P4 Nov 2026 S1, Q + A | mtp_question + mtp_answer | 0 of 23 MCQs found. The (A)–(D) options were read as parts; Division B was swallowed into Case Scenario III. 393 issues. |
| RTP P4 Nov 2026 | rtp | 20 questions, but 0 MCQ keys and 12 missing answers. 187 issues. |
| SA P4 May 2026 | suggested_answer | Only `a`/`b`/`c`/`d` parts, repeated (`a.repeat11`). 343 issues. |
| Case-scenario booklet P4 | case_scenarios | 70 case stems, each listed twice (contents page + body), 0 MCQs. |
| IBS digest Vol II | ibs_collection | 20 stray parts. 547 issues. |

Decision: port only v1's page layer (`blocks.py`: normalisation, header/footer stripping, OCR cache) and write each family extractor fresh. v1 stays a reference. The layouts the lanes must handle:
- **MTP question files** look the same across 2024–2026: Division A (case scenarios with MCQs and standalone MCQs, numbered 1…N, options (A)–(D), marks per MCQ), then Division B (descriptive, numbering **restarts** at 1, "Question 1 is compulsory, attempt any four of the remaining five"). P6 papers use case studies throughout.
- **MTP answer files** vary: a two-column MCQ key table ("MCQ No. | Most Appropriate Answer", sometimes missing the dot: `16 (A)`), or keys inline with explanations; with or without a SOLUTIONS heading. About 6 layout signatures over 84 files.
- **RTP:** a QUESTIONS section then a SUGGESTED ANSWERS section. Numbering is continuous (1–20), MCQs sit inside case scenarios, and the keys are a list (`1. (C) text`).
- **SA:** Part I MCQs reprinted with marks, then a key table; Part II has "Question N" headings, each question followed by its answer.
- **Case-scenario booklets:** a contents page (dot leaders; must be skipped), then per case scenario: facts, MCQs, "ANSWERS TO MULTIPLE CHOICE QUESTIONS" (`1. Option (c) …`, then `Reason`), then descriptive questions and answers.
- **Study material varies by paper** (U10 confirmed). Marker counts over all 184 files:

  | Paper | ILLUSTRATION n | SOLUTION | Other markers |
  |---|---|---|---|
  | P1 | 336 | 524 | `Example n` 210; TEST YOUR KNOWLEDGE 35; Answers 62 |
  | P2 | 50 | 52 | Theoretical/Practical Questions 15/12 |
  | P3 | 52 | 14 | MCQ sections 4; Theoretical Questions 23 |
  | P4 | 177 | 179 | TEST YOUR KNOWLEDGE 27; Answers 27 |
  | P5 | 45 | 0 | TEST YOUR KNOWLEDGE 33; Answers 33 |

- **Text-less pages outside QPs** (U12): all 62 study-material pages and all RTP/SA/booklet ones are blank. The only content images are cover pages, one rotated org chart (MTP P6 Nov 2024 S2, p20) and two "ANSWERS" divider pages. OCR runs on them; the quality score (S2) flags what it cannot read.
- **The ₹ sign** is a backtick glyph, mostly in a font named `Rupee` (8,381 spans in a sample), plus standalone backtick spans in a few CID fonts. The page layer maps both to ₹.

**S2: SAs are the right primary source; QP OCR is fast but noisy.**
- OCR of all 42 QPs (891 pages, 300 dpi, PyMuPDF + tesseract 5.5.3) took **121 s on 7 workers** (0.7 s/page serial).
- SAs reprint every question (U3). In all 36 QP↔SA pairs the QP's instruction page 1 has <15% shingle overlap with the SA. 12 other pages fall below 50%; each was checked: "PART – II" divider pages with little text, ruled tables and bad scans that OCR garbles, and the rotated P6 paper (below). None is a question missing from the SA. Overall overlap is 63–89%, which is OCR noise (₹ read as `%`/`¥`/`¢`/`&`, merged words such as "ofMr", stray `|`).
- **Pages with `/Rotate 180`** (QP P6 May 2026): sorted text output reverses every line's word order. Unsorted output is correct. The page layer must not sort OCR text (or must derotate first).
- **OCR quality score:** the share of OCR words (≥3 letters) found in the vocabulary of the native-text corpus (14,414 words). It is deterministic and needs no extra tesseract call. Over 837 QP pages: median 0.96, 22 pages below 0.80, 3 below 0.60. The low pages checked against their renders (QP P5 Nov 2026 p19, QP P6 Sep 2025 p8 and p28) are two-sided scans with bleed-through and ruled tables: legible to a person, garbled as OCR text. Threshold: **0.80** (warning).
- Tesseract is good enough for B2's use of OCR (cross-check and page link for 36 papers), and it is already installed. Other engines (PaddleOCR, Apple Vision, Surya; VLM-based OCR is ruled out because it is generative) were **not** measured; they matter only if OCR becomes a primary text source (D4).
- **The Nov 2026 QPs (6 papers) have no SA yet**, and they are among the worst scans (P5 has 7 pages below 0.80). See D4.

**S3: tables.** On four table-heavy answer pages (P1, P2, P5, MTP P4), PyMuPDF's sorted plain text keeps each table row on one line with its values in order, and reads correctly against the render. `find_tables()` is worse: spurious empty columns, and rows without rules merged into one cell. Decision: store sorted native text plus line bboxes; no structured table extraction in B2. A `has_table` warning is set when the item's pages have ≥3 multi-column rows (v1's heuristic). The reader always shows the page image.

**S4: group-wise RTP/SA files are duplicates; no splitting needed.** For every group file, all three per-paper files of the same attempt exist, and each per-paper file is **91–100%** contained in the group file (8-word shingles). What the group file adds is front matter (cover, "Objective & Approach", contents), the applicability notice and, for SAs, examiner's comments. Decision: group-wise files become `excluded: duplicate of per-paper files`, with the coverage per paper recorded in `extract_note`. Their pages still go into `document_page` (searchable), and no items are made from them. U5 is closed.

**S5: "Content" files and examiner's comments.**
- The two 3-page "Content" files (May 2025, G-I and G-II) are a cover, a copyright page and a contents list → `excluded: front matter`.
- The examiner's comments files are what they say (6–8 pages each), except **doc 178** (Nov 2024 G-II, listed by ICAI as "Summary of Examiners' Comments", 140 pages): it is the full Group II SA compilation, with the comments at the end. ICAI's link title is misleading; B1 recorded it faithfully. The S4 duplicate rule catches it by content: page text only, no items. No B1 change is needed.

**S6: speed.**

| Step | Measured |
|---|---|
| Text + layout blocks, 23,191 native pages | 30 s (7 workers) |
| OCR, 891 QP pages | 121 s (7 workers) |
| Segmentation (v1, for scale) | 0.2–4 s per document |
| Page render, 150 dpi | 30 ms/page, 213 KiB/page |

A full run should take about 10 minutes, well under the 1-hour target. Rendering all 24k pages up front would add only ~2 minutes but **~5 GiB** of PNGs. So renders are lazy: made and cached on first use (golden checks, audits, later the reader). `--jobs` defaults to cores − 1. Set `OMP_THREAD_LIMIT=1` for tesseract in workers, and silence its stderr ("Image too small to scale" noise).

## Scope
**Extracted into items:**

| Family | Documents | Item kinds | Answer source |
|---|---|---|---|
| MTP | 84 question + 84 answer files | question, mcq, sub-parts | the paired answer file of the same series and paper. Corrigenda are linked as notes (`checks`/`blocks`); the text is never rewritten. |
| QP + SA | 36 scanned QPs with their 36 per-paper SAs (May 2024 – May 2026) | question, mcq, sub-parts | the SA. Items live on the SA (`item.document_id` = SA), so text and cited pages always come from the same file. The QP is OCR'd to cross-check, and its page span is stored in `item.blocks.qp`. The 6 Nov 2026 QPs have no SA yet: D4. |
| RTP | 45 per-paper files (role `combined`) | question, mcq, sub-parts | the same file (QUESTIONS section, then SUGGESTED ANSWERS) |
| Case-scenario booklets | 11 | case_scenario with mcq children, descriptive parts | the same booklet |
| IBS digest, model test papers | 2 + 2 | case_scenario, question | the same file, or the paired model answer |
| Study material | 184 chapter/unit files of the May 2027 editions | illustration (with solution), practice questions / "test your knowledge" (question, mcq) | the same file |

**Page text only, no items:** examiner's comments (SA `reference`), statutory/judicial updates, applicability notices, syllabus, section weightage, and the **group-wise RTP/SA compilations** (12 RTP + 6 SA files, plus doc 178; S4 shows they duplicate the per-paper files). Their text goes into `document_page` so B3 (tagging, weightage, corrigenda) and search can use it.

**Every document gets an outcome:** `ok`, `attention`, `excluded: <reason>` or `failed: <error>`. Exclusion reasons are `duplicate of per-paper files` (group compilations, by the S4 coverage rule: every per-paper file ≥ 0.90 contained; the coverage is recorded), `front matter` (the two SA "Content" files) and `page text only` (the reference categories above). Nothing is silently dropped.

**Non-goals:**
- the concept tree, tagging, outdated labelling and corrigendum → concept links (B3)
- de-duplicating the same question across RTP, MTP and QP (recorded as a later idea; items stay separate)
- segmenting study-material theory text into concepts (B3)
- any UI or API (B4/F1)
- any LLM producing or correcting content
- Hindi and old-scheme material
- network access: `caf2 extract` never touches ICAI

## Contracts (frozen before the lanes start)
1. **Page layer (`castudy/extract/pages.py`).** Each document's pages become `PageText(page_no, text, source native|ocr, chars, ocr_confidence)` plus layout `Block`s (bbox, text, font size, bold), ported from v1 `blocks.py`.
   - OCR runs automatically for a page under the native-text threshold.
   - OCR runs at 300 dpi; results are cached by blob SHA-256 and page in `data/cache/ocr/`.
   - The OCR engine sits behind a small interface (`OcrEngine.page_text(page) -> (text, lines)`); Tesseract via PyMuPDF is the only implementation in B2, so a better engine can be swapped in on evidence later.
   - OCR text is taken **unsorted** (S2: sorting reverses word order on `/Rotate 180` pages). Tesseract runs with `OMP_THREAD_LIMIT=1` in workers, and its stderr is captured, not printed.
   - `ocr_confidence` is the S2 **vocabulary score**: the share of OCR words (≥3 letters) found in a vocabulary built from the corpus's native text. The vocabulary is a frozen word list built once by L0 and stored in `data/cache/`, so scores are reproducible.
   - Normalisation is ported from v1: NFKC, ligatures, and ₹ from the backtick glyph (any span in a `Rupee` font, and standalone backtick spans).
   - Page renders (PNG, 150 dpi) are made **lazily** on first use and cached in `data/cache/renders/<sha>/<page>.png` (S6: rendering everything would take ~5 GiB).
2. **Extraction models (`castudy/extract/models.py`, Pydantic, frozen):**
   - `ExtractionUnit`: the documents extracted together: a question document, an optional answer document, corrigenda, and source metadata from `source_item`.
   - `ExtractedItem`: kind, number, ordinal, children, question pages, answer pages, marks, question_text, answer_text, mcq_options, mcq_key, blocks (page + bbox references, so a later reader can highlight), warnings.
   - `ExtractionResult`: unit, extractor name and version, items, document-level check results, outcome.
   - **Number labels** must be unique within a parent, because MTP and SA numbering restarts in Division B / Part II (S1). Top-level labels carry a prefix: `MCQ 7`, `Q3`, `CS II` (case scenario or case study), `ILL 12` (illustration), `EX 4` (P1 example), `TYK 5` (test your knowledge). Children use the source's own label relative to the parent: `MCQ 3` under `CS I`, `(b)`, then `(ii)`. The display form (`Q3(b)(ii)`) is derived from the path.
3. **Extractor interface.** Extractors are **pure functions `(unit, pages) -> ExtractionResult`**: no database, no network, no clock (the same rule as B1 parsers).
   - A registry maps (category, role, paper?) to an extractor plus a YAML profile, starting from v1's `s2023.*` profiles.
   - The unit builder pairs documents from manifest metadata: MTP question ↔ answer by attempt, series and paper; QP ↔ SA by attempt and paper or group.
4. **Check framework (`castudy/extract/checks.py`).** A check is `(item or unit) -> CheckResult(name, severity blocking|warning, ok, detail)`. Shared checks, built first:
   - **numbering:** continuous and unique per level; no gaps unless the paper offers a choice ("attempt any four of five")
   - **marks:** per-question marks parse; the paper total matches the declared maximum (100 for Final papers) after choices
   - **MCQ:** 4 options, the key is one of them, and every MCQ has a key when an answer source exists
   - **pairing:** every question has an answer when its unit has an answer source, and no answer is orphaned
   - **pages:** page spans lie within the document and point at real blob pages (hash verified)
   - **text:** non-empty and at least a minimum length; OCR vocabulary score ≥ 0.80 (warning); no unresolved hyphenation or header/footer residue (warning); `has_table` (warning, S3)
   - **source structure:** contents pages (dot-leader lines) yield no items, and an item heading seen twice in one document is an error, not a `.repeat` (v1 failure seen in S1)

   An item publishes when no blocking check fails; otherwise it is `attention`, with the failing checks stored in `item.checks`. Warnings never block; they are stored and shown with the item (D3).
5. **Migration `0003_extraction`:**
   - new table `document_page`: (document_id, page_no) PK, text, source, chars, ocr_confidence
   - new `document` columns: `extractor`, `extractor_version`, `extracted_at`, `extract_status` (ok|attention|excluded|failed), `extract_note`
   - **stable item identity:** re-extraction upserts by the existing unique key (document_id, parent_item_id, number), so item ids survive re-runs (B4 attempts and flags will point at them). Items that vanish are reported, never cascade-deleted silently.
6. **CLI (offline):**
   - `caf2 extract [--category …] [--document SHA] [--force] [--jobs N]`: runs on new or changed documents (or a changed extractor version), in parallel across processes, and records an `ingest_run`.
   - `caf2 attention [--json]`: the needs-attention list (items and documents with reasons and source pages).
   - `caf2 status`: gains an extraction section with documents per outcome and items per family, kind and status.
   - `caf2 golden check`: compares the current extraction with the golden set.
7. **Golden-set format.** The repo is public, so extracted ICAI text must not be committed.
   - **Committed** (`tests/golden/<family>/<doc>.json`): structure only: item numbers, kinds, page spans, marks, MCQ keys, option count, and SHA-256 of whitespace-normalised question and answer text, plus at most the first 60 characters of each.
   - **Local only** (`data/golden/`, gitignored): the full verified text.
   - CI runs the structural tests against small trimmed inputs (one-page excerpts made like the B1 fixtures). The full golden check runs locally, where the blobs exist. Owner decision D1, 2026-12-04.

## Spikes (before the lanes; all offline, no ICAI traffic) — done, see [Spike results](#spike-results-2026-12-04)
| # | Question | Method | Decides |
|---|---|---|---|
| S1 | Do v1's 16 profiles still fit? What are the 62 text-less SM pages? | Port `blocks` + `segmenter` minimally. Run each profile on one recent document per family (MTP Q/A 2026-11, RTP 2026-11, SA 2026-05, case-scenario booklet, SM chapter). Count items, numbering and marks totals against the page renders. | Which profiles to reuse or rewrite per lane. Whether the text-less SM pages need OCR or are blank. |
| S2 | QP OCR quality and the SA-as-source assumption | OCR 2 QPs (one old, one recent). Time per page. Compare OCR text with the SA's reprinted questions (character similarity). Check that SAs reprint all questions in 3 more attempts and papers. | QP role: primary text vs cross-check. The OCR confidence threshold. |
| S3 | Are tables and working notes in answers readable? | Extract 5 answer pages heavy with tables (P1, P2, P4, P5) to text and blocks, and compare with the renders. | How tables are stored (text vs block layout). Whether `has_table` is a warning. |
| S4 | Can group-wise RTPs and SAs be split per paper? | Detect "PAPER – N" headings and page ranges in 2 RTP and 2 SA group files. | The splitting rule; otherwise per-question paper headers; otherwise attention. |
| S5 | What are the SA "Content" files and examiner's comments? | Read 2 of each. | `excluded` vs page-text-only. |
| S6 | Will the 1-hour target hold? | Time page text, OCR and segmentation on the S1 documents, then extrapolate to 24k pages with `--jobs` = cores − 1. | The `--jobs` default; whether the OCR cache matters. |

Raw spike evidence goes to `data/spikes/b2/` (ignored). Results update this plan before approval.

## Lanes (after the contracts land, in parallel worktrees)
| Lane | Owns | Delivers |
|---|---|---|
| **L0 (me, first, serial)** | `castudy/extract/{pages,models,checks,registry,units,render}.py`, migration `0003`, the `caf2 extract/attention/golden` skeleton, the golden harness | Contracts 1–7. `document_page` filled for all 560 documents (native + OCR) with the vocabulary score. Shared checks with unit tests. The outcome rules for excluded documents (S4 duplicate rule, front matter, page text only). |
| **A: MTP** | `extract/families/mtp.py`, its profiles, golden files and tests | Division A (case scenarios, MCQs) and Division B (descriptive, choice rules) items; Q↔A pairing across 84 pairs; MCQ keys from both key-table and inline answer layouts; corrigendum notes; P6 case-study papers. Golden docs cover the answer-layout variants (S1), not years: ≥ 3. |
| **B: QP + SA** | `extract/families/qp_sa.py`, … | SA-sourced items (Part I MCQs + key table; Part II "Question N" with answers), including P6 "any four of five case studies". QP OCR cross-check and `blocks.qp` page links, with similarity reported. D4 handling of the Nov 2026 QPs. 2–3 golden docs. |
| **C: RTP** | `extract/families/rtp.py`, … | QUESTIONS → SUGGESTED ANSWERS files, MCQ key lists, addenda/corrigenda notes. 2–3 golden docs. |
| **D: Booklets** | `extract/families/booklets.py`, … | Case-scenario booklets (contents page skipped; case → MCQ children with "Option (c) … Reason" answers + descriptive parts), IBS digest, model test papers. 2–3 golden docs. |
| **E: Study material** | `extract/families/study_material.py`, … | Illustrations with solutions (P1 also `Example n`), Test Your Knowledge / theoretical / practical questions with their answers, per paper (P1–P5; markers differ per paper, S1). Items carry their `part` (`M1/Ch3/U1`) for B3. ≥ 1 golden doc per paper (5). |

Each lane codes against the frozen contracts with its own golden documents, and doesn't wait for the others. It builds its golden set by checking extracted items against page renders (Claude, item by item), then turns them into regression tests.

**Integration (me):**
1. Merge lanes in order L0 → A → B → C → D → E, with full checks after each merge.
2. A full `caf2 extract` from scratch, timed.
3. **Haiku audits:** a seeded 10% sample per family. Each auditor sees the rendered source page(s) and the extracted item, never the extractor's code, and reports per-field agreement. Every disagreement is resolved by Claude against the render: a fix, or an explained exception. Audits never change data themselves.
4. Triage the needs-attention list: fix the systematic causes; leave genuine one-offs listed with a reason.
5. Rerun to prove idempotency and stable item ids.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner decision? |
|---|---|---|---|---|---|
| U1 | Do v1's `s2023` profiles fit the 2024–2026 layouts? | Lanes rewrite more than planned | **Resolved (S1): they fit none.** Port the page layer only; family extractors are new. | v1 kept as reference | No |
| U2 | QP OCR quality | Wrong question text | **Resolved (S2):** SA text is primary for 36 papers; QP OCR only cross-checks. Vocabulary score ≥ 0.80 as a warning. | Swap the OCR engine behind its interface if OCR ever becomes primary (D4) | No |
| U3 | Do SAs reprint every question, in every attempt? | Missing questions | **Resolved (S2):** all 36 pairs reprint every question; only QP page 1 (instructions) is absent | A QP page with no SA match → attention, with OCR text and page image | No |
| U4 | Tables and working notes in answers | Unreadable answers | **Resolved (S3):** sorted native text keeps rows intact; `find_tables()` is worse | The page image beside the text. `has_table` warning. | No |
| U5 | Group-wise RTP/SA split | Wrong paper attribution | **Closed (S4):** group files duplicate the per-paper files (91–100% contained) → excluded, page text only | — | No |
| U13 | Nov 2026 QPs (6 papers) have no SA yet | No items, or OCR-quality items, for the most recent attempt | D4 | Re-run `caf2 fetch` + `caf2 extract` when the SAs appear | **Yes (D4)** |
| U6 | MTP corrigenda | Studying an uncorrected question | Link the corrigendum to its item as a note; never edit the text | Document-level note | No |
| U7 | Item ids across re-extraction | Broken B4 history | Upsert on (document, parent, number); a test proves ids survive a rerun | Report vanished items, never delete silently | No |
| U8 | Golden data in a public repo | Leaking ICAI text | Structure + hashes + ≤60-character snippets committed; full text local (contract 7) | — | Decided (D1, 2026-12-04) |
| U9 | The 1-hour target | Misses the speed goal | **Resolved (S6):** ~10 min expected (blocks 30 s, OCR 121 s on 7 workers); renders are lazy | Incremental runs only touch new documents | No |
| U10 | Study-material question kinds vary by paper | Lane E misses a kind | **Confirmed (S1 marker counts):** P1 adds `Example n`; P3/P5 illustrations mostly lack a SOLUTION heading. Lane E has a golden doc per paper. | Unrecognised blocks → attention, counted per paper | Scope decided (D2, 2026-12-04) |
| U11 | Haiku auditor reliability | False alarms or misses | Seeded sample; Claude resolves each disagreement against the render | Larger sample for a family with many disagreements | No |
| U12 | Text-less pages outside QPs (62 SM, 10 RTP, …) | Missed content | **Resolved (S1):** all are blank except covers, two divider pages and one rotated org chart | The vocabulary score flags image pages; the page image is the content | No |

## Owner decisions (2026-12-04)
- **D1, golden set and the public repo: decided.** Commit structure, text hashes and ≤60-character snippets; keep the full verified text local in `data/golden/` (contract 7).
- **D2, study-material scope in B2: decided.** Extract illustrations (with solutions) and practice questions as items in B2 (lane E). The B3 concept tree is built later from the same files.
- **D3, publish rule: confirmed.** A failing blocking check makes an item `attention`. Items with only warnings publish, with the warnings shown alongside (contract 4).

- **D4, the Nov 2026 question papers (no SA yet): open.** These are the 6 most recent papers. Their OCR is the worst in the set (P5: 7 pages below 0.80).
  - **(a) Defer (recommended).** The QPs get OCR page text (searchable) and the outcome `excluded: awaiting SA`. Items are made when ICAI publishes the SAs and `caf2 fetch` picks them up. No OCR text is ever shown as an item. The Nov 2026 RTPs and MTPs (native text) are extracted as usual.
  - **(b) Extract now from OCR,** every item `attention` with the page image. First, a small OCR bake-off spike: Tesseract with preprocessing vs PaddleOCR vs Apple Vision on the ~22 flagged pages, plus pages that have an SA reference text. Score on vocabulary rate and similarity to the reference, then pick the engine. It adds a day and possibly a heavy dependency, for items that are replaced once the SAs arrive.

Still needed: D4 and owner approval of the whole plan.

## Exit criteria
1. ruff, strict mypy and pytest are green, locally and in CI. Migration `0003` passes the model/migration parity test.
2. **Golden:** every lane's golden documents (≥ 2 each, ≥ 10 in total, covering all six families) pass with **zero failures**, structural tests in CI and full text locally.
3. **Coverage:** every downloaded document has an extraction outcome, with 0 unexplained. Items per family, kind and status are reported in `caf2 status`.
4. **Measurable completeness:**
   - MTPs: all 84 question files give items for the paper's full numbering, and marks totals reconcile to 100 (after choices) for each paper.
   - QPs: all 36 with an SA are linked to their SA items (`blocks.qp`), and OCR similarity is reported. The 6 Nov 2026 QPs follow D4.
   - Group-wise RTP/SA files: each is excluded with its per-paper coverage recorded (≥ 0.90).
   - All MCQs in MTP/QP/RTP/booklets have keys, or are on the attention list with a reason.
5. **Audit:** the Haiku 10% sample per family is done, and every disagreement is resolved with a fix or an explained exception. Agreement rates are reported per field.
6. **Needs attention:** the list size is recorded per family and reason; systematic causes are fixed and remaining entries are explained.
7. **Speed:** a full unattended `caf2 extract` from an empty item table finishes in **< 1 hour**, timed, with the page and OCR count.
8. **Idempotent:** a second run changes 0 items and keeps every item id. A changed extractor version re-extracts only its family.
9. The B2 retro is written: numbers, surprises, contract changes, inputs for B3.

## Rough size (an estimate, to be replaced by S6 and the real run)
v1 averaged ~32 items per extracted PDF. After the S4/S5 exclusions there are 363 extraction units (84 MTP pairs, 36 QP+SA, 45 RTP, 10 booklets, 2 IBS digests, 2 model test papers, 184 SM files, though some SM files such as initial pages hold no questions), so expect items **on the order of 10,000** including sub-parts and study-material illustrations (P4 SM alone has 177 illustrations). The full run should take about 10 minutes (S6).
