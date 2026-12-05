# B3 — Concept tree and tagging: detailed stage plan

Status: **approved by the owner, 2026-12-05; built and closed 2026-12-05 (see the [B3 retro](B3-retro.md)).** Written from the [B2 retro](B2-retro.md) and an offline inventory (below). The owner decided D1–D6 on 2026-12-05. Spikes S1–S8 ran the same day; their results are in [Spike results](#spike-results-2026-12-05) and override the earlier text where they differ.

Inputs:
- [B2 retro](B2-retro.md): 12,010 published items with source pages, plus the known gaps
- [docs/2.0-plan.md](../2.0-plan.md): the concept rules, the tagging cascade and the data model
- the offline inventory of 2026-12-05 (below)

## Where the project stands

| Stage | Delivered | Evidence |
|---|---|---|
| B0 Bootstrap (2026-12-02) | `castudy` package, 15-table core schema (`0001_core`, which already has `concept`, `item_concept`, `citation_rule`, `corrigendum`, `item.outdated`), blob store, test sandbox, CI | [B0-retro](B0-retro.md) |
| B1 Acquisition (2026-12-02, MTPs 2026-12-04) | `caf2 fetch`, manifest, completeness report; 560 documents | [B1-retro](B1-retro.md) |
| B2 Extraction and verification (2026-12-04) | `caf2 extract`: page layer (native + OCR), 5 family extractors, shared checks, golden set (17 files), Haiku 10% audit; `caf2 preview`, `caf2 golden` | 12,085 items, 12,010 published, 75 attention. 18.8 min cold, 47 s warm. Idempotent with stable ids. CI green on `v2`. [B2-retro](B2-retro.md) |

## Goal
Two offline commands do the work:
- **`caf2 concepts`** builds the May 2027 edition's concept tree for each paper (paper → module → chapter → unit → topic), with page spans in the study material and section-wise weightages.
- **`caf2 tag`** gives every published item at least one chapter-level concept through the deterministic cascade:
  1. source structure
  2. citation dictionary
  3. BM25 lexical match, accepted only on agreement or a margin
  4. otherwise the item goes to the needs-attention leftover queue, for one-click manual tagging later (B4/F1)

Precision and coverage against golden labels are measured on every run.

Then:
- older questions get an outdated label where amended law makes them unsafe
- corrigenda and statutory/judicial updates are linked to concepts

No LLM produces a concept, a tag or a label in the pipeline.

## What the inventory established (2026-12-05)
- **Study material:** 184 documents, 10,681 pages. 138 are ok, 6 attention and 40 excluded (front matter, appendices, crosswords).

  | Paper | Edition | Documents | Pages |
  |---|---|---|---|
  | P1 | 2027-05 | 70 | 3,007 |
  | P2 | **2026-05** (the May 2027 edition is not yet published) | 17 | 901 |
  | P3 | 2027-05 | 24 | 1,387 |
  | P4 | 2027-05 | 37 | 2,709 |
  | P5 | 2027-05 | 36 | 2,677 |
  | P6 | — | **0** | — |

  P6 (Integrated Business Solutions) has **no study material**. ICAI publishes none.
- **Bookmarks are not a usable tree.** Only 21 of 184 PDFs have an outline, and their entries are file names ("Chap-1 afm.pdf", "COVER PAGE IDTL") or repeated unit names. The tree must come from contents pages and/or heading detection (S1, S2).
- **What B2 already provides:**
  - Each study-material file's `source_item.part` gives module, chapter and unit (`M1/Ch3/U1`, `practice-questions-M1`, `M4/Ch11/illustrations`), but not their titles.
  - B2's study-material extractor already classifies heading lines by font size, bold and numbering (`classify`: `head`, numbered headings, sub-headings per paper). Those rules are the starting point for heading detection.
- **Chapter signals on the 12,010 published items:**
  - **study material (2,766):** all carry their chapter through `part`, so source structure covers them fully.
  - **RTP (1,200):** 264 carry a printed topic that names a chapter ("Security Valuation", "Digital Auditing and Assurance").
  - **MTP (3,552):** `part` is the series (S1/S2), not a chapter.
  - **booklets (2,347), QP/SA (1,381), IBS (764):** no structural chapter.
- **Citation density** (items whose text cites a section, Ind AS, AS, SA, SQC or rule): case_scenario 43%, IBS 47%, MTP 36%, RTP 29%, study material 49%, QP/SA 33%. Citations alone cannot carry the non-study-material items. The lexical step and its acceptance rule decide coverage.
- **Free evaluation labels:** study-material items (chapter known from `part`) and RTP items with a topic are silver labels for the lexical step. They are biased, because study-material text is the concept text itself. Golden labels for the other families must be built (contract 6).
- **Reference documents:**
  - section-wise weightage "Final" (27 pages) and "Skill wise weightage" (1 page)
  - syllabus files: P1–P4 and P6, with P5 in two parts (GST; Customs & FTP)
  - statutory updates: P4 Nov 2024 and Sep 2025; P5 Nov 2024 and Nov 2026
  - judicial updates: P4 Nov 2024 and Nov 2026
  - 17 applicability notices (which editions and amendments apply per attempt)
- **Corrigenda:** 8 MTP corrigenda. There are no study-material corrigenda for the current editions yet.

## Scope
**In:**
- **Concept trees:** P1–P5 from their editions. P2 uses the 2026-05 edition until 2027-05 appears (D3). P6 gets a thin tree from its syllabus, and its items are tagged to P1–P5 concepts (D1).
- **Tagging:** every published item; case scenarios and their children per D5.
- **Citation dictionary:** mined from the study material.
- **Weightages:** from the section-weightage document.
- **Outdated labelling:** only on deterministic evidence (D6).
- **Linking:** corrigenda and statutory/judicial updates to concepts.
- **Measurement:** metrics against golden labels.
- **Leftovers:** untagged items go on the needs-attention list.
- **Haiku audit:** a 10% sample of the automatic tags.

**Not in B3:**
- the study domain and the API (B4)
- the UI, including the manual-pick screen (F1)
- plans and schedules
- embeddings (a later option, only if the leftover queue stays large)
- any LLM tagging
- re-extraction work, except a fix that blocks tagging

## Contracts (frozen in L0, after the spikes)
1. **Concept tree (`castudy/concepts/models.py`, Pydantic, frozen):** `ConceptNode(edition, paper, kind module|chapter|unit|topic, path, title, ordinal, document sha256, page_start, page_end, children)`.
   - **Path:** built from the paper and printed numbering (`P1/M1/C3/U1/T2`), never from database ids.
   - **Stable identity:** upsert on (edition, path), so concept ids survive rebuilds (B4 marks and plans will point at them). Vanished concepts are reported, never deleted silently while tags or logs point at them.
   - **Titles** are normalised: NFKC, mojibake ("â€“") repaired, numbering stripped into `ordinal`.
2. **Tree builder:** a pure function `(edition documents, pages) -> ConceptTree` per paper. No database, network or clock, as for extractors. The sources (contents pages, headings, `part`) are chosen by S1/S2.
3. **Citation keys (`castudy/concepts/citations.py`):** one normaliser, shared by the miner and the tagger. It turns a reference into a typed key: `IT:194J`, `GST:16`, `CUS:28`, `INDAS:115`, `AS:19`, `SA:700`, `SQC:1`, `RULE:…`. The act is inferred from the paper and the context words.
   - `citation_rule(edition, pattern=key, concept)` holds keys that resolve to one chapter.
   - Ambiguous keys (cited in several chapters) are kept with their candidates and used only as tie-breakers.
4. **Tagger:** a pure function `(item, tree, rules, lexical index) -> list[Tag(concept, method source|citation|lexical, score, evidence)]`.
   - The cascade runs in order. The lexical step is accepted only when it agrees with source/citation or beats the runner-up by a margin set in S4.
   - **Chapter level is required;** unit and topic are best effort with their own acceptance (D2, decided).
   - An item may carry several tags, with one primary (D5).
   - `manual` tags are never overwritten.
5. **Metrics (`castudy/concepts/metrics.py`):** precision and coverage per family, method and level against the golden labels, plus the leftover count per family. Printed by `caf2 tag`, stored in the run's `ingest_run.report`, and compared with the previous run.
6. **Golden labels:**
   - **Committed:** `tests/golden_labels/<family>.json`, each entry being (document sha256, item path) → expected chapter path(s), plus an optional unit/topic path and a one-line reason. This holds ids and paths only, no item text; chapter titles stay out too, since the paths resolve them.
   - **Size:** about 400 items, stratified (≥ 50 per family, every paper), built at development time by checking each item's text against the chapter list.
   - **Use:** regression tests, like the B2 golden set, never weakened to make a change pass.
7. **Migration `0004_concepts`** (columns proposed, frozen in L0):
   - `concept`: `kind`, `source` (contents|heading|syllabus|manual), `weightage_low`/`weightage_high` if the weightage document gives ranges
   - `item_concept`: `primary`, `evidence` JSONB, `tagger_version`
   - `citation_rule`: `kind`, `paper`, `ambiguous` candidates
   - `corrigendum`: an optional `item_id` (corrigenda that touch one question)
   - `tests/test_schema.py` keeps models and migrations identical.
8. **CLI (offline):**
   - `caf2 concepts [--paper N] [--edition E] [--force]`
   - `caf2 tag [--family …] [--force]` (runs the cascade and prints the metrics)
   - `caf2 golden-labels check`
   - `caf2 attention` gains the leftover queue
   - `caf2 status` gains concepts per paper and kind, plus tag coverage per family and method
9. **Idempotency:** each item's tag signature is (tree version, rules version, tagger version, item text sha). A rerun changes 0 tags. A changed tree re-tags only its paper.

## Spikes (before approval; all offline, no ICAI traffic)
| # | Question | Method | Decides |
|---|---|---|---|
| S1 | Can headings give the unit/topic levels? | On 2 chapters per paper, list heading candidates from B2's `classify` rules (size, bold, numbering) and compare them with the renders. | Heading rules per paper; how deep the tree can go reliably. |
| S2 | Do the chapter files carry a contents page with titles and page numbers? | Find and parse the contents/"chapter overview" pages in 2 chapters per paper, and in the module initial pages (`part` = IP). | The tree source: contents page first, headings as the check, or the reverse. |
| S3 | How far do citations go? | Mine keys from P1 (Ind AS), P3 (SA/SQC), P4 (IT sections), P5 (GST/Customs sections) headings and text. Measure keys per chapter, the share that are unambiguous, and how many of 200 random non-study-material items resolve to one chapter. | The key types, the ambiguity rule and the expected citation coverage. |
| S4 | Lexical baseline | BM25 at chapter level (concept text = the chapter's page text). Top-1 accuracy and the top-1/top-2 margin on study-material items (labels free) and the 264 topic-tagged RTP items. Test the `rank-bm25` package against a small hand implementation. | The margin rule, the index granularity and the dependency. |
| S5 | Weightage document | Parse "Final" (27 pages): sections and ranges per paper, then map them to chapters. | The weightage contract (ranges vs points) and the mapping rule. |
| S6 | Outdated signal | Read the applicability notices and statutory updates. For 3 amended provisions, find the items that cite them and the attempts those items come from. | The exact evidence the D6 rule uses (which documents, how amended provisions are listed). |
| S7 | P6 | Read the P6 syllabus and the IBS digest's chapter references; check how P6 case studies cite P1–P5 topics. | The shape of the thin P6 tree and the rules for tagging P6 items to P1–P5 (D1). |
| S8 | Speed | Time the tree build for one paper and tagging for one family; extrapolate. | `--jobs`, and whether the lexical index needs caching. |

Raw spike evidence goes to `data/spikes/b3/` (ignored). Results update this plan before approval.

## Spike results (2026-12-05)
Raw evidence and scripts are in `data/spikes/b3/` (`s1.py`, `s34.py`, `s4b.py`, `s3b.py`, `text/`).

| # | Result | Decision |
|---|---|---|
| S2 | Every module's initial pages (`part` = `…IP`, 17 files) carry a **detailed contents** list: chapter, `Unit n:` and numbered topic lines with dotted leaders and a chapter-relative page label (`9.1 Taxation of Companies …… 9.3`). 102–304 such lines per file. The chapter "overview" pages are flowcharts without page numbers. | **Tree source: the contents lines.** Chapter and unit nodes also come from `source_item.part` and its title; the contents give unit and topic titles and page labels. |
| S1 | Each chapter file's printed labels (`1.2 DIRECT TAX LAWS`, `BASIC CONCEPTS 1.3`) give a page offset; all 128 chapter files have one. 1,878 of 1,904 numbered contents entries (98.6%) are found on the page their label points to, or the next page. | **Headings are the check, not the source.** A topic whose title is not found within ±2 pages of its label keeps the label's page and is reported. |
| S3 | Body mentions make most keys ambiguous (only 12 of 48 Ind AS keys have a dominant chapter: chapters cite each other). Keys mined from **contents titles** ("Unit 1: Ind AS 2", "Concept of supply [Section 7 of CGST Act]", "SA 220 …") are 92% unambiguous (359 of 391). Over all 9,244 published non-study-material items: 1,488 resolve to one chapter, 318 to several, 1,517 have keys that resolve nowhere, 5,921 have no key. **P4 trap:** the May 2027 P4 edition is written on the Income-tax Act, 2025 (renumbered; in force 1 April 2026); every non-study-material P4 item up to Nov 2026 uses the 1961 Act ("assessment year", `section 80C`, which the new material never mentions). | **Defining keys from contents and unit titles** become `citation_rule`. Body-mention keys with a dominant chapter (≥ 60% of mentions and twice the runner-up) are kept as **ambiguous/secondary** (tie-breakers only). **Income-tax section keys carry the Act** (`IT2025:393`, `IT1961:80C`); an item's Act comes from its attempt (< 2027-05 → 1961) or an explicit "Income-tax Act, 1961/2025". 1961 keys never resolve. |
| S4 | Chapter-level BM25 on whole chapters: top-1 0.84 (study material, own text subtracted). **Passage-level BM25** (2-page windows; chapter score = best passage; query = question + answer as a term set) on 600 study-material items with their own pages left out: top-1 0.92; precision **0.965 at a 0.10 relative margin with 90% coverage**, 0.98 at 0.20 (81%). The 159 RTP "topic" silver labels score only 0.80, but the misses are label errors: B2's RTP extractor carries the last printed topic onto the theory questions after it ("role of the CFO" labelled *Security Analysis*). | **Lexical = passage BM25, hand-written with an inverted index** (no `rank-bm25` dependency). One index per paper; P6 items use the union of P1–P5. The acceptance margin is calibrated on the golden labels at integration: the smallest margin that gives ≥ 0.95 chapter precision on them. **The RTP printed topic is a supporting signal only** (it may confirm a lexical result, it never tags alone). |
| S5 | The weightage document gives section ranges (P1 I–VIII, P2 I–VI, P3 I–V, P4 I–III with nested sub-ranges, P5 GST I–IV and Customs I–III) over groups of syllabus contents. The layout splits ranges across lines and columns, so a parser cannot map sections to chapters reliably. | **A committed table** `castudy/concepts/weightage_map.py`: paper → section → (low, high, chapter paths), numbers and paths only. A test checks every range against the document's normalised text when it is available locally, and that every chapter is in exactly one section. Chapters get `weightage_low/high` (their section's range) and `weightage` = their page-proportional share of the normalised section midpoints, so each paper sums to 100. |
| S6 | Applicability notices name the edition per attempt (May 2027: P1/P3–P5 September 2026, P2 November 2024). Statutory updates group amendments by study-material **chapter number** ("CHAPTER 2 … [Section 9(5) of the CGST Act]"), so their chapter and section keys are deterministic. The P4 edition declares the 1961 Act **repealed** (section 536 of the 2025 Act). Judicial updates are case law, not amendments. | **D6 evidence**: (a) `amended`: the item cites a key that a statutory update for a later attempt lists in an amendment block; (b) `repealed_act`: a P4 (or P6) item from an attempt before 2027-05 that cites an Income-tax Act section or the 1961 Act. Attempt = `source_item.attempt`, else the booklet's edition; IBS digests use their editions from the May 2027 notice (July 2024, July 2025). Study-material items are never flagged. The reason code is stored, so (b) can be switched off without touching (a). |
| S7 | The P6 syllabus lists seven subjects: P1–P5, plus Corporate and Economic Laws and Strategic Cost & Performance Management (SPOM, not acquired), with Strategic Management in the paper's title. P6 case children average ~250 characters, their cases ~10,000. | **Thin P6 tree**: `P6/C1` Corporate and Economic Laws, `P6/C2` Strategic Cost & Performance Management, `P6/C3` Strategic Management (source `syllabus`, no pages). P6 and IBS items run the cascade against P1–P5. P6 nodes get tags only from explicit statute names (Companies Act, FEMA, SEBI, IBC → `P6/C1`, never primary) or manually. Children inherit their case's tags when they have none of their own (D5). |
| S8 | The spike's brute-force passage BM25 takes ~25 ms per item against one paper's ~2,000 passages; contents parsing for all papers takes seconds. | An inverted index makes tagging all 12,010 items a few minutes at most in one process, so no `--jobs` and no index cache on disk. Measured at integration. |

**Changes to the plan that follow from the spikes:**
- **Paths** include the module where the paper has modules: `P1/M1/C3/U1/T2`, `P2/C5/T3` (P2 has none), `P5/M4/C1` (Customs restarts chapter numbers). The **topic** level is the shallowest numbered contents level inside a chapter or unit; deeper numbered entries are folded into their topic's text, not made nodes.
- **Lane A is one lane, not six:** S2 found one contents format across papers. Per-paper quirks live in `castudy/concepts/papers.py`; each paper still gets its own golden tree.
- **Source structure** covers study-material items through `part`, and practice-question items through their `meta.group` heading (for example "INDIAN ACCOUNTING STANDARD 40 …" resolves to the unit through its title key). RTP files are not chapter-wise, so the design doc's `rtp-…-chN` source rule does not apply.
- **Lane B also mines the statutory updates** (`castudy/concepts/updates.py`: paper, attempt, chapter, keys per amendment block) for linking and the D6 rule.
- **Lane D is split** into two Sonnet agents (families by halves), because 400 items do not fit one context.

**As frozen in L0** (the code is the contract: `castudy/concepts/models.py`, `citations.py`, `store.py`, `run.py`, and the lane stubs `tree.py`, `mine.py`, `weightage.py`, `updates.py`, `tagger.py`):
- Trees have a `paper` root node (`P1`), so marking a paper can cascade in B4. Every tree's `edition` is the exam edition `2027-05`, P2 included (its files are the 2026-05 edition): ids then survive the P2 rebuild (D3).
- `path_from_part` is the one rule from a file's `part` to its chapter/unit path; lanes A and D both use it.
- The tagger is a class, built once per run: `Tagger(trees, rules, files, file_map, margin).tag_all(items)`, with `fingerprint(paper)` feeding the item signatures.
- Migration `0004` also adds `item.tag_signature`, `item.tag_status` (`tagged`|`leftover`) and `item.tag_note`, so leftovers are queryable for the needs-attention list. `item_concept.is_primary` (not `primary`, a reserved word) has a partial unique index: one primary per item. `citation_rule.concept_id` is NULL for ambiguous keys, whose candidates are a JSONB list. `corrigendum` gains `kind` (corrigendum, statutory_update, judicial_update) and `item_id`.
- `caf2 concepts` has no `--force`: the upsert is idempotent and a rebuild is seconds.

## Lanes (after the contracts land, in parallel worktrees)
| Lane | Owns | Delivers |
|---|---|---|
| **L0 (integrator, first, serial)** | `castudy/concepts/{models,citations,metrics}.py`, migration `0004`, CLI skeleton, golden-label loader, a fixture tree | Contracts 1–9; a small hand-made fixture tree that B and C code against. |
| **A: concept trees** (one sub-lane per paper, P1–P5, plus the thin P6 syllabus tree, D1) | `castudy/concepts/papers/pN.py` and each paper's golden tree | The tree per paper. A golden tree (≥ 1 full chapter per paper, checked against the renders) is committed as paths, ordinals and page spans; titles stay local. |
| **B: citations + weightage** | `castudy/concepts/{mine,weightage}.py` | Citation rules mined per paper with ambiguity marked; weightages on chapters. |
| **C: tagging engine + metrics** | `castudy/concepts/{tagger,lexical}.py` | The cascade, the lexical index and the acceptance rules, coded against the fixture tree until A lands, plus the metrics report. |
| **D: golden labels** (data lane; starts when the chapter list is frozen) | `tests/golden_labels/` | About 400 stratified labels (contract 6). Each label is checked against the item text and the chapter list. Unsure items get a reason, not a guess. |

**Model allocation** (least privilege, per the global agent rules):
- **L0 and integration:** the main session.
- **Lanes A–C:** Sonnet, coding against the frozen contracts.
- **Lane D:** Sonnet, labelling against a written guideline.
- **Haiku:** spike data collection (contents-page inventories, citation counts), audits and fixture checks.
- **Opus:** no subagent is planned. Use it only if a lane hits a design problem the plan does not cover.

**Integration (integrator):**
1. Merge L0 → A → B → C → D, with full checks after each merge.
2. Full `caf2 concepts` and `caf2 tag`, timed.
3. Outdated labelling and corrigenda/update linking, serially after the merges.
4. **Haiku audit:** a seeded 10% sample of the automatic tags on non-study-material items. Each auditor sees the item text, the assigned chapter path and title, and the next two candidates, and judges per tag. The integrator resolves every disagreement: a fix, a new golden label, or an explained exception.
5. Record the leftover queue per family and fix the systematic causes.
6. Rerun to prove idempotency, stable concept ids and preserved manual tags.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner decision? |
|---|---|---|---|---|---|
| U1 | Tree source: contents pages or headings | Wrong or shallow tree | S1, S2 | Chapter level from `part` plus first-page titles; units/topics later | No |
| U2 | Heading rules differ per paper | A paper's tree fails | S1; one sub-lane per paper with a golden tree | That paper stays at chapter + unit level | No |
| U3 | Citation coverage and ambiguity | Low precision from shared sections | S3; ambiguous keys only break ties | Lexical carries more, with a stricter margin | No |
| U4 | Lexical precision on exam-style items (shorter and more applied than study material) | Wrong tags published | S4 margin rule; golden labels per family; Haiku audit | A stricter margin, so more go to the leftover queue | No |
| U5 | Leftover queue size | Too much manual tagging | Measured on every run | Unit-level abstention; a local embedding model later (design doc) | Only if it is large |
| U6 | P6 has no study material | No tree, or wrong tags for 764 IBS and 200 P6 items | D1: thin syllabus tree; P6 and IBS items tagged to P1–P5 concepts; S7 sets the details | P6 items stay on the leftover queue | Decided (D1, 2026-12-05) |
| U7 | P2 edition is 2026-05 | A tree to rebuild when 2027-05 arrives | D3: build from 2026-05 now; stable paths; re-tag on rebuild | Report vanished concepts | Decided (D3, 2026-12-05) |
| U8 | Outdated is hard to decide deterministically | False "outdated" labels, or none | D6: flag only on deterministic evidence; S6 fixes the evidence | Leave unflagged when evidence is missing | Decided (D6, 2026-12-05) |
| U9 | Golden labels need judgement | A biased evaluation | D4: a written guideline, a stratified sample, reasons on unsure labels, and a Haiku cross-check of a subset | A larger sample for a family where the cross-check disagrees | Decided (D4, 2026-12-05) |
| U10 | Concept ids across rebuilds | Broken B4 marks and plans | Upsert on (edition, path); a test proves ids survive a rebuild | Report vanished concepts | No |
| U11 | B2 gaps: study-material solutions running into theory (~3%), page-layer limits | Noisy lexical text | Tag on question text first and weight the answer text lower; study-material items are tagged by source anyway | — | No |

## Owner decisions
All six were decided by the owner on 2026-12-05.
- **D1, P6 tree: decided, option (a).** P6 and IBS items are tagged to P1–P5 concepts, because they are multidisciplinary. P6 also gets a thin tree from its syllabus (Strategic Management) for its own topics. S7 sets the details.
- **D2, tagging depth: decided.** Chapter is required. Unit/topic are added only when they pass their own acceptance rule.
- **D3, P2 edition: decided.** Build P2 from the 2026-05 edition now. Rebuild and re-tag when the May 2027 edition appears; ids are kept where paths are unchanged.
- **D4, golden labels: decided.** About 400 labels, built at development time against a written guideline (Sonnet), with a Haiku cross-check on a subset. No owner spot-check.
- **D5, several tags per item: decided.** Allow several tags with one primary (case scenarios and P6 span chapters). Children inherit their case's tags unless they get their own.
- **D6, outdated rule: decided.** Flag an item only on deterministic evidence: it cites a provision that a statutory update or applicability notice lists as amended after the item's attempt. Otherwise leave it unflagged. S6 fixes the exact evidence.

## Exit criteria
1. ruff, strict mypy and pytest are green, locally and in CI. Migration `0004` passes the model/migration parity test.
2. **Trees:** every in-scope paper has a tree. The golden trees (≥ 1 full chapter per paper) match exactly: paths, order and page spans. Every chapter file in scope maps to a chapter node, with 0 unexplained.
3. **Tagging:** every published item has a chapter-level tag or is on the leftover queue with a reason. Precision and coverage against the golden labels are reported per family and method. Targets are set after S4: proposed chapter-level precision ≥ 0.95 for automatic tags. The leftover queue size is recorded per family.
4. **Audit:** the Haiku 10% sample of automatic tags is done, and every disagreement is resolved.
5. **Weightage:** chapters carry the weightages from the section-weightage document, and the sum per paper reconciles with it.
6. **Outdated and links:** the D6 rule is applied, with counts recorded and a sample checked. Corrigenda and updates are linked.
7. **Speed:** a full `caf2 concepts` + `caf2 tag` is timed, and the whole ingest (fetch excluded) stays under 1 hour.
8. **Idempotent:** a rerun changes 0 tags and 0 concepts, concept ids are stable, and manual tags are preserved.
9. The B3 retro is written.

## Carry-ins from B2
- **Known gaps:** the ~3% study-material solution overrun; 3 published MCQs with option leaks (two QP/SA, one MTP); page-layer limits (fractions, footnotes, table headers). None blocks tagging; the retro lists them.
- **Contract requests:** a paper level for model test paper compilations (2 units on attention, untagged until itemised); a TYU prefix and section-qualified TYK labels. Not B3 work unless the owner moves them in.
- **Audit tooling:** reuse `scripts/b2_audit.py`'s seeded sampling pattern, keep the audited set on re-sampling, and raise the packet's 4-page cap.
- **Housekeeping:** the B2 lane worktrees under `/Users/rva/Projects/ca-study-2-wt/` are merged and await the owner's OK to delete.

## Rough size (an estimate, to be replaced by S8)
- L0: half a day.
- Lanes A–D in parallel: about a day.
- Integration, audit and leftover triage: half a day to a day.
