# B2 — Extraction and verification: detailed stage plan

Status: **draft, 2026-12-04**. The owner decided D1–D3 on 2026-12-04 (below). Next: run the spikes (S1–S6), update this plan with their results, then owner approval of the whole plan (`pbp`). Nothing gets built before approval.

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
- The schema already has `item` (kind question|mcq|illustration|case_scenario, nested parts via `parent_item_id`, question and answer pages, marks, MCQ options and key, `checks` JSONB, status published|attention, outdated flag) and `document.profile`.

## Scope
**Extracted into items:**

| Family | Documents | Item kinds | Answer source |
|---|---|---|---|
| MTP | 84 question + 84 answer files | question, mcq, sub-parts | the paired answer file of the same series and paper. Corrigenda are linked as notes (`checks`/`blocks`); the text is never rewritten. |
| QP + SA | 42 scanned QPs + 26 per-paper and 18 group-wise SAs | question, mcq, sub-parts | the SA. Question text comes from the SA (native); the QP is OCR'd to cross-check and to link the QP page. |
| RTP | 45 per-paper + 12 group-wise (role `combined`) | question, mcq, sub-parts | the same file (answers follow questions) |
| Case-scenario booklets | 11 | case_scenario with mcq children, descriptive parts | the same booklet |
| IBS digest, model test papers | 2 + 2 | case_scenario, question | the same file, or the paired model answer |
| Study material | 184 chapter/unit files of the May 2027 editions | illustration (with solution), practice questions / "test your knowledge" (question, mcq) | the same file |

**Page text only, no items:** examiner's comments (SA `reference`), statutory/judicial updates, applicability notices, syllabus, section weightage. Their text goes into `document_page` so B3 (tagging, weightage, corrigenda) and search can use it.

**Every document gets an outcome:** `ok`, `attention`, `excluded: <reason>` (e.g. the SA "Content" index files, once S5 confirms they are indexes) or `failed: <error>`. Nothing is silently dropped.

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
   - Page renders (PNG, 150 dpi) are cached in `data/cache/renders/<sha>/<page>.png` for audits and, later, the reader.
2. **Extraction models (`castudy/extract/models.py`, Pydantic, frozen):**
   - `ExtractionUnit`: the documents extracted together: a question document, an optional answer document, corrigenda, and source metadata from `source_item`.
   - `ExtractedItem`: kind, number (e.g. `3`, `3(b)`, `3(b)(ii)`), ordinal, children, question pages, answer pages, marks, question_text, answer_text, mcq_options, mcq_key, blocks (page + bbox references, so a later reader can highlight), warnings.
   - `ExtractionResult`: unit, extractor name and version, items, document-level check results, outcome.
3. **Extractor interface.** Extractors are **pure functions `(unit, pages) -> ExtractionResult`**: no database, no network, no clock (the same rule as B1 parsers).
   - A registry maps (category, role, paper?) to an extractor plus a YAML profile, starting from v1's `s2023.*` profiles.
   - The unit builder pairs documents from manifest metadata: MTP question ↔ answer by attempt, series and paper; QP ↔ SA by attempt and paper or group.
4. **Check framework (`castudy/extract/checks.py`).** A check is `(item or unit) -> CheckResult(name, severity blocking|warning, ok, detail)`. Shared checks, built first:
   - **numbering:** continuous and unique per level; no gaps unless the paper offers a choice ("attempt any four of five")
   - **marks:** per-question marks parse; the paper total matches the declared maximum (100 for Final papers) after choices
   - **MCQ:** 4 options, the key is one of them, and every MCQ has a key when an answer source exists
   - **pairing:** every question has an answer when its unit has an answer source, and no answer is orphaned
   - **pages:** page spans lie within the document and point at real blob pages (hash verified)
   - **text:** non-empty and at least a minimum length; OCR confidence above the threshold (warning); no unresolved hyphenation or header/footer residue (warning)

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

