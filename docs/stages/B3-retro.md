# B3 — Concept tree and tagging: retro (2026-12-05)

## Delivered
- `castudy.concepts`:
  - `models`: the frozen contracts. Concept paths (`P1/M1/C3/U1/T2`, `P2/C5/T3`, paper roots), `ConceptTree`, `SourceFile`, `CitationRule`, `Weightage`, `UpdateBlock`, `Tag`, `TagItem`, `TagResult`.
  - `tree` and `papers` (lane A): trees from the module "DETAILED CONTENTS" lines with printed page labels; `map_files` explains every file.
  - `citations`: keys for INDAS, AS, SA, SQC, SQM, SRE, SAE, SRS, IT2025/IT1961, ITR, GST, IGST, GSTR, CUS, CTA, CA2013 and ACT:*. `item_act` picks the Income-tax Act by attempt. In P5, Customs text defaults to the Customs Act.
  - Lane B modules:
    - `mine`: the citation dictionary. Defining and dominant rules come from headings and text; ambiguous rules keep candidates; 1961-Act keys are never mined.
    - `weightage` and `weightage_map`: the committed section table and chapter shares.
    - `updates`: statutory and judicial update blocks.
  - `lexical` and `tagger` (lane C): passage BM25 with an inverted index, then the cascade source → citation → lexical → leftover, the D2 descent, the D5 case union, and the P6 rules below. `TAGGER_VERSION = "4"`.
  - `golden` and `metrics`: golden labels, plus precision and coverage per family, method and level.
  - `store`, `run`, `report`, `links`: idempotent upserts, signature-gated tags that keep manual tags, the D6 outdated rule, corrigendum and update links, and the status section.
- Migration `0004`:
  - concept kind, source and weightage columns;
  - `item.tag_signature`, `tag_status` and `tag_note`;
  - `item_concept.is_primary`, with a partial unique index (one primary per item), evidence and tagger version;
  - citation rule kind, paper and candidates;
  - corrigendum `kind` and `item_id`.
- CLI:
  - `caf2 concepts [--paper]`
  - `caf2 tag [--family] [--force]`
  - `caf2 golden-labels check`
  - the concepts section in `caf2 status`
  - leftover items in `caf2 attention`
- Fixtures:
  - 5 golden trees (`tests/golden_trees/p1–p5.json`);
  - 399 golden labels in six families (`tests/golden_labels/`), 382 decided, with the guideline [B3-labelling.md](B3-labelling.md).
- `scripts/b3_audit.py`: a blind, seeded tag audit (tagger and rival shown as an unlabelled A/B pair) and an outdated-flag sample.
- **Build:**
  - L0 contracts and migration came first, serially.
  - Lanes A (trees), B (citations, weightage, updates), C (tagger), D1 and D2 (golden labels) ran in parallel worktrees.
  - Lanes were merged A → B → C → D1 → D2, with full checks after each merge.
  - Integration and audit fixes followed on `b3-concepts`.

