# B3 golden labels: labelling guideline

Golden labels are the yardstick for the tagging cascade (B3 plan, contract 6, decision D4). They are built at development time by checking each sampled item's text against the chapter list. They are regression fixtures: never weaken or delete one to make a change pass.

## Inputs (local, under `data/labels/b3/`, never committed)
- `chapters.md`: every chapter path with its title (from `scripts/b3_label_sample.py`).
- `packet-<family>.md`: the seeded stratified sample (seed 2026, leaf items only), with the `document` and `item` to copy into the label.

## Output (committed): `tests/golden_labels/<family>.json`
```json
{
  "family": "rtp",
  "guideline": "docs/stages/B3-labelling.md",
  "labels": [
    {"document": "<sha256 from the packet>", "item": "<item from the packet>",
     "chapters": ["P3/M1/C7"], "unit": null, "reason": "auditor's report modification, SA 705"}
  ]
}
```
- **Paths and ids only.** No item text, no chapter titles. The `reason` is a short paraphrase in your own words (≤ 12 words), never a quotation.
- One entry per packet item, in packet order.

## Rules
1. **Label the chapter that teaches what the item tests.** Read the question first, then the answer. Ask what a student must have studied to answer it.
2. **Stay inside the item's paper** (P1–P5). A P2 item gets a P2 chapter even if it mentions tax.
3. **P6 items and IBS digest items:** pick the P1–P5 chapter(s) the item tests (decision D1). Use `P6/C1` (Corporate and Economic Laws), `P6/C2` (SCPM) or `P6/C3` (Strategic Management) only when the item tests that subject and no P1–P5 chapter fits.
4. **Several chapters:** list every chapter the item substantially needs, the main one first. Most items have one. Do not add a chapter for a passing mention.
5. **Case-scenario children:** label the child's own question. Use the case context only to understand it.
6. **Unit:** for P1 chapters split into units (one Ind AS per unit), add `unit` when the item clearly tests one standard. Otherwise `null`. The unit is a full path (`P1/M1/C3/U2`, never `U2`) and lies under one of the `chapters`, listed first; `golden-labels check` rejects an unknown path or a unit outside the chapters.
7. **P4 items from attempts before May 2027** are written under the Income-tax Act, 1961. Label them with the May 2027 chapter that covers the same subject (for example, capital gains → the Capital Gains chapter), ignoring section numbers, because the new Act renumbered them.
8. **Undecided:** if you cannot decide between chapters after reading the answer, or the item is too fragmentary, set `"chapters": []` with a reason ("unsure: C3 or C5, valuation of both"). Undecided labels are excluded from metrics. Never guess.
9. **Do not use the tagger, the database tags or BM25 output.** Labels must be independent of the system they measure.

## Cross-check (D4)
A Haiku auditor re-labels a seeded subset of about 80 items from the same packets without seeing the labels. The integrator resolves every disagreement by reading the item. A label is corrected only when the item's text shows it is wrong, and the correction is noted in the stage retro.
