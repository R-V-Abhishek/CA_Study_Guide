# B1 — Acquisition: retro (2026-12-02)

## Delivered
- `castudy.acquire`:
  - `models`: the frozen `DiscoveredLink`/`ParseResult` contract plus shared text helpers (`attempts_in`, `paper_in`, `group_in`, `normalise_url`)
  - `client`: `PoliteClient`
  - `parsers/icai_post` (lane A) and `parsers/boslive` (lane B)
  - `crawl`, `scope`, `download`, `report`, `importer` (lane C)
- Migration `0002_acquisition`: B1 columns and CHECKs on `source_item`, plus the `listing_page` table.
- CLI: `caf2 fetch [--discover-only] [--category] [--limit] [--saved-page]`, `caf2 status [--json]`, `caf2 import`.
- 50 trimmed fixtures in `tests/fixtures/icai/`, made with `scripts/trim_icai_fixture.py`. There are no full ICAI pages in the repo.
- Build: L0 contracts were done serially, then three lanes ran in parallel worktrees and were merged A → B → C with full checks after each merge. There were no merge conflicts.

## Exit criteria — evidence
| # | Criterion | Result |
|---|---|---|
| 1 | ruff, strict mypy, pytest | Clean; **178 passed**. Every page family has fixture tests, including comment-hidden links and the misleading slugs (`rtp-…-ch1` → Paper 1, `ju-may2026` → 2026-11, `ip-m3` → M2/IP). CI runs on push to `v2`. |
| 2 | Live run | `caf2 fetch` finished unattended in **25.5 min** (1531 s). It made 456 requests: 76 HTML, 380 CDN, 0 retries, 0 failures. 384 files were downloaded (594 MiB, 21,140 pages). All 384 blobs re-read: SHA-256 matches, the PyMuPDF page count matches `document.page_count`, and every count is >0 (pages per file: min 1, max 702, mean 55). |
| 3 | Idempotent | The second full `caf2 fetch` downloaded **0** files: **384 × 304**, 0 bytes, 0 rows inserted, 0 changed, no new documents. After the late parser fix, a discovery pass changed 10 rows (the fix itself) and the next pass changed **0**. |
| 4 | Independent cross-check | **Paper 4 hand list** (Haiku, no crawler output, 24 requests): 81 vs 81. 79 matched exactly with no category or attempt disagreement, and the 4 differences are all explained (below). **Spot-check of 30 random rows** (Haiku, seeded sample, 15 pages): all 30 present outside comments, 29 agreed. The one disagreement was a real bug and is fixed with a regression test. |
| 5 | MTP | No owner-saved page or files yet. `caf2 status` shows "MTP 2027-05: 0/12 — awaiting owner MTP page/files — see docs/owner/mtp-access.md". |
| 6 | No unexplained gaps | `status`: 0 failed, 0 missing metadata. Skipped: 271 older edition (study material and its corrigenda), 1 Hindi. Every empty cell is "not yet published" (RTP/QP/SA May 2027; SA Nov 2026, whose results are not out). P2 shows `edition_pending`: its latest edition is May 2026, and the May 2027 edition is not published. The 2 listing alerts are explained (below). |
| 7 | Retro | This file. |

**Cross-check differences, all resolved:**
- RTP May 2025 "Addendum": the auditor listed it as possibly Paper 4. The PDF's first page says Paper 5, which matches the manifest. (Parser fix during integration: addenda attach to the paper row above them, like corrigenda.)
- `90008sm-final-p4-corrigendum`: it belongs to the May/Nov 2026 edition, so scope skips it as an older edition, as intended.
- `80554`/`80581` (Nov 2024 P4 statutory and judicial updates): they are only on the P4 archives page, which the auditor did not visit. They are current-scheme updates and in scope.
- Spot-check id 149: "Summary of Examiner's Comment" files (`…-ec-g1/g2`) were recorded as role `answer`. They are now role `reference`, part `examiner-comments` (fixture `sugg_jan2026`).

**Listing alerts:** announcement 307 is a text-only notice with no PDF. `sm-final-paper1-archives` links only an archived edition page, which by design is not followed. The 2 unrouted URLs are ICAI's privacy and terms footer pages.

