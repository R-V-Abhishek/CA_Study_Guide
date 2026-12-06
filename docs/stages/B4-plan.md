# B4 — Study domain and API: detailed stage plan

Status: **built 2026-12-06** (see the [B4 retro](B4-retro.md)); **approved 2026-12-06**, with every owner decision O1–O5 taking the recommended option (see Owner decisions). Written from the [B3 retro](B3-retro.md) and the offline spikes below; S1–S4 ran on 2026-12-05.

Inputs:
- [B3 retro](B3-retro.md): 1,502 concepts, 9,589 tagged items, a leftover queue of 2,421 and the known gaps
- [docs/2.0-plan.md](../2.0-plan.md): the study rules (nested completion, passes, auto-plan, rollover), practice, the data model, and the reuse list (v1 `auth.py`)
- the v1 code (read only): `packages/db/caf_db/models/app.py`, `packages/l5_intel/caf_l5/revision.py`, `taxonomy/textbook_v1/manifest.json`

## Where the project stands
| Stage | Delivered | Evidence |
|---|---|---|
| B1 | 384 + 176 ICAI files, a manifest and a completeness report | B1 retro |
| B2 | 12,085 items (12,010 published) with source pages, checks and the attention list | B2 retro, 17 golden files |
| B3 | Concept trees (P1–P5 full, P6 thin), tags with one primary, weightage, outdated flags, links | B3 retro, golden trees and labels, audited precision 0.871 |

The study tables (`account`, `plan_entry`, `study_log`, `mock_session`, `attempt`, `note`, `flag`) have existed since B0 and are empty. Nothing serves HTTP yet: FastAPI is not a dependency.

## Goal
1. A FastAPI app whose **OpenAPI contract is frozen first** and committed, so F0–F2 can start against it.
2. **Library and practice:**
   - papers → concept tree → items, and documents → pages, with the rendered source page;
   - search that understands section and standard references;
   - practice by concept or document, with MCQ auto-scoring and self-grading;
   - timed mocks from MTPs and question papers;
   - flags, notes, and the needs-attention list with one-click manual tagging of leftovers.
3. **Study tracking:**
   - day log, with nested completion (cascade down, auto-complete up, partial counts, confirmed unmark);
   - passes 1–4 with an automatic revision schedule;
   - an auto-drafted plan to the exam date (weightage × size × available days), with flagged rollover of missed entries and manual edits;
   - weak areas from attempts.
4. **v1 importer:** read-only, from an export the owner produces. It maps onto the new concepts and is verified item by item, with an import report.
5. **Auth0 session auth** (ported from v1), plus a dev-only local sign-in for tests and laptop development.

## What the spikes established (2026-12-05)
| # | Question | Result | Consequence |
|---|---|---|---|
| S1 | Can v1 study data map onto v2 concepts? | v1's nodes come from the same ICAI headings (`manifest.json`, 6,382 nodes). Chapters: 83 of 85 map for P1–P5 by paper plus normalised title. v1 topics are finer numbered body headings (P1 has 1,028, v2 has 478). Over all chapters, units and topics, 922 map exactly, 246 by fuzzy match (≥ 0.85), and 1,346 only to their parent unit or chapter. P6: 27 v1 chapters against v2's 3-chapter thin tree, so almost nothing maps. **The local v1 dev DB is empty**: the owner's real data is only in production on caf-home. | The importer maps by path, then title, then parent. **Completion aggregates upward:** a v2 concept is marked done only when every v1 node mapped to it is done. Notes and v1 P6 data that do not map go into the import report and attach to the nearest mapped ancestor, marked as imported. Real counts need the owner's export (O1). |
| S2 | Is the auto-plan feasible as specified? | P1–P5 study material: **9,784 pages** (P1 2,386, P2 874, P3 1,342, P4 2,553, P5 2,629), 114 chapters (10–510 pages each), 1,312 topics, all with page spans. From 2026-12-06 to early May 2027 is about 145 days, so one first-read pass of everything is about 68 pages a day before revisions. v1 kept `hours_per_week` (20), `minutes_per_subtopic` (45), `revision_intervals` [3, 7, 21, 60], the selected papers and the exam start date. | The planner cannot assume "everything, evenly". It takes the selected papers, the exam date, daily capacity (pages a day) and study days as inputs, defaulting from the v1 settings import, and reports when the plan does not fit (an overload per week), not silently cramming. Unit of planning: topic (page-sized); chapters only where a chapter has no topics. |
| S3 | Search speed and section references | Unindexed full-text search over 12,010 items: 870 ms. With a GIN index on a stored `tsvector`: **0.2–0.4 ms**. A plain "section 194J" search matches only tokens; the same provision under the Income-tax Act, 2025 has a different number, and no 1961 ↔ 2025 concordance exists in the data. | Migration `0005` adds a generated `tsvector` with a GIN index, plus `item_citation (item_id, key)` filled by B3's `citation_keys` at tag time. A query is parsed with the same `citation_keys`; keys filter, words rank. A 1961 ↔ 2025 concordance is out of scope (gap noted). |
| S4 | Reader page renders | Cold `render_page` at 150 dpi: **67 ms median, 115 ms max**, about 20 kB PNG, cached on disk under `data/`. | Render on request and cache; no pre-render job. |

