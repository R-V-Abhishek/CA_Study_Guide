# v1 export format (B4 contract 5)

`scripts/v1_export.py` produces this file. The owner runs it on caf-home against v1 production (owner decision O1, 2026-12-06). It runs plain SQL inside one `READ ONLY` transaction, so it cannot change v1. `caf2 import-v1 <file>` reads the file.

The file holds personal data. It stays under `data/v1/`, which git ignores, and is never committed.

## Running it (owner)
```sh
# on caf-home, from the v1 checkout; DATABASE_URL points at v1's database (read-only use)
python3 scripts/v1_export.py --database-url "$DATABASE_URL" --out v1-export.json
# copy the file to the laptop: /Users/rva/Projects/ca-study-2/data/v1/v1-export.json
```
The script needs only Python 3.11+ and `psycopg` (v1's environment has both). It exports one user: the only active user, or the one given with `--user-id`.

## Shape
One JSON object, UTF-8. Timestamps are ISO 8601 with offset, and dates are `YYYY-MM-DD`.

```json
{
  "format": "castudy-v1-export/1",
  "exported_at": "2026-12-06T10:00:00+05:30",
  "source": {"alembic_revision": "<v1 head>", "host": "caf-home"},
  "user": {"id": 1, "name": "…", "email": "…", "issuer": "https://…/", "subject": "auth0|…"},
  "settings": {
    "target_attempt_id": "2027-05", "selected_paper_ids": ["s2023.P1"], "exam_start_date": "2027-05-02",
    "hours_per_week": 20.0, "minutes_per_subtopic": 45, "revision_intervals": [3, 7, 21, 60]
  },
  "progress": [{"node_id": "…", "status": "done", "status_changed_at": "…", "first_done_at": "…",
                "last_revised_at": "…", "verify_flag": false}],
  "progress_events": [{"id": 1, "node_id": "…", "from_status": null, "to_status": "done", "at": "…"}],
  "notes": [{"node_id": "…", "body": "…", "updated_at": "…"}],
  "revision_events": [{"id": 1, "node_id": "…", "outcome": "ok", "at": "…"}],
  "mock_tests": [{"id": 1, "paper_id": "s2023.P1", "attempt_id": "2027-05", "label": "…", "score": 52.0,
                  "max_score": 100.0, "taken_on": "2026-10-01", "notes": null}],
  "study_sessions": [{"id": 1, "node_id": "…", "started_at": "…", "ended_at": "…", "minutes": 50}],
  "papers": [{"id": "s2023.P1", "code": "P1", "name": "Financial Reporting"}],
  "nodes": [{"id": "…", "paper_id": "s2023.P1", "parent_id": null, "level": "chapter", "name": "…",
             "seq": 1, "status": "active"}],
  "counts": {"progress": 0, "progress_events": 0, "notes": 0, "revision_events": 0, "mock_tests": 0,
             "study_sessions": 0, "nodes": 0, "papers": 0}
}
```

- **Rows:** each list holds the user's rows from the v1 `app` table of the same name (`note` → `notes`, `mock_test` → `mock_tests`, and so on).
- **`settings`:** `null` when the user has no settings row.
- **`nodes`:** the whole `ref.node` table, so that every parent chain resolves. It holds no personal data.
- **`papers`:** the whole `ref.paper` table.
- **`counts`:** the length of each list, written by the exporter and checked by the importer.

## How the importer maps it (lane C)
- **Account:** the v2 account whose `auth_subject` equals `user.subject` (the OIDC `sub`), created if missing. `--subject` overrides this.
- **Nodes → concepts:** for each v1 node, try in order:
  1. paper plus normalised title, scoped to the mapped parent's chapter (`path`);
  2. fuzzy title ≥ 0.85 in the same scope (`title`);
  3. else the nearest mapped ancestor (`parent`);
  4. else `unmapped`.

  This is the S1 mapper. Every handled row gets an `import_record` row with its mapping.
- **`progress` → `study_log`, pass 1:**
  - **Day:** `first_done_at`, else `status_changed_at`, as an Asia/Kolkata date.
  - **Aggregation:** completion aggregates upward. A v2 concept is logged only when every v1 node mapped to it, and every v1 node beneath those, is `done`. The day is the latest of their days.
  - **Partial nodes:** a v2 concept reached only through `parent` mappings is never marked by a single done child. It is reported instead.
  - `in_progress` rows are reported, not logged.
- **`revision_events` → passes 2–4:** a concept's revisions, in time order, after its pass-1 day. The first three become passes 2, 3 and 4 on their days; any later ones are reported. They aggregate the same way as progress.
- **`notes` → `note`:** on the mapped concept, or the nearest mapped ancestor. The body is kept verbatim. A note that did not map exactly gets a first line "Imported from v1 node: <name>".
- **`settings` → `account.settings` and `account.exam_date`:**

  | v1 | v2 |
  |---|---|
  | `selected_paper_ids` | `papers` (`s2023.P4` → 4) |
  | `exam_start_date` | `exam_date` |
  | `hours_per_week` | `hours_per_week` |
  | `minutes_per_subtopic` | `minutes_per_topic` |
  | `revision_intervals` | `revision_intervals` |

  The import does not overwrite settings the owner has already changed in v2. It reports the difference instead.
- **`mock_tests` → `mock_session`:**
  - `document_id` is null.
  - `composition` is `{"v1": {label, paper, attempt, notes}}`.
  - `score` and `max_marks` are copied.
  - `started_at` and `finished_at` are set to `taken_on`.
- **`study_sessions` and `progress_events`:** reported only. v2 keeps no time log.
- **Re-runs:** a re-run skips every `(account, v1_kind, v1_key)` already in `import_record`, so it imports 0 new rows.

## Import report
`caf2 import-v1` writes `data/v1/import-report.json` and prints a summary:
- per table: exported, imported, skipped (with reason) and already imported;
- for nodes used by the data: mapped by path, title, parent and unmapped;
- every unmapped or partial row, with its v1 node name and paper.

**Check:** for each table, the exported count equals imported + skipped + already imported. A mismatch fails the import.
