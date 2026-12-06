# B4 — Study domain and API: retro (2026-12-06)

## Delivered
- **FastAPI app** (`castudy/api`), all JSON under `/api`:
  - 41 operations across session, library, search, practice and mocks, notes, attention, study, ingest status and auth.
  - **Frozen contract:** the request and response models in `castudy/api/schemas.py` and the snapshot [docs/api/openapi.json](../api/openapi.json) (1.0.0). A test fails if the served schema drifts.
  - **Errors:** one `application/problem+json` shape with a machine `code`.
  - **Pagination:** opaque keyset cursors.
- **Auth** (`auth.py`), ported from v1 and trimmed:
  - Auth0 OIDC: authorization code plus PKCE, nonce, a single-use `login_transaction`, and RS256 ID-token validation through JWKS.
  - Sessions: opaque `castudy_session` cookies with an `X-CSRF-Token` header, an Origin check, a 24-hour idle expiry and pruning.
  - A verified email on the `CASTUDY_AUTH_ALLOWED_EMAILS` allowlist is required.
  - `validate_auth_configuration` refuses an incomplete or non-https production configuration at startup.
  - The dev sign-in works only outside production and only from loopback clients.
- **Library** (`castudy/library`):
  - The tree comes with weightage, item counts and per-pass leaf progress.
  - Documents and the item reader: text, tags with evidence, links, outdated reason, and the lazily rendered source page.
  - Search: `item.search`, a generated tsvector with a GIN index, plus `item_citation`, which `caf2 tag` fills using B3's `citation_keys`. Keys filter, words rank.
  - The attention queue serves extract problems, leftovers with their reason and best guess, and open flags. Manual tags go through B3's store rules.
- **Practice** (`castudy/practice`):
  - Next item by concept or document, with the modes `unattempted`, `weak` and `any`. Outdated items are hidden by default (O5).
  - MCQ auto-scoring and self-grades.
  - Timed mocks come from each paper's blueprint, `document.max_marks` and `document.choices`. Their composition is frozen per mock, and only the best `pick` of each choice group counts.
- **Study** (`castudy/study`):
  - Pure rules: cascade down, auto-complete up, pass order, and unmark with preview and confirmation.
  - The revision schedule compresses before the exam.
  - The planner orders by weightage share per page, works within capacity, and reports overload and unplaced passes.
  - Rollover keeps a flag on missed entries.
  - Weak areas: "partly" counts as 0.5 (O5).
  - Progress and vanished concepts.
- **v1 import** (`castudy/v1import`):
  - `scripts/v1_export.py`: standalone, one `READ ONLY` transaction, output mode 0600.
  - The S1 mapper, then the importer with an `import_record` ledger, the import report, an item-by-item verifier and a seeded 10% audit sample.
  - Command: `caf2 import-v1 FILE [--dry-run]`.
- **Migration `0005`:**
  - `item.search` and `item_citation`;
  - `account.email` and `account.settings`;
  - `auth_session` and `login_transaction`;
  - `plan_entry.planned_day` and `rolled_at`;
  - `mock_session.composition`, `max_marks` and `score`, plus one answer per item per mock;
  - `document.max_marks` and `choices`;
  - `import_record`.
- **CLI:**
  - `caf2 serve`: dev, `0.0.0.0:8000`.
  - `caf2 api-schema [--write]`.
  - `caf2 backfill --citations --blueprints`: fills B4 columns without re-extracting or re-tagging.
  - `caf2 import-v1`.
- **Build:**
  - L0 contracts came first, serially (`27f6827`).
  - Lanes D (auth), A (library and practice), B (study) and C (v1 import) then ran in parallel worktrees on Sonnet.
  - They were merged D → A → B → C, with ruff, mypy and pytest after every merge.