## Exit criteria — evidence
| # | Criterion | Result |
|---|---|---|
| 1 | ruff, strict mypy, pytest | Clean. **346 passed**, including the model/migration parity test for `0004`. CI green on `v2` (run 47491188804, 2026-12-05). |
| 2 | Trees | All six papers have trees: **1,502 concepts** (P1 549, P2 159, P3 173, P4 280, P5 337, P6 4, the thin D1 tree). The golden trees for P1–P5 match exactly (`test_golden_tree`: paths, order and page spans). `test_real_files_have_no_unexplained_file` and the run report show **0 unexplained files**. 32 tree warnings are in the run report: wrong printed labels kept, and headings placed by search. |
| 3 | Tagging | All 12,010 published items have an outcome: **9,589 tagged** (source 2,723, citation 1,667, lexical 5,199) and **2,421 on the leftover queue**, each with a reason. Golden labels, overall: precision **0.896**, coverage 0.733. The per-family and per-method table is below. **The proposed ≥ 0.95 is not met.** No margin reaches it, and citation-only tagging scores 0.887. The owner chose policy F (U5, 2026-12-05), see Tagging below. |
| 4 | Audit | Haiku audited **696 automatic tags** (10% of the 6,958 citation and lexical primaries on non-study-material items, seed 2026, stratified by family). It agreed with 574. Two blind Sonnet adjudicators resolved **all 122 disagreements**: tagger wrong 98, tie including the tagger 17, auditor wrong 7. The 98 led to the P6 case fix (tagger v4). On the 681 sampled tags still published, **audited precision is 0.871** (lexical 0.868, citation 0.878). Ledger: `data/audits/b3/resolution.json`, local. |
| 5 | Weightage | Every P1–P5 chapter carries its section, its range and a share. **Shares sum to exactly 100.00 per paper** (P1 17 chapters in 8 sections, P2 15/6, P3 19/5, P4 28/3, P5 32/7; P5 is split GST 80 / Customs 20). Every range in the table is found in the section-weightage document: 0 weightage problems. |
| 6 | Outdated and links | 1,191 items flagged: `repealed_act` 1,127 and `amended` 102. The 60-flag sample: `repealed_act` 28/30 supported (the 2 misses had the citation cut from the packet text). `amended` was 20/30 supported, so it was fixed to use heading keys only; under the fix, 8/9 of the still-flagged sample are supported. Links: 202 statutory and 9 judicial update links, 16 corrigendum links. 8 update blocks are unresolved (the P4 2026-11 judicial update has no chapter headings). 1 corrigendum is unresolved (doc 393: it names Q2 of a P4 MTP whose Q2 is on the leftover queue). |
| 7 | Speed | `caf2 concepts` 6.0 s; `caf2 tag` from scratch (version bump, all 12,010 changed) 102 s. With B2's cold-cache extraction (18.8 min), the whole ingest without fetch is about **21 min**, well under 1 h. |
| 8 | Idempotent | Concepts rerun: inserted, updated and deleted all 0. Rules unchanged (1,454). The `md5` of concept ids and paths is identical before and after. Tag rerun (run 44): **0 changed**, 12,010 unchanged, outdated changed 0. Manual tags survive and demote automatic primaries (`test_tags_are_signature_gated_and_manual_tags_survive`). |
| 9 | Retro | This file. |

## Tagging
**Golden labels after tagger v4:**

| Group | n | Tagged | Precision | Coverage |
|---|---|---|---|---|
| overall | 382 | 280 | 0.896 | 0.733 |
| study_material | 60 | 60 | 0.983 | 1.000 |
| case_scenario | 66 | 59 | 0.915 | 0.894 |
| mtp | 65 | 45 | 0.889 | 0.692 |
| rtp | 65 | 51 | 0.863 | 0.785 |
| suggested_answer | 66 | 51 | 0.863 | 0.773 |
| ibs_case_digest | 60 | 14 | 0.714 | 0.233 |
| method source | 60 | 60 | 0.983 | — |
| method citation | 62 | 62 | 0.887 | — |
| method lexical | 158 | 158 | 0.867 | — |
| unit level | 37 | 37 | 0.865 | — |

**Decision (owner, U5, 2026-12-05):** policy F.
- **Why the target was missed:** on the 322 decided non-study-material labels, lexical precision plateaus at 0.89–0.92 even at margins of 0.5 (coverage 0.40), and citation alone gives 0.887. Most of the gap is P6/IBS items. 36 of their 97 labels are thin P6 chapters, which the P1–P5 union index can never produce, so P6 lexical precision was 0.63.
- **Options offered:**

  | Option | Precision | Leftover |
  |---|---|---|
  | A: margin 0.10 everywhere | 0.813 | 1,443 |
  | **F (chosen): P6 citation-only** | 0.873 | 2,376 |
  | B: margin 0.30 | 0.904 | 4,705 |
  | E: citation-only | 0.887 | 7,575 |

- **As built:**
  - P1–P5 items accept lexical at margin 0.10.
  - P6 items never tag lexically; the best guess goes in the leftover reason (tagger v3).
  - P6 case scenarios never take a primary from their children (tagger v4). The audit found those right on 6 of 17, so the union stays as non-primary tags.

**Leftover queue (2,421):**