## Scope
**In:**
- the FastAPI app, auth, and the OpenAPI snapshot plus contract test;
- the library, reader, search, practice, mocks, flags, notes, attention and manual tags;
- study tracking and the planner;
- the v1 importer, an export script for the owner, and the import report;
- migration `0005`;
- `caf2 serve` (dev: `0.0.0.0`, per the global rules; production binding is D1's) and `caf2 import-v1`.

**Out (non-goals):**
- any frontend (F0–F2);
- deployment and caf-home (D1);
- LLM explanations;
- embeddings for the leftover queue;
- the 1961 ↔ 2025 section concordance;
- invitees beyond the `account` table;
- re-tagging policy changes (O3 only records a decision);
- reading v1 production directly. The owner runs the export (O1).

## Contracts (frozen in L0, after approval)
1. **OpenAPI.** Resources, all JSON under `/api`, `account` from the session:
   - **Session:** `GET /me`, `GET/PUT /settings`.
   - **Library:** `GET /papers`, `GET /concepts/tree?paper=` (nodes with weightage, item counts and progress counts such as "7/12"), `GET /concepts/{id}`, `GET /documents?category=&paper=&attempt=`, `GET /documents/{id}`, `GET /documents/{id}/pages/{n}` (PNG), `GET /items?concept=&document=&kind=&status=&q=&cursor=`, `GET /items/{id}` (text, options, key, pages, tags with evidence, outdated reason, links).
   - **Search:** `GET /search?q=` (keys and words; items and concepts).
   - **Practice:** `GET /practice/next?concept=|document=&mode=`, `POST /attempts`, `POST /mocks`, `GET /mocks/{id}`, `POST /mocks/{id}/answers`, `POST /mocks/{id}/finish`.
   - **Feedback:** `POST /items/{id}/flags`, `/notes` CRUD.
   - **Attention:** `GET /attention` (extract problems, leftovers with reason and best guess, open flags), `PUT /items/{id}/tags` (manual primary; demotes automatic tags as B3's store does).
   - **Study:** `POST /study/marks` (concept, pass, day → cascade preview or apply), `DELETE /study/marks` (needs the `confirm` count returned by the preview), `GET /calendar?from=&to=` (planned vs learnt per day), `GET /plan?from=&to=`, `POST /plan/draft` (preview or apply), `PATCH /plan/entries/{id}`, `GET /revision-queue`, `GET /weak-areas`, `GET /progress`.
   - **Ingest:** `GET /status` (completeness and ingest view for F1).

   Errors use one problem shape. Lists use cursor pagination. The snapshot `docs/api/openapi.json` is committed, and a test fails if the served schema differs.
2. **Migration `0005`:**
   - `item.search` (generated `tsvector`, GIN) and `item_citation (item_id, key, PK)`;
   - `account.settings` JSONB (selected papers, daily pages, study weekdays, revision intervals, minutes per topic), validated by a Pydantic model;
   - `plan_entry.planned_day` (the original day; `day <> planned_day` means rolled over) and `rolled_at`;
   - `auth_session` and `login_transaction` (ported from v1);
   - `import_record` (v1 kind, v1 key, target table and id, mapping `path|title|parent|unmapped`, note);
   - `attempt.answers` for mock item results if `mock_session` needs it (decided in L0).

   `tests/test_schema.py` must keep models and migrations identical.
3. **Study rules (`castudy/study/rules.py`, pure functions):**
   - Marking a concept for pass *p* on day *d* logs it and every descendant without a pass-*p* row (`via = cascade`, `cascade_root`).
   - A parent auto-completes for *p* when all its children have *p*; the auto-completion is logged on the day of the last child.
   - Unmarking removes the concept's row and its cascade rows, after a preview count; ancestors lose their auto-completion.
   - Pass *p* > 1 needs pass *p* − 1.
   - Revision due date: `done(p-1) + intervals[p-2]`, compressed proportionally when it would fall after the exam date.
4. **Planner (`castudy/study/planner.py`, pure):**
   - **Inputs:** tree, weightage, page spans, progress, settings, today, exam date.
   - **Output:** plan entries for the unplanned passes, plus an overload report.
   - **Rule:** order chapters by weightage share per page within the selected papers. Spread topic pages over study days within daily capacity. Schedule revisions from the rules. Leave manual entries untouched.
   - **Rollover:** a missed entry moves to the next day with capacity and stays flagged.
5. **v1 export format (`docs/api/v1-export.md`):** one JSON file with:
   - **Sources:** the v1 `app.progress`, `progress_event`, `note`, `revision_event`, `mock_test`, `study_session` and `settings`, with the `ref.node` rows they reference (id, kind, name, parent, paper).
   - **Producer:** a read-only script the owner runs on caf-home (`scripts/v1_export.py`, plain SQL inside one `READ ONLY` transaction).
   - **Privacy:** the file holds personal data and stays under `data/` (ignored).

## L0 contract decisions (2026-12-06)
- **Contract files:**
  - The API contract is [castudy/api/schemas.py](../../castudy/api/schemas.py), with frozen router signatures in `castudy/api/*.py`.
  - The snapshot is [docs/api/openapi.json](../api/openapi.json), version 1.0.0.
  - Errors are `application/problem+json` with a machine `code`.
- **Auth:**
  - Cookie `castudy_session`. Every non-GET request sends `X-CSRF-Token` with `Me.csrf_token`.
  - `account.auth_subject` is the OIDC `sub`.
  - The dev sign-in is `POST /api/auth/dev-login`.
- **Migration `0005`:** adds `document.max_marks` and `document.choices`, the paper blueprint for mocks. B2 never saved its document-level choice groups ("any four of Q2–Q6") or paper maximums; lane A fills them (S6).
- **Mock answers:** `attempt` rows with `mock_session_id`, at most one per item per mock (partial unique index). `mock_session` gains `composition`, `max_marks` and `score`, so `attempt.answers` was not needed.
- **Shared tree index:** `castudy/study/tree.py` serves both lanes A and B. Progress counts leaves.
- **Study day:** the owner's calendar day (Asia/Kolkata). Tests pin it through the `get_today` dependency.

## Spikes still to run after approval (in L0, cheap)
- **S5, real v1 data:** once the owner's export exists, run the S1 mapper over the nodes the data actually uses. Report mapped by path, title, parent and unmapped. Fix the aggregation rule against it.
- **S6, mock composition:** for every MTP and question paper, compose the mock from B2's `ChoiceGroup`s and check that it reaches the paper's marks (B2: 83 of 84 papers reconcile to 100).

## Lanes (after the contracts land, in parallel worktrees)
| Lane | Owns | Codes against |
|---|---|---|
| **L0** (integrator, serial) | Dependencies (fastapi, uvicorn), the `castudy/api` skeleton, a dev sign-in, migration `0005`, Pydantic API schemas, router stubs returning 501, the OpenAPI snapshot and contract test, the API test fixture (seeded from `castudy/testing` trees and items), the export format doc | — |
| **A** Library and practice (Sonnet) | `castudy/api/library.py`, `practice.py`, `attention.py`; `castudy/practice/` (mock composition, scoring, next-item); search; `item_citation` fill in `castudy/concepts/store.py` (one function) | Contracts 1–2 |
| **B** Study and planner (Sonnet) | `castudy/study/` (rules, planner, revision queue, weak areas); `castudy/api/study.py` | Contracts 1–4 |
| **C** v1 importer (Sonnet) | `castudy/v1import/`, `scripts/v1_export.py`, `caf2 import-v1 [--dry-run]`, the import report | Contracts 2 and 5, the S1 mapper |
| **D** Auth (Sonnet) | `castudy/api/auth.py` (Auth0 OIDC, opaque session cookies, CSRF, ported from v1 `auth.py` and trimmed) | Contract 2 tables, L0's `current_account` dependency |

Merge order: D → A → B → C, with all checks after each merge. Lanes never edit another lane's files; any contract change goes through the integrator.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|---|
| U1 | Size and shape of the owner's v1 data | Import loses or misplaces progress | S1 done offline; S5 on the real export | Chapter-level aggregation; unmapped rows in the report with notes kept on the nearest ancestor | **O1** (export) |
| U2 | Auto-plan heuristic | A plan that cannot be followed | S2 numbers; the planner reports overload; tuned on the owner's real settings | Simple proportional spread by pages × weightage | **O2** (inputs) |
| U3 | Section-aware search quality | Old 1961 section numbers miss 2025-Act items | `item_citation` keys plus FTS; 20 fixed queries as a test | Words-only search | No |
| U4 | Auth0 in dev and production | Sign-in blocks development | Dev sign-in for laptop and tests (accepted only from loopback clients, refused when `CASTUDY_ENV=production`); Auth0 tested with the owner's tenant config in `.env` (agents never read secrets) | Dev sign-in until D1 | **O4** |
| U5 | Mock composition from choice groups | Wrong mock totals | S6 | Mocks only from papers that reconcile; the rest practise by document | No |
| U6 | Study data on concepts that vanish when P2's 2027 edition lands | Orphaned progress | B3's store keeps referenced concepts; `GET /progress` lists progress on vanished concepts | Manual remap through the API | No |
| U7 | Revision intervals and compression near the exam | Revisions bunch up in April | Rules test with the real exam date | v1's intervals [3, 7, 21, 60] uncompressed | **O2** |
| U8 | P1–P5 case primaries won by a minority of children (317, audit ≈ 0.67) | Wrong tags shown | Recorded in the B3 retro | Keep as is | **O3** |
| U9 | API response size for the 1,502-node tree with progress | Slow tree view | Measure; target < 200 ms on the dev DB | Per-paper loading | No |

## Owner decisions
**Decided 2026-12-06: the recommended option for each.**
- **O1:** the owner runs the export.
- **O2:** defaults come from the v1 settings, editable.
- **O3:** keep the minority case primaries.
- **O4:** reuse the v1 Auth0 tenant with a new application or callback.
- **O5:** hide outdated items; "partly" counts as half.

- **O1, v1 export:** the owner runs `scripts/v1_export.py` on caf-home (read-only, one transaction) and puts the JSON under `data/v1/`. Recommended: agents never connect to v1 production. Alternative: authorise an agent to run the same script over SSH, read-only.
- **O2, planner inputs:**
  - the exam date (May 2027 start date);
  - which groups or papers are planned;
  - daily capacity (pages a day, or hours with minutes per topic);
  - study weekdays;
  - revision intervals.

  Recommended: default every input from the v1 `settings` import, editable in `PUT /settings`.
- **O3, minority case primaries:** recommended: keep for now; review a sample in F1 through the attention list. Alternative: withdraw to leftover (+317).
- **O4, Auth0:** recommended: reuse v1's Auth0 tenant with a new application (or a new callback URL on the existing one) that the owner configures; secrets go in `.env` by the owner. Alternative: the dev sign-in only until D1.
- **O5, practice defaults:** recommended: hide outdated items from practice and mocks by default (a toggle shows them), and count descriptive "partly" as half for weak areas.

## Exit criteria
1. ruff, strict mypy and pytest are green, locally and in CI. Migration `0005` passes the model/migration parity test.
2. **Contract:** `docs/api/openapi.json` is committed and equals the served schema (test). Every endpoint has at least one contract test (status, shape, auth required).
3. **Study rules:** tests cover:
   - cascade down and auto-complete up across the unit and topic levels, with partial counts;
   - unmark with preview and confirmation;
   - pass ordering;
   - the revision schedule with compression;
   - plan draft, overload reporting, rollover flags, and manual entries surviving a re-draft.
4. **Practice:**
   - MCQ auto-scoring and self-grades are stored.
   - A timed mock composed from a real reconciling MTP totals its paper's marks (S6), and finishing it scores it.
   - Weak areas rank concepts from attempts.
5. **Search:** 20 fixed queries (sections, standards, words) return their expected items. p95 < 50 ms on the dev DB.
6. **Attention:** the leftover queue is served with reason and best guess. A manual tag through the API becomes primary, survives `caf2 tag`, and leaves the queue.
7. **v1 import:**
   - **Counts:** the import report's counts match the export per table.
   - **Spot check:** every imported note and done mark is checked item by item against the export (scripted), and a random 10% is spot-checked by a Haiku audit against the export rows.
   - **Re-runs:** a re-run imports 0 new rows.
   - If O1 has no export yet, this criterion runs on a synthetic export and the real run moves to D1.
8. **Auth:** unauthenticated requests get 401. The dev sign-in is refused in production mode. The Auth0 flow is tested against a mocked OIDC provider, and against the real tenant if O4 is done.
9. **Speed:** tree with progress < 200 ms, calendar month < 100 ms and plan draft < 5 s on the dev DB (timed).
10. The B4 retro is written and `docs/stages/README.md` is updated.

## Carry-ins from B3
- **Leftover queue (2,421):** served by A's attention endpoints; manual tags use B3's `save_tags` rules.
- **P2:** rebuilt from the 2026-05 edition until May 2027's edition appears. U6 covers study data on concepts that change.
- **Gaps that B4 does not fix:**
  - item-side GST/Customs key ambiguity;
  - 8 unresolved update blocks;
  - corrigendum doc 393;
  - B2's page-layer limits.
- **Audit tooling:** reuse `scripts/b3_audit.py`'s blind seeded pattern for the import audit.

## Rough size
- **L0:** half a day.
- **Lanes A–D:** in parallel, about a day each.
- **Integration, import on real data and verification:** half a day to a day.
- **Model budget:**
  - Sonnet for A–D;
  - Haiku for the import audit;
  - no Opus. The design is fixed here.