## Exit criteria — evidence
| # | Criterion | Result |
|---|---|---|
| 1 | ruff, strict mypy, pytest | Clean: **473 passed**, including model/migration parity for `0005`. CI green on `v2` (run 47633803879, 2026-12-06). |
| 2 | Contract | The snapshot test passes. **Route coverage 41/41** (`CASTUDY_ROUTE_COVERAGE=1 uv run pytest`). Every non-public route returns 401 `session_expired` without a session. Status and shape are covered in the API tests: 89 tests in `tests/api`. |
| 3 | Study rules | `tests/study` covers cascade down and auto-complete up across units and topics with partial counts, unmark with preview, confirm and mismatch, pass order, revision compression and the planner. `tests/api/test_study.py` covers plan draft, overload, rollover flags, manual entries surviving a re-draft and every endpoint. On the real tree, marking a P1 chapter cascaded to 13 leaves; the chapter shows 13/13 and P1 shows 13/480. |
| 4 | Practice | MCQ scoring and self-grades are stored and tested. **S6:** 102 of 120 blueprint papers are mockable (MTP 81/84, suggested answers 21/36). A real MTP (Sept 2025 Series I, P1) was composed over HTTP: max 100, 38 questions, 29 answerable leaves, counted marks **100**, scored 76 after finish. Weak areas rank chapters from attempts. |
| 5 | Search | 20 fixed queries return their expected items on the seed (test). On the dev DB over HTTP, 20 real queries (sections, Ind AS, SA, SQC, CARO, words) had **p95 34.6 ms**, max 66 ms (target p95 < 50). |
| 6 | Attention | The queue serves 2,421 leftovers (with reason and best guess), 75 extract problems and 0 flags. On the real DB: manual tag via `PUT /items/{id}/tags`, then a forced `run_tag` of that family (`ibs_case_digest`, 31 s). The primary stays `manual`, `tag_status` is `tagged`, and the leftover count drops to 2,420. Rolled back afterwards. |
| 7 | v1 import | **Done on real data, 2026-12-06.** At the owner's request the agent ran `scripts/v1_export.py` over SSH, inside the running `caf-web-1` container, as v1's read-only `caf_backup` role in one READ ONLY transaction. No new container, and v1 is unchanged. The export is user 1 (administrator), v1 revision `0010_bounds_and_indexes`, 7,061 nodes. Counts balance per table: progress 4 (all skipped: 3 unmapped nodes, 1 `not_started`), progress_events 79 (reported only), notes 1 imported, revision_events 6 (skipped: no pass 1 to build on), mock_tests 3 imported, study_sessions 0. 0 study_log rows; account settings equal the v1-derived defaults, so nothing was overwritten. The verifier finds 0 mismatches after one fix (below). A re-run imports 0. S5, nodes actually used: path 0, title 0, parent 1, unmapped 3; whole tree: path 978, title 242, parent 4,009, unmapped 1,832. Audit: with 4 imported rows a 10% sample is 1 row, so the agent checked all 4 against the export instead of sending one row to Haiku. All 4 match. Also on synthetic exports: injected mismatches are caught, a dry run writes nothing, and the exporter is tested read-only. |
| 8 | Auth | 401 without a session, plus expired, revoked and idle cases. The dev sign-in is refused in production and from non-loopback clients. CSRF and Origin are rejected. The full Auth0 flow runs against a mocked OIDC provider: discovery, JWKS, token, and negative cases for state, replay, nonce, audience, unverified email, an email not allowed, and provider error. Logout revokes. **Real tenant tested 2026-12-06 (O4):** the owner signed in with Google through the v1 Auth0 tenant against local `caf2 serve`. The session landed on the account created by the v1 import (same `google-oauth2` subject), with no duplicate account. |
| 9 | Speed | Dev DB, over HTTP: **tree** P1 (549 nodes) median 30 ms, max 73 ms (target 200). **Calendar month** median 13 ms, max 15 ms (target 100). **Plan draft** preview 26 ms, apply 296 ms (target 5 s). |
| 10 | Retro | This file and the README. |

Evidence: `data/spikes/B4/evidence.json` (local, ignored). Every write in it ran inside one transaction that was rolled back. The dev DB is unchanged, apart from the B4 backfill below.

## Measured numbers
- **Backfill on the dev DB:** `item_citation` has 11,274 rows. Blueprints were filled for 120 documents (84 MTPs, 36 suggested answers; 115 at 100 marks and 5 at 70). A re-run changes nothing.
- **S6 failures:**
  - MTP doc 421 (P5, 2026-01): attemptable 114 against 100 declared, so the extractor's choices or marks are wrong.
  - Suggested answers: 15 strict failures are papers with 1–5 attention items. Three also miss on marks: doc 146 (94), doc 137 (95) and doc 167 (70, with 15 attention items).
  - On marks alone, 116 of 120 reconcile.
- **Planner on the real tree:** exam 2027-05-02, all papers, v1 default settings. Capacity is 28 pages a day over 146 study days, which does **not fit**: 13 overload weeks and 1,160 concepts unplaced. Four passes over 9,784 pages is about 39k pages, or about 270 pages a day.

  | `daily_pages` | Unplaced concepts |
  |---|---|
  | 150 | 609 |
  | 250 | 211 |
  | 300 | 61 |
  | 400 | 0 |

  The planner reports the shortfall; it never crams.