| By family | Count |
|---|---|
| mtp | 906 |
| ibs_case_digest | 603 |
| suggested_answer | 402 |
| rtp | 282 |
| case_scenario | 226 |
| study_material | 2 |

| By reason | Count |
|---|---|
| lexical margin below 0.10 | 1,461 |
| P6 lexical guess withheld | 827 |
| P6 case without its own citation | 133 |

**Error patterns, from the golden misses and the 98 confirmed audit errors:**
- **Chapter-scope confusions inside a paper:** P4 computation vs assessment chapters, P2 C13 vs C1, and P3 audit-report vs special-audit chapters.
- **GST definitional keys:** keys such as GST:2, 7, 9 and 22 sit in rules that are dominant for one chapter but are cited everywhere.
- **Case-scenario parents:** these show only the case context; the auditors flagged them as low-confidence.
- **P1–P5 case primaries:** when they come from a minority of children (< half), they were right on 18 of 27 in the audit, against 42/46 for majority winners. The 317 such cases are published. They are a candidate for the same treatment as P6 if B4's review agrees.

## Golden labels
- Lanes D1 and D2 (Sonnet) labelled 399 items against the guideline. 17 were left undecided.
- Integration ran a blind adjudication (label vs tagger, shuffled) on every disagreement, plus a Haiku cross-check of 80 labels. **23 labels were corrected.** Each corrected reason ends with `B3 blind adjudication: tagger/both` or `cross-check: …`.
- No label was changed to match the tagger without a blind verdict.
- The adjudicators' chapter reference cut contents at 40 headings, which hid some P1 units. The audit's reference (`chapters.md`) is uncapped.
- The guideline now says a unit is a full path under one of the item's chapters.

## Surprises
- **P6 cannot be tagged from P1–P5 text.** D1's thin P6 tree plus a union index produces confident wrong answers for integrated cases. Only citations carry P6.
- **1961-Act keys hide in the 2027 P4 text** (transition tables). Mining them produced 53 bogus rules (45 dominant) until they were excluded.
- **Inherited case tags as primaries** were right on 8 of 44. They are non-primary since tagger v2.
- **D6 body keys:** body keys made half the `amended` flags incidental. D6 now uses heading keys only.
- **Corrigendum phrasings:** "Answer 2(a)" and "Question No. 8,9 & 12 of Division-A" (which are MCQs).

## Contract changes during the stage
- **Paper roots:** a paper root node's ordinal is its paper number.
- **Tag status:** `tag_status = leftover` may carry non-primary tags (inherited, P6 union). Consumers must use `is_primary`, not tag presence.
- **Corrigendum targets:** a corrigendum's targets are question-level (Q2, not Q2/(a)).
- **Tagger versions:** 2 (inherited tags non-primary), 3 (P6 never lexical), 4 (P6 case union non-primary).

## Known gaps and inputs for B4
- **Leftover queue (2,421):** B4/F1 need one-click manual tagging, showing the reason and best guess. A local embedding model (design doc) is the next lever if the queue stays too big.
- **P1–P5 minority-winner case primaries** (317 published, about 0.67 in the audit): decide in B4 review.
- **Item-side key ambiguity:** in P5 items that mention both GST and Customs, a bare "rule 10" is keyed as GST (one remaining unsupported `amended` flag).
- **Unresolved links:** 8 update blocks (no chapter headings) and corrigendum doc 393 (its target is on the leftover queue).
- **P2:** built from the 2026-05 edition (D3). Rebuild and retag when the May 2027 edition appears. *Update 2026-12-08: not needed for May 2027. The applicability notice requires AFM's November 2024 edition (reprinted August 2025), which is what the stored files are. `2026-05` was the listing page's label.*
- **Carry-ins from B2, unchanged:** the ~3% study-material solution overrun, 3 MCQ option leaks and page-layer limits. The B2 contract requests (MTP compilation paper level, TYU/TYK labels) were not B3 work.
- **Housekeeping:** the B2 and B3 lane worktrees under `/Users/rva/Projects/ca-study-2-wt/` are merged and await the owner's OK to delete.
