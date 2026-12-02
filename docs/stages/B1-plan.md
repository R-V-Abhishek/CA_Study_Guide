# B1 — Acquisition: detailed stage plan

Status: **approved and built** (2026-12-02); see [B1-retro](B1-retro.md). Owner answers so far: MTPs follow [docs/owner/mtp-access.md](../owner/mtp-access.md) (U1). Agents never handle credentials, so the owner saves the listing page, downloads the files, or runs `fetch-auth` themselves. The public `v2` branch is accepted (U6).
Raw spike evidence (ignored by git, local only) is in `data/spikes/b1/`: `html/` holds the listing pages, `cdn-headers/` the CDN responses, and there are helper parsers and a request log.
Inputs:
- [B0 retro](B0-retro.md)
- three spikes on 2026-12-02 against the live ICAI sites (~75 polite HTML requests; 3 PDF downloads)
- a read of v1's `caf_l1`

## Goal
One owner-triggered command, `caf2 fetch`, that does four things:
1. Discovers every CA Final publication ICAI lists publicly.
2. Records each one in the manifest (`source_item`) with complete, trustworthy metadata.
3. Downloads the in-scope files into the blob store, incrementally.
4. Prints a **completeness report** of what we have, what's missing and what isn't published yet.

## What the spikes established (facts)
- **No browser needed.** Every listing is server-rendered HTML on two hosts: `boslive.icai.org` (PHP) and `www.icai.org/post/...`. Playwright is dropped.
- **PDFs** are absolute `https://resource.cdn.icai.org/<uploadId><slug>.pdf` URLs, served by S3/CloudFront:
  - no bot challenge, no UA filtering
  - `ETag` and `Last-Modified` are sent, and conditional GET returns **304**, so re-checks are nearly free
  - a few names contain spaces and must be percent-encoded exactly once
- **Filenames and slugs are not reliable metadata.** For example, `rtp-nov2026-ch1` is Paper 1, not chapter 1, and `sm-final-p5-may-aug-2025` holds the May/Nov 2026 edition. Metadata comes from the **link text, its table row and the nearest preceding headings or breadcrumb**. The filename is a last resort.
- **Pages hide stale links in HTML comments** (`<!------ … -------->`), so we parse with a real HTML parser and never with regex over raw HTML. The same PDF also appears on several pages, so links are deduped by URL.
- **Not yet published:** no May 2027 RTP, question paper or suggested answers. P2's May 2027 study material isn't out either; its latest edition is "May 2026 onwards".
- **Current Final MTP papers are not public.** Announcements (e.g. id=602, `93707…mtp-nov2026.pdf`) only give schedules and point to bosmtp registration, and the linked post returns 404. The BoS page says MTP Q/A papers come via the **BoS app or Knowledge Portal login**. v1's inventory had only MTP announcement PDFs too.
- **Expected volume (English, current scheme):**

  | Category | Files |
  |---|---|
  | Study material, edition applicable to May 2027 (P1 70, P3 25, P4 37, P5 36; P2 latest edition; P6 IBS digest) | ~180 |
  | RTP | ~50 |
  | Question papers | 42 |
  | Suggested answers | ~50 |
  | Case scenarios | ~12 |
  | Updates and corrigenda | ~30 |
  | Small categories | ~15 |
  | **Total** | **~380** |

  At ≥3 s per CDN request, a full first backfill takes about 20–25 minutes. Later runs fetch only new or changed files.
- **The v1 GitHub repo is public.** 2.0 lives on its `v2` branch, so no PDFs, downloaded data or full ICAI pages may be committed. Test fixtures are **trimmed HTML excerpts** (just the link tables and headings).

## Scope
**In scope:**