- **v1 mapper on the real tree** (v1 manifest, 6,382 nodes):

  | Mapping | Nodes |
  |---|---|
  | path | 935 |
  | title | 238 |
  | parent | 3,670 |
  | unmapped | 1,539 (all P6, against v2's 3-chapter thin P6 tree) |

## Surprises
- **B2 never saved paper blueprints.** Document-level choice groups ("any four of Q2–Q6") and paper maximums lived only in `ExtractionResult`. `0005` added the columns. `persist.save_blueprint` now writes them, and `caf2 backfill --blueprints` filled them without a re-extract.
- **FastAPI 0.165 wraps included routers** (`_IncludedRouter`), so `app.routes` lists no API routes. The L0 "every route needs a session" test was silently looping over nothing until integration. Both it and the route-coverage report now read the OpenAPI paths.
- **Literal int query parameters:** `Literal[1,2,3,4]` does not coerce `"1"` from a query string. `DELETE /study/marks` uses `BeforeValidator(int)`; the schema is unchanged.
- **The test-module copy of conftest** made a second recorder set. The recorder state moved to `castudy.testing.api.EXERCISED`.
- **The dev sign-in opens its own DB session** rather than the request session. A rolled-back evidence run therefore still committed its test account, which I deleted.

## Contract changes during the stage
None to the OpenAPI snapshot (still 1.0.0). These are behaviours the contract left open, now fixed:
- **Mocks:**
  - Mock answers go on leaf items; answering a parent gives 422.
  - Item-level and either/or groups are listed as `ChoiceGroupOut` with `parent/child` numbers.
  - The default time limit is 108 s per mark (3 h for 100 marks).
  - `mockable` requires the marks to reconcile and every item in the paper to be published.
- **Unmark:** removes the concept's pass-p row, every descendant's pass-p row and the ancestors' rows (`reopened`). It is refused if pass p+1 exists on anything it touches. `confirm` equals `removed`.
- **Auto-completion rows** are stored as `cascade` rooted at the marked concept and shown as `auto`.
- **Revision compression:** if the remaining chain T = Σintervals[p-2:3] exceeds the days left before the exam, each interval is scaled by available/T, at least 1 day, and the due date never passes the day before the exam.
- **Capacity:** `daily_pages`, else hours per study day × 60 / minutes per topic × average leaf pages.
- **Rollover** writes during `GET /plan` and `GET /calendar`.
- **Search:** a bare "section N" is read under every paper's default Act (keys for CA2013, GST, IT1961 and IT2025). Items rank by keys held, then words.
- **v1 import aggregation:** completeness is leaf-based. A v2 concept is logged only if a path or title mapping exists and every mapped node is complete. Logging also writes cascade rows for v2 descendants.

## Known gaps and inputs for the next stages
- **v1 import, done (see criterion 7):**
  - **Verifier fix:** v1 holds an empty note. `body[-0:]` returns the whole string, so the verbatim check failed. It now uses `endswith`, with a regression test.
  - **Themed v1 chapters don't map:** v1 authored 7 P1 chapters of its own ("Ind AS 116: Leases", "Ind AS on Employee Benefits…" and others) and the ICAI study material has no chapter of those names. The owner's 4 used nodes all sit in them. For a fuller mapping, add an Ind AS number match (chapter → v2 unit or topic citing the same standard). P6 is unmapped for the reason found in the S1 spike.
  - The empty note sits on the P1 root under an "Imported from v1 node: Identifying a lease contract" header. The owner can delete it.
  - **To skim:** the 242 fuzzy title matches; one test fixture matched "Lessor" to "Lessee".
- **Production inputs for D1** (read-only on caf-home, 2026-12-06):
  - **Address:** v1 is served privately at `https://caf-home.tailf901d2.ts.net` (tailnet only, no Funnel). Tailscale Serve proxies `/` to `127.0.0.1:8788`. v2 should take over the same address at cutover. Before then it can run beside v1 on another Serve port, for example `:8443` → `127.0.0.1:8800`.
  - **Host:** Docker 29.9 and Compose v5.6, 307 GB free disk, 12 GB available memory, 12 CPUs. v1 runs under `caf.service`, in `/opt/caf` and `/srv/caf`, with backup and watch timers.
  - **Auth0:** the v2 app (`/api/auth/callback`) is separate from v1's (`/auth/callback`), so both can stay registered. Owner step: add `https://caf-home.tailf901d2.ts.net/api/auth/callback`, plus the staging-port URL if used, to the v2 app's Allowed Callback URLs.
  - **Production env on caf-home**, not on the laptop: `CASTUDY_ENV=production`, `CASTUDY_PUBLIC_BASE_URL=https://caf-home.tailf901d2.ts.net`, `CASTUDY_OIDC_REDIRECT_URI=<that>/api/auth/callback`, and the same issuer, client and allowed emails as dev.
  - **Serving:** bind v2 to `127.0.0.1` behind Serve, as v1 does (`caf2 serve` defaults to `0.0.0.0` for dev).
  - **Debugging:** a callback mismatch shows as Auth0's "Callback URL mismatch" page; `GET /api/auth/login` shows the `redirect_uri` being sent.
- **Planner defaults:** v1's 20 h a week does not fit four passes. F2 should show the overload and unplaced report prominently. The owner sets realistic hours, daily pages or papers.
- **Mockability:** doc 421's choices or marks, and the suggested-answer attention items, keep 18 papers out of mocks. They practise by document instead.
- **Small fixes, not blocking:**
  - make the dev sign-in use the request DB session;
  - move from `authlib.jose` (deprecated) to `joserfc` (new dependency);
  - give `PlanDraft.unplaced` a per-pass entry;
  - give v1 mock tests a mapping value other than `path` with note "no node".
- **Unchanged from B3:** the leftover queue (2,421, now served with one-click tagging), the 317 minority case primaries (O3: kept), GST/Customs key ambiguity, 8 unresolved update blocks, corrigendum doc 393, and P2 on the 2026-05 edition.
- **Housekeeping:** the B2, B3 and B4 lane worktrees under `/Users/rva/Projects/ca-study-2-wt/` are merged and await the owner's OK to delete.
