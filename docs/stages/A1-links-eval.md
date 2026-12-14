# A1 lane B: exam links evaluation (exit criterion 4)

Metrics only; no ICAI text. Labels (item ids, score, label) are in `data/spikes/A1/b_labels.json` (git-ignored).

## Method
- Code: `castudy/analysis/links.py`, method `shingle5-v1`: lower-cased words, numbers masked to `#`, 5-word shingles, Jaccard, same paper only.
- Exam items: published leaves of the suggested-answer files with at least 120 characters of question text. Candidates: published leaves (same length rule) of RTP, MTP, study material, case scenario and IBS digest files, plus leaves of *later* exam attempts.
- An inverted shingle index (stock shingles in more than 300 exam items skipped, exact Jaccard for pairs sharing 2 or more shingles) makes a full rebuild of all six papers take under 1 s on the dev database.
- Kinds: score >= 0.3 is `asked_in_exam` (practice item) or `repeat_of` (later exam item); 0.15 <= score < 0.3 is `similar`.
- Badge hygiene: all strong links are kept (one question can recur in several exams); a weak link is kept only as the single best match and only when the item has no strong link.

## Fresh labelled set
60 pairs, sampled at random (seed 77) from this lane's own scores, 15 per band, shuffled and labelled blind to the score by reading both question texts in the dev database. Labels: repeat (same question, possibly with new names, numbers or years), similar (same topic or template, different question), different.

| Score band | n | Repeat | Similar | Different |
|---|---|---|---|---|
| >= 0.5 | 15 | 15 | 0 | 0 |
| 0.3-0.5 | 15 | 15 | 0 | 0 |
| 0.15-0.3 | 15 | 11 | 4 | 0 |
| 0.08-0.15 | 15 | 5 | 6 | 4 |

| Threshold | Pairs | Precision (repeat) | Precision (repeat or similar) | In-sample recall of repeats |
|---|---|---|---|---|
| >= 0.5 | 15 | 1.00 | 1.00 | 0.33 |
| >= 0.3 | 30 | **1.00** | 1.00 | 0.65 |
| >= 0.25 | 34 | 0.94 | 1.00 | 0.70 |
| >= 0.2 | 39 | 0.90 | 1.00 | 0.76 |
| >= 0.15 | 45 | 0.91 | 1.00 | 0.89 |

Recall is in-sample (of the 46 pairs labelled repeat in this stratified sample), not a population recall.

## Threshold
`asked_in_exam` / `repeat_of` stays at **0.3**: precision 1.00 on 30 pairs (the 95% lower bound is about 0.89, so the 0.9 bar rests on a small sample), and it matches the S3 spike (also 1.00). Lowering it to 0.15 would give 0.91, only just over the bar, and would call 4 merely similar pairs "asked in exam"; they stay `similar` (0.15-0.3 is 100% repeat-or-similar). Below 0.15, 4 of 15 pairs are different, so nothing below 0.15 is stored.

## Real data (dev database, rolled back; `rebuild_links` for papers 1-6, 0.8 s)
| Paper | asked_in_exam | repeat_of | similar |
|---|---|---|---|
| 1 | 46 | 1 | 43 |
| 2 | 45 | 1 | 13 |
| 3 | 147 | 0 | 7 |
| 4 | 52 | 0 | 23 |
| 5 | 37 | 0 | 9 |
| 6 | 34 | 0 | 8 |

The sampling run used a 0.08 floor only to build the labelled set; the shipped floor is 0.15.