| Category id | Source | Download? |
|---|---|---|
| `study_material` | BoS language → year → `post/sm-final-paperN` → edition page (modules, chapters, units, practice questions) | the edition applicable to **May 2027** per paper; otherwise the latest |
| `sm_corrigendum`, `statutory_update`, `judicial_update` | SM paper index sub-bullets; amendments page `&c=final` | for the downloaded editions and current-scheme attempts |
| `rtp` | `education_content_rtp.php?c=Final` → `rtp_list.php?…content_year=<label>` | all English labels (May 2024 onward) |
| `question_paper` | `post/question-papers-final-course` | all (7 attempts) |
| `suggested_answer` | `post/suggested-answer-final-course` → `post/sugg-ans-final-<attempt>` | all English attempts |
| `case_scenario` | `post/csb-final-course` → `post/bos-csb-final-<edition>` | all |
| `ibs_case_digest` | `post/19442` | all |
| `model_test_paper` | `education_content_modelTestPapers.php?c=Final` | all (2) |
| `mtp` | listing page the owner saved after signing in (`data/inbox/pages/`) → links parsed offline | yes if the links are on the public CDN; otherwise owner download → `caf2 import` |
| `applicability_notice` | Final-relevant `announcement_details.php?id=N` (title match: study material applicability, pronouncements, MTP announcements), PDF from the iframe | yes |
| `section_weightage`, `syllabus` | `education_content_sectionwise.php`, `post/syllabus-nset-final` | yes |

**Recorded but not downloaded** (`status = 'skipped'` with a reason, so the report stays honest):
- Hindi items
- older study-material editions (archives)
- pre-2024 old-scheme material