## What the manifest holds (English, current scheme)
| Category | Downloaded | Skipped |
|---|---|---|
| study_material (P1 70, P2 17, P3 24, P4 37, P5 36) | 184 | 264 older edition |
| rtp | 57 | — |
| suggested_answer (incl. group-wise and examiner's comments) | 54 | — |
| question_paper | 42 | — |
| applicability_notice | 17 | — |
| case_scenario | 11 | — |
| syllabus | 7 | — |
| statutory/judicial updates | 4 + 2 | 1 Hindi |
| ibs_case_digest, model_test_paper, section_weightage | 2 each | — |
| sm_corrigendum | 0 | 7 (all for older editions) |
| **Total** | **384** | **272** |

The plan estimated ~380.

## Surprises
- **Lane interfaces held.** The three lanes coded against the L0 contracts and merged without conflicts. All later fixes were small and found by the live run or the auditors, not by integration breakage.
- **Shared-year dates.** "May/June, 2024" and "May/ September 2025" produced a wrong attempt (`2024-06`). Lane A had solved this locally; `attempts_in` now handles it for everyone.
- **Not every file is on the CDN.** Two important notices (study-material applicability and pronouncements) are served from `boslive.icai.org/assets/`. The client now allows that path, spaced like HTML requests.
- **Navigation pages tripped the U4 alert.** They yield follows but no files. Listing counts now include followed pages, and they are refreshed when only the parser changed.
- **A full re-check is slow** (~25 min): each 304 still waits out the 3 s CDN spacing. Follow-up done on 2026-12-03: `caf2 fetch` now downloads only new or failed URLs by default, and `--recheck` re-checks held files on demand. A routine run measured **6.3 min (377 s): 72 listing pages and 0 CDN requests**, with 0 rows changed. The revisions seen in B1 (corrigenda, addenda, updates) were new files with new upload ids, which discovery catches without re-checking. An in-place replacement at the same URL is caught only by `--recheck`, so run it now and then (e.g. before an exam).
- `tail` in a check pipeline masked a pytest failure once, and a commit with 2 failing tests slipped in. It was fixed in the next commit. Checks now capture the exit code before piping.

## Contract changes during integration
- `client.get_file` allows `boslive.icai.org/assets/*.pdf` (HTML spacing). `file_kind()` is new.
- `attempts_in` expands month runs that share a year.
- RTP role is `combined`; notices take the first attempt they name.
- `ListingPage.link_count` = files + followed pages.
- The run report lists unrouted URLs instead of only counting them.
- Migration `0002` itself did not change.
- After the stage (2026-12-04, MTPs):
  - `get_file` also allows boslive `/mock_test_paper/` (HTML spacing, robots.txt checked). These MTP PDFs are public by URL; the owner approved this after a one-file probe.
  - `parse_saved_mtp` reads saved `mock_test_paper_details.php` pages: the series and attempt come from the heading, the paper from the row, and question and answer files from the subscribe-form inputs. Corrigenda are links.
  - The MTP status now covers every attempt from May 2024 on, plus May 2027 (`mtp.attempts`, `mtp.lines`).

## Carry into B2
- Inputs: 384 documents in the blob store, each linked to a `source_item` with category, paper or group, attempt/edition, role and part. Group-wise RTP/SA files (`group_no`, `paper` NULL) need splitting by page range (U5).
- Examiner's-comment files are `suggested_answer` with role `reference`; extraction should skip them as questions.
- The SA "Content" files in group blocks are indexes, not answers. Check them in B2.
- Study-material chapters carry `part` (`M1/Ch3/U1`, `practice-questions-M1`, `M4/Ch11/illustrations`, …): the B3 concept tree can key on them.
- Corrigenda for the downloaded editions: none are published yet. Re-run `caf2 fetch` when ICAI posts them, and when P2's May 2027 edition and the May 2027 RTPs appear.
- MTPs: 176 files held (2026-12-04, run 7): May 2024 – Nov 2026, 14 series, 6 papers each, questions and answers (12/12 per attempt), plus 8 corrigenda. Every series, paper and date was cross-checked against each PDF's first page. May 2027 series are not out yet: save their details pages when ICAI releases them (docs/owner/mtp-access.md, Path A).
- Ignored local evidence: `data/runs/*.log`, and `data/spikes/b1/{live,crosscheck}/` (auditor hand list, spot-check result, saved pages).
