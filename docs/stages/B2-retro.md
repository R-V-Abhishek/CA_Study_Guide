# B2 — Extraction and verification: retro (2026-12-04)

## Delivered
- `castudy.extract`:
  - `models`: the frozen item/result contract (contract 1), with OR-alternative labels (`Q3 alt`, `or_group`), `ChoiceGroup` on results and on items (`choices`), and blocking extractor `problems` next to non-blocking `warnings`
  - `pages`: the page layer (PyMuPDF text, Tesseract OCR behind one function, furniture detection), `PAGE_LAYER_VERSION = "4"`
  - `checks`: the shared item and document checks (contract 4)
  - `units`, `process`, `run`, `persist`: units of work, signatures, idempotent upserts and the run report
  - `text`: shared line helpers (`body_lines`, `split_marks`, `join_lines`, `span_of`, `blocks_of`, `option_letter`, `drop_option_heading`)
  - `preview`: `caf2 preview --family/--document [--jobs] [--out]`, extraction without the database, used to diff every extractor change
  - families: `mtp` (+ `mtp_p6`), `qp_sa`, `rtp`, `booklet` (booklets, IBS digests, model test papers) and `study_material`
- Migration `0003`: the B2 columns on `document` and the `item` table.
- CLI: `caf2 extract [--force]`, `caf2 preview`, `caf2 golden check|record`, and `caf2 status` with the extraction section.
- 17 golden files in `tests/golden/` (all six families), structural in CI, full text locally under `data/golden/`.
- `scripts/b2_audit.py`: seeded 10% samples, audit packets (page renders + item), agreement rates and the disagreement list.
- Build: L0 contracts were done serially, five lanes (A MTP, B QP/SA, C RTP, D booklets, E study material) ran in parallel worktrees, and the integrator merged them A → E with full checks after each merge. Audit fixes followed on the same branch (`b2-extraction`).