## Spikes (before the lanes; all offline, no ICAI traffic)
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
| **L0 (me, first, serial)** | `castudy/extract/{pages,models,checks,registry,units,render}.py`, migration `0003`, the `caf2 extract/attention/golden` skeleton, the golden harness | Contracts 1–7. `document_page` filled for all 560 documents (native + OCR). Shared checks with unit tests. |
| **A: MTP** | `extract/families/mtp.py`, its profiles, golden files and tests | Q↔A pairing across 84 pairs, MCQ keys from the answer files, corrigendum notes, 2–3 golden docs (one per layout era: 2024, 2025, 2026). |
| **B: QP + SA** | `extract/families/qp_sa.py`, … | SA-sourced questions and answers. QP OCR cross-check and page links. Group-wise SA split. Examiner's comments as page text. 2–3 golden docs. |
| **C: RTP** | `extract/families/rtp.py`, … | Combined Q-then-A files, group-wise split, addenda. 2–3 golden docs. |
| **D: Booklets** | `extract/families/booklets.py`, … | Case-scenario booklets (case → MCQ children + descriptive parts), IBS digest, model test papers. 2–3 golden docs. |
| **E: Study material** | `extract/families/study_material.py`, … | Illustrations with solutions and practice questions per paper (P1–P5; P6 is the IBS digest). Items carry their `part` (`M1/Ch3/U1`) for B3. 2–3 golden docs across different papers. |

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
| U1 | Do v1's `s2023` profiles fit the 2024–2026 layouts? | Lanes rewrite more than planned | S1 per family | New profile per family; v1 kept as reference | No |
| U2 | QP OCR quality | Wrong question text | S2. SA text is primary; QP OCR only cross-checks | QP-only questions (if any SA omits one) go to attention, with the OCR text and page image | No |
| U3 | Do SAs reprint every question, in every attempt? | Missing questions | S2 sample of 3 more attempts | OCR'd QP text as primary for those, as attention | No |
| U4 | Tables and working notes in answers | Unreadable answers | S3 | Keep the block layout. The reader always shows the page image beside the text (design). `has_table` warning. | No |
| U5 | Group-wise RTP/SA split (12 + 18 files) | Wrong paper attribution | S4 | Per-question paper headers; else attention | No |
| U6 | MTP corrigenda | Studying an uncorrected question | Link the corrigendum to its item as a note; never edit the text | Document-level note | No |
| U7 | Item ids across re-extraction | Broken B4 history | Upsert on (document, parent, number); a test proves ids survive a rerun | Report vanished items, never delete silently | No |
| U8 | Golden data in a public repo | Leaking ICAI text | Structure + hashes + ≤60-character snippets committed; full text local (contract 7) | — | Decided (D1, 2026-12-04) |
| U9 | The 1-hour target | Misses the speed goal | S6; process pool; OCR cache | Accept a longer *first* run; incremental runs only touch new documents | No |
| U10 | Study-material question kinds vary by paper | Lane E misses a kind | Lane E samples every paper's chapters | Unrecognised blocks → attention, counted per paper | Scope decided (D2, 2026-12-04) |
| U11 | Haiku auditor reliability | False alarms or misses | Seeded sample; Claude resolves each disagreement against the render | Larger sample for a family with many disagreements | No |
| U12 | Text-less pages outside QPs (62 SM, 10 RTP, …) | Missed content | S1 classifies them; OCR runs automatically under the threshold | Attention | No |

## Owner decisions (2026-12-04)
- **D1, golden set and the public repo: decided.** Commit structure, text hashes and ≤60-character snippets; keep the full verified text local in `data/golden/` (contract 7).
- **D2, study-material scope in B2: decided.** Extract illustrations (with solutions) and practice questions as items in B2 (lane E). The B3 concept tree is built later from the same files.
- **D3, publish rule: confirmed.** A failing blocking check makes an item `attention`. Items with only warnings publish, with the warnings shown alongside (contract 4).

Still needed: owner approval of the whole plan once the spikes have updated it.

## Exit criteria
1. ruff, strict mypy and pytest are green, locally and in CI. Migration `0003` passes the model/migration parity test.
2. **Golden:** every lane's golden documents (≥ 2 each, ≥ 10 in total, covering all six families) pass with **zero failures**, structural tests in CI and full text locally.
3. **Coverage:** every downloaded document has an extraction outcome, with 0 unexplained. Items per family, kind and status are reported in `caf2 status`.
4. **Measurable completeness:**
   - MTPs: all 84 question files give items for the paper's full numbering, and marks totals reconcile to 100 (after choices) for each paper.
   - QPs: all 42 are linked to their SA questions, and OCR similarity is reported.
   - All MCQs in MTP/QP/RTP/booklets have keys, or are on the attention list with a reason.
5. **Audit:** the Haiku 10% sample per family is done, and every disagreement is resolved with a fix or an explained exception. Agreement rates are reported per field.
6. **Needs attention:** the list size is recorded per family and reason; systematic causes are fixed and remaining entries are explained.
7. **Speed:** a full unattended `caf2 extract` from an empty item table finishes in **< 1 hour**, timed, with the page and OCR count.
8. **Idempotent:** a second run changes 0 items and keeps every item id. A changed extractor version re-extracts only its family.
9. The B2 retro is written: numbers, surprises, contract changes, inputs for B3.

## Rough size (an estimate, to be replaced by S6 and the real run)
v1 averaged ~32 items per extracted PDF. About 330 documents here are question-bearing, so expect items **on the order of 10,000** including sub-parts and study-material illustrations.
