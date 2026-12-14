# Drafting and verifying a revision sheet (R1, development time only)

No ICAI text in this file. Sheets live in `data/sheets/` and the DB, never in git.
Contracts: [R1 plan](../stages/R1-plan.md) (contract 2 format, contract 3 checks, contract 4 process).

## Setup per unit
1. `uv run caf2 sheets brief <unit path>` writes `data/sheets/briefs/<slug>/{brief.json,pages.txt}`.
2. `uv run caf2 sheets render <unit path> --pages A-B` makes page PNGs on demand
   (`CASTUDY_BLOB_ROOT` must point at the blob store).
3. The draft goes to `data/sheets/P<paper>/<slug>.json`; the verdicts to `.../<slug>.verdicts.json`.

## Drafter (Sonnet) rules
- Output one JSON file in `format_version` 1 (`docs/sheets/sheet.schema.json`).
- Sections follow the unit's own topic order; every topic with exam marks is covered, a topic left out goes in `omitted` with a reason.
- Budget: about 300 characters per source page, minimum 2 and maximum 10 A4 pages; a block is at most 600 characters.
- Condense and restate, never paste: no run of 25 words copied from a page.
- Every figure and reference in a block must be on a page that block cites. Pages with tables, formulas and journal entries: view the render, never trust page text.
- Add `hook` blocks from the brief's exam history (`exam_item_ids`), `pitfall` blocks from the examiner's comments (`comment_ids`), and `memory_aid` blocks (mnemonic or analogy) that encode a cited block.
- Use `printed` when the study material disagrees with the standard form.
- Run `uv run caf2 sheets check <file>` until it passes.

## Verifier (fresh Sonnet, never sees the drafter's reasoning)
- Reads each block beside its cited pages and gives one verdict: `ok`, `wrong`, `unsupported`, `incomplete`, `printed_error`, `computed_ok`.
- Must view the render for every `formula`, `table`, `example` and `entries` block.
- Writes `{"verifier": "<model>", "blocks": {"<section>.<block>": {"verdict": "...", "note": "..."}}}`.
- A non-ok block goes back to the drafter and is verified again.

## Integrator golden check (Claude)
At least 10% of blocks, plus every `printed`, `formula` and `example` block, checked against renders. Result `{"golden": {"checked": n, "failures": 0}}` is added to the verdicts file.

## Load
`uv run caf2 sheets load <draft> --verdicts <verdicts>`; the sheet is published only when K1-K7 pass, every block is ok, and the golden check has 0 failures.