## Exit criteria — evidence
| # | Criterion | Result |
|---|---|---|
| 1 | ruff, strict mypy, pytest | Clean; **253 passed**, including the model/migration parity test for `0003`. CI runs when `b2-extraction` is pushed (not yet). |
| 2 | Golden | **17 files, 0 failures** (booklet 2, ibs 1, mtp 3, qp_sa 3, rtp 3, study_material 5). Six were updated after audit fixes. Each re-recording keeps the original verification and appends what changed and how it was checked. None was weakened: two now send items the old file had published to attention (both wrong, see below). |
| 3 | Coverage | All 560 documents have an outcome: **403 ok, 49 attention, 108 excluded**, 0 unexplained (the reasons follow under Needs attention). `caf2 status` reports items per family, kind and status. |
| 4 | Completeness | **MTP:** all 84 question files give items. 83 papers reconcile to 100. P5 Jan 2026 Series II gives 114: the paper prints no Division B choice instruction (others say "Q1 compulsory, any four of the rest", which gives 100), so it stays on attention as printed. **QP/SA:** 1,024 items carry `blocks.qp`. The 6 Nov 2026 QPs are `excluded: awaiting SA` with OCR page text (D4). **Group-wise RTP/SA:** 19 are excluded as duplicates of the per-paper files, with the lowest per-paper coverage at **0.91**; 10 more hold no per-paper content (front matter, examiner's comments), and 1 is contained in the per-paper files. **MCQ keys:** 4,831 MCQs, 17 without a key, all 17 on attention. |
| 5 | Audit | Haiku audited **1,107 items** (10% per family, seed 2026), plus re-audits of every item fixed after its first verdict. **All 172 remaining disagree/unsure verdicts are resolved** (ledger below). Agreement per field is in the next section. |
| 6 | Needs attention | **75 items** and 49 documents, by family and reason below. Every systematic cause the audit found was fixed or turned into a blocking check, and what remains traces to the source. |
| 7 | Speed | From an empty item table with a **cold OCR cache**, on a scratch copy of the database: **18.8 min** wall clock (1,126 s; the run report counts 206 s for the units themselves, and the rest is cold-cache work before them). 24,082 pages, 891 OCR. It gave the same 12,085 items, 12,010 published and 75 attention, as the dev database, and its second run changed 0. Warm cache, forced full run: **47 s**. |
| 8 | Idempotent | A second run changes **0 items**. A forced full re-run keeps all **12,085 ids** and reports 12,085 unchanged. A version bump re-extracts only its family (for example RTP v6: 42 units, the other 386 unchanged). |
| 9 | Retro | This file. |

## Items (final run)
| Family (category) | Items | Published | Attention |
|---|---|---|---|
| mtp | 3,555 | 3,552 | 3 |
| study_material | 2,776 | 2,766 | 10 |
| case_scenario (booklets) | 2,367 | 2,347 | 20 |
| suggested_answer (QP/SA) | 1,418 | 1,381 | 37 |
| rtp | 1,200 | 1,200 | 0 |
| ibs_case_digest | 769 | 764 | 5 |
| **Total** | **12,085** | **12,010** | **75** |

From 24,082 pages, 891 of them OCR.

## Audit
### Agreement per field
These are agreeing verdicts out of judged ones ("n/a" is not counted). The rates are after the fixes; every fixed item was re-audited.

| Family | number | kind | question | answer | marks | options | key | q pages | a pages |
|---|---|---|---|---|---|---|---|---|---|
| booklet | 192/192 | 192/192 | 192/192 | 187/192 | — | 192/192 | 191/192 | 192/192 | 191/192 |
| ibs | 68/68 | 68/68 | 68/68 | 67/68 | — | 46/46 | 46/46 | 68/68 | 68/68 |
| mtp | 325/327 | 326/327 | 319/327 | 293/296 | 238/296 | 163/163 | 163/163 | 326/327 | 294/296 |
| qp_sa | 131/131 | 131/131 | 127/131 | 111/115 | 105/112 | 57/57 | 57/57 | 131/131 | 128/131 |
| rtp | 112/112 | 112/112 | 112/112 | 89/90 | — | 48/48 | 48/48 | 112/112 | 98/99 |
| study_material | 235/277 | 277/277 | 276/277 | 257/274 | — | 3/3 | 3/3 | 277/277 | 268/277 |

The low numbers have causes other than extraction errors:
- MTP marks: 58 "unsure" verdicts, because the group note ("15 × 2 = 30 Marks") sits on a page outside the packet.
- Study-material numbers: 42 verdicts on the label contract, whose labels continue across sections.

### Resolution ledger (172 verdicts)
The ledger is `data/audits/b2/resolutions.json`, made by `data/audits/b2/resolve.py`. Both are ignored, because they quote ICAI text.

| Resolution | Verdicts | What it covers |
|---|---|---|
| packet | 80 | The packet did not render the page the field needs: at most 4 pages per span, or an MTP's group-marks note on another page. The rendered part agrees in every case. MTP marks are also covered by the per-paper marks-total check. |
| contract | 44 | Labels by the agreed contract. Study-material labels continue across sections that restart numbering, with the printed number in `meta.source_number` (checked on all 39). P3 "Test Your Understanding n" is `Q n` (no TYU prefix). Others: CS 4/Q7 for "4.7", and `(c) alt` for an OR part. |
| known_gap | 17 | Study-material solutions that run on into the theory after them (9 items, 16 verdicts), and one case whose closing data tables attach to its last part. |
| page_layer | 12 | Stacked fractions flattened (5), footnotes joined into the text flowing past them or left out (6), and a table that loses two column headers (1). |
| auditor | 10 | Stems that rely on case facts: the auditor was unsure, but the text is verbatim. Also a parent whose answers live on its parts, and a question span that starts mid-scenario because the facts sit on the parent case. |
| source | 7 | The extraction matches the PDF: an answer that ends mid-sentence, "identity", "10,0000" in the text layer, an answer number printed without its dot, a body line set in a 14 pt bold heading font, and a marks line printed once for an OR pair. |
| attention | 2 | Merged booklet answer rows. They are now blocking extractor problems, so the items sit on the needs-attention list. |

### Fixed because of the audit (each with a test or golden change, and a preview diff showing only the target items changed)
- **Page layer:**
  - wrapped running-header lines ("PROFESSIONAL ETHICS")
  - page numbers mid-body and in the bottom zone
  - page-number lines that follow the page offset
- **MTP:**
  - "Total = N Marks" lines no longer end up in the last option
  - lettered stem-table rows that restart at (a) before the options are now stem, not options
  - a "Note:" under the options now belongs to the question
- **All families:** an "Options" heading is dropped from MCQ stems (RTP needed it in two more places).
- **Booklets:**
  - merged answer rows are now a blocking problem
  - a numbered line inside the options (MCQs absorbed after a duplicated "3.") is now blocking, not a warning
  - "Note:" lines stay in the stem
- **RTP:**
  - a question stays whole when a part label recurs inside its answer
  - answers run through a table header's bare "No." line
  - key-table MCQs link to the key table's page (with no answer text, because the row holds other keys)
- **Study material:**
  - a large numbered heading in a non-bold font ends a solution
  - numbered working-table rows ("5. Total loan 2,00,00,000") stay in their answer, where before they started the next one and mis-paired it
  - MCQ keys link to the key's page
- **Shared check:** an MCQ option that holds another option list ("Options:" or two "(a)…" lines) is blocking.
- **Audit harness:** re-sampling keeps the audited set. Re-drawing after 26 deletions had silently changed the RTP sample.

## Needs attention
| Category | Reason | Items |
|---|---|---|
| case_scenario | extractor (merged answer rows; options absorbing misnumbered MCQs) | 15 |
| case_scenario | mcq | 6 |
| suggested_answer | marks (not printed in the SA) | 27 |
| suggested_answer | mcq ("No correct option" keys) | 11 |
| study_material | pairing (no answer found) | 10 |
| ibs_case_digest | mcq / pairing | 3 / 2 |
| mtp | mcq / pairing | 1 / 2 |

One item can fail two checks.

Documents on attention:
- Most hold an attention item.
- Other reasons:
  - **2 model test paper compilations:** the contract has no paper level, so a contract change is requested.
  - **QP/SA marks totals:** P6 Jan 2026 gives 94, P5 May 2026 gives 95, and P5 May 2025 gives 70. The last QP holds Part II only.
  - **MTP P5 Jan 2026 Series II:** 114, as above.
  - **1 study-material chapter:** its illustration numbering restarts inside the file.
  - **Orphan answers:** 2 units.

## Surprises
- **The audit found real defects that no check caught**, mostly at boundaries: running headers and page numbers inside text, option lists absorbing notes, totals or other MCQs, and answers cut by table rows. Each fix was found from a single sampled item. A preview diff over the whole family then showed every other item it touched, usually 1–15.
- **The golden set had recorded wrong items** as correct. Two of them now go to attention: a booklet MCQ whose option (d) holds MCQs 3–5, and an IBS MCQ whose real options are nested in option (d). Golden files catch regressions, not original mistakes.
- **Seeded re-sampling is not stable** when the population changes. Deleting 30 RTP part items moved 92 of the 113 RTP picks. The harness now keeps the audited set.
- **Haiku auditors judged well on text but poorly on context:** stems that depend on case facts were marked "unsure", and once they read a marks line wrongly (checked against the page text). Batches of 20 items with a strict brief worked. One auditor skipped writing one verdict, so the prompt now asks for each verdict to be written as soon as that item is judged.
- **Shell aliases (`cp -i`, `ls` icons)** hung or broke two command chains. Use `command cp` and globs.

## Contract changes during the stage
- Labels: `( alt\d?)?` suffix for OR alternatives, and `or_group` on both.
- `ExtractedItem.choices` (choices among its own children) and `ExtractedItem.problems` (blocking extractor problems).
- `numbering_check`: MCQ numbers run document-wide or restart per parent, and alternatives are skipped.
- `item_marks` applies item-level choices. `blocks["choices"]` is persisted.
- A keyed MCQ may have an answer span with no answer text (it points at the key's page).
- `PAGE_LAYER_VERSION = "4"` (furniture rules); extractor versions: mtp 4, qp_sa 3, rtp 6, booklet 4, study_material 4.

## Known gaps and inputs for B3
- **Study-material solution overrun (~3%, 9 of 274 audited answers):** the theory after a P3–P5 illustration resumes with a body-size bold sub-heading that looks like the solution's own sub-headings, so the answer runs on until the next boundary. B3 concept tagging should not treat that text as part of the solution. A layout signal (a box border, a "Conclusion" line) may separate them.
- **Option leaks outside the sample** (found by a database scan, still published): two QP/SA MCQs whose option (a) starts with stem text, and one MTP match-the-following MCQ whose combination options are folded into option (d). A check for options much longer than their siblings would catch the first kind.
- **Page layer:** stacked fractions, footnotes and some table headers. These are visible in the renders, and the item keeps its page link.
- **Requested contract changes:** a paper level for model test paper compilations; section-qualified TYK labels or a `TYU` prefix; illustration numbering that restarts inside a file. The 210 P1 "Example" blocks are boundaries only and are not itemised.
- **Other:**
  - upper-roman `(II)` labels are stored lower-cased
  - the Sep 2025 P6 QP OCR fails on a stippled background
  - document titles carry mojibake ("â€“")
  - some MTP answer-file headers name a different series month
  - there are 42 RTP units, not 45: some files hold two papers
- **Audit packets** render at most 4 pages per span. That caused 80 of the 172 open verdicts. Raise the cap, or render the last page, for the next audit.
- **Inputs to B3:** 12,010 published items, each linked to its source pages (`page_start/end`, `answer_page_*`, `blocks`). `meta` holds printed numbers, sections, titles and topics. Study-material items carry the chapter `part`.
