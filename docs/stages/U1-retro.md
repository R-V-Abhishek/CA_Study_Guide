# U1 Minimal UI: retro (2026-12-24)

U1 is merged to `v2`. It isn't released to caf-home. The plan and owner decisions are in [U1-plan](U1-plan.md).

## Delivered
- **API 1.7.0:** mark and undo planned entries in one request, so a chapter tick logs only that day's topics.
- **Look:** Instrument Sans, white ground (dark theme too), green for actions and progress only, two columns across the laptop's width, five navigation entries.
- **Today:** a week strip, one next chapter, one row per remaining chapter, revisions due.
- **Chapter page:** topics on the left; Read (two ICAI pages side by side), Summary, Questions and Notes on the right.
- **Practice, timed papers, Progress, calendar, Settings and content problems** on the same layout.

## After the owner's first look (2026-12-24)
- **Summaries were still cluttered.** The first pass left their page almost unchanged. A sheet now shows one section at a time, with the section list at the left and exam notes, common mistakes and memory aids at the right. The boxes, repeated page links and internal text are gone, formula symbols are drawn instead of shown as code, and "Flag" appears on hover. Printing still gives the whole sheet.
- **The exam analysis seemed to be missing.** It was only linked from Progress, under names like "Slot map". It now has its own header entry, **Exam patterns**, opens on marks by chapter, and uses plain names. Each chapter page says how often it was asked.
- Navigation therefore has five entries, not the four in the plan.
- The per-cell source link, part letters and "Min to max" column were removed: the question page shows its source page and parts, and the cells show every exam's marks.
- Only Paper 1 (FR) has summaries. The other papers need a drafting wave (R1's process).

## Exit criteria
| # | Result |
|---|---|
| 1 Checks | Pass: ruff, mypy, 758 pytest, 197 Vitest, 138 Playwright tests each in Chromium and WebKit; 119.2 KB initial JS (limit 250). Skipped: the opt-in screenshot test and one pytest |
| 2 Chapter tick | Pass: `tests/api/test_entry_marks.py`, `u1-today.spec.ts` |
| 3 Nothing lost | Pass: inventory in the plan |
| 4 Today fits | Pass on a copy of the real plan (9 chapters, was 3,381 px): no scroll at 1440 x 820 and 1280 x 800 |
| 5 Practice is short | Pass: "Show earlier attempts" is about 690 px down (Mocks was 19,512 px tall) |
| 6 No internal wording | Pass: browser test on Today, Study and Practice |
| 7 Accessible | Pass: axe in both themes, keyboard specs, no sideways scroll at 375 px |
| 8 Look | Pass: approved by the owner on 2026-12-24, after the changes below the delivery list |
| 9 No side effects | Tests used disposable databases and the previews a copy. The dev database was only read; row counts were not compared before and after |
| 10 Docs | Done |

## What went well
- Working on a copy of the real plan showed faults that fixtures hide, such as Today being 23 px too tall at 1280 x 800.
- Checking what a tick really does (U1) before building avoided logging 18 topics for 1.

## What to change
- Commit each lane as it passes. The screens were built together and committed at the end, so the history has one large UI commit.
- Colour transitions on buttons made axe fail now and then, because it read a half-changed colour after a theme switch. Buttons now animate only their border.
- Compare old and new actions by script before restyling, not after.

## Left open
- A caf-home release by the upgrade runbook, on the owner's word.
- Summaries for Papers 2 to 6. AFM is next, on hold by the owner's decision (2026-12-24).