**Non-goals:**
- any login-gated content
- video lectures
- extracting PDF content (that's B2, except reading the page count and validating each file is a PDF)
- scheduled or automatic runs

## Contracts (frozen before lanes start)
1. **`DiscoveredLink`** (Pydantic). This is what every parser returns, and parsers are **pure functions `(url, html) -> ParseResult`** with no network access:
   - `url`: absolute, normalised; spaces percent-encoded once
   - `category`: from the vocabulary above
   - `title`: link text
   - `context`: the heading path from the page to the row
   - `paper`: 1–6 or none
   - `group_no`: 1, 2 or none
   - `attempt`: `YYYY-MM` or none
   - `edition`: `YYYY-MM`, the first attempt the edition applies to
   - `language`: `en` or `hi`
   - `role`: `question` | `answer` | `combined` | `corrigendum` | `notice` | `reference`
   - `part`: e.g. `M1/Ch3/U1`, or `practice-questions-M1`
   - `upload_id`: integer prefix of the CDN name, used for ordering

   `ParseResult` also carries `follow: list[str]`, the next listing pages to fetch.
2. **Migration `0002_acquisition`** adds to `source_item`:
   - `language`, `group_no`, `role`, `part`, `context` (JSONB), `upload_id`
   - `etag`, `last_modified`, `byte_size`, `checked_at`, `skip_reason`
   - a CHECK on the `category` vocabulary and on `language`/`role`
   - `listing_page`: listing URL → content hash and last-seen time, so unchanged listings can be skipped and changes diffed
3. **One `PoliteClient`** for all ICAI traffic:
   - one shared clock: ≥5 s between HTML requests and ≥3 s between CDN requests, never concurrent
   - honest UA `castudy/<version> (personal study tool)`
   - retries with backoff on 5xx and timeouts
   - CDN requests are conditional GETs using the stored ETag

   Tests inject a fake transport (`httpx.MockTransport`), so nothing touches the network.
4. **CLI:**
   - `caf2 fetch [--discover-only] [--category …] [--limit N] [--recheck] [--saved-page FILE…]` (`--recheck` added after the stage) — the only command an agent uses that touches the network. `--saved-page` parses pages the owner saved after signing in (MTP listings) as extra discovery input; the links are then downloaded only from public hosts (`resource.cdn.icai.org`).
   - `caf2 status` — the completeness report, from the database only
   - `caf2 import [--inbox data/inbox]` — ingests PDFs the owner downloaded after signing in (MTPs). Paper, series, attempt and role are inferred deterministically from the first page's text, with flags (`--paper/--series/--attempt/--role`) to override. A file that can't be resolved stays in the inbox and is listed; nothing is guessed. Imported files are moved to `data/inbox/done/` after their hash is stored.

## Lanes (after the contracts land, in parallel worktrees)
| Lane | Owns | Delivers |
|---|---|---|
| **L0 (me, first, serial)** | `castudy/acquire/{models,client}.py`, migration `0002`, trimmed fixtures in `tests/fixtures/icai/` | contracts 1–3 + fixture set |
| **A: icai.org parsers** | `castudy/acquire/parsers/icai_post.py`, its tests | study-material paper index, edition pages and archives (corrigenda and update sub-bullets included), question papers, suggested answers, case scenarios, IBS digest, syllabus |
| **B: boslive parsers** | `castudy/acquire/parsers/boslive.py`, its tests | SM language → year navigation, RTP index and lists, amendments, announcements (title filter plus iframe PDF), model test papers, section-wise weightage; the MTP saved-page parser if the owner's sample is available (else it follows in integration) |
| **C: fetch engine** | `castudy/acquire/{crawl,download,report,importer}.py`, CLI wiring, its tests | crawl frontier with dedupe; manifest upsert; scope rules → `skipped`; download → blob store → `document` (PyMuPDF page count, `%PDF` validation); conditional re-checks; `caf2 status` report; `caf2 import` |

Lane C codes against `DiscoveredLink` with synthetic inputs and doesn't wait for A or B.
**Integration (me):**
1. Merge the lanes in order A, B, C, with full checks after each merge.
2. Run a discovery-only pass against the live sites, then the real backfill.
3. Do the verification below.

## Completeness report (`caf2 status`)
- Rows are category × paper; columns are attempt or edition. Each cell shows `have / discovered`, plus `not yet published` where expected (e.g. 6 papers per attempt for QP/SA/RTP).
- It lists `failed` items with their errors and items **missing required metadata**. Those are never guessed: they are shown and fixed by improving the parser.
- It lists skipped counts by reason.
- The MTP row shows the imported files against the expected 6 papers × 2 series.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner decision? |
|---|---|---|---|---|---|
| U1 | Current Final MTPs are behind a BoS login; unknown whether the PDFs themselves are, or only the listing page | "Everything" isn't fully reachable automatically | Owner follows [mtp-access.md](../owner/mtp-access.md) Path A. Lane B adds a parser for the saved MTP listing page once a sample exists. Integration checks the link hosts | Path B (owner download → `caf2 import`). Path C: an owner-run `caf2 fetch-auth` that prompts for the cookie with hidden input, keeps it in memory only, and is never run by an agent; built only if A shows the PDFs are gated and the owner asks for it | Owner action: save the MTP page(s) when available. **Agents never take credentials or cookies** |
| U2 | Metadata ambiguity (misleading slugs, group-wise PDFs, mixed headings) | Wrong attempt/paper → wrong tagging later | Context-based parsing; fixture tests per page family; required-field rules per category; items with gaps are reported, not guessed | Owner-free fix: improve the parser and re-run (manifest upsert) | No |
| U3 | Which study-material edition applies to May 2027, per paper (P2 lags) | Studying the wrong edition | Use the "Applicable for May 2027 Exam Onwards" label; otherwise the latest edition, marked `edition_pending` in the report; announcement id=614 recorded as the source of truth | Re-run when ICAI publishes | No |
| U4 | Listing structure drifts later | Silent discovery gaps | Fixture tests; the report flags a listing that suddenly yields 0 links or loses >20% vs last time | Parser fix | No |
| U5 | Group-wise and combined PDFs (Group I/II RTP or SA) cover several papers | Paper attribution | Record `group_no` with `paper = null`; B2 splits by page ranges | — | No |
| U6 | Public repo | Leaking ICAI content | Trimmed fixtures only; `data/` and `*.pdf` ignored; diff review before each push | — | Owner accepted public `v2` (2026-12-02) |
| U7 | Backfill duration | The <1 h target | ~380 files × ≥3 s ≈ 20–25 min, measured during integration | Lower concurrency is already the minimum; accept it | No |

## Exit criteria
1. All checks green (ruff, strict mypy, pytest) locally and in CI. Parser tests cover every page family in the fixtures, including comment-hidden links being ignored and the misleading slugs above.
2. **Live run:**
   - `caf2 fetch` completes unattended; duration and request counts are recorded.
   - Every downloaded file's SHA-256 is in the blob store and readable.
   - Every `document` has a page count >0.
3. **Idempotent:** a second `caf2 fetch` downloads 0 files (all 304 or unchanged) and changes 0 manifest rows.
4. **Independent cross-check:**
   - A Haiku agent, given no crawler output, hand-compiles the public Final file list for **Paper 4**: every category, current scheme.
   - It also spot-checks the metadata (attempt, paper, role) of 30 random manifest rows against the live pages.
   - Every disagreement is resolved: a parser fix, or an explained exception.
5. MTP: either the saved-page links were downloaded and verified, or the report shows "awaiting owner MTP page/files" with a pointer to `docs/owner/mtp-access.md`.
6. `caf2 status` shows no unexplained gaps. Each missing cell is "not yet published", "skipped: <reason>" or "owner import (MTP)".
7. The B1 retro is written: numbers, surprises and inputs for B2.
