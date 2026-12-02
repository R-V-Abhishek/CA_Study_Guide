# B0 — Bootstrap: retro (2026-12-02)

## Delivered
- A single `castudy` distribution (uv, Python 3.12) with these subpackages:
  - `db`: 15-table core schema in schema `castudy`, Alembic migration `0001_core`
  - `store`: SHA-256 blob store adapted from v1, now verifying on read
  - `testing`: disposable PG16 sandbox adapted from v1
  - `cli`: `caf2 version` and `caf2 db upgrade`
- Dev database Compose project `castudy2` on `127.0.0.1:55432`, CI workflow, AGENTS.md/CLAUDE.md, README.

## Exit criteria — evidence
| Check | Result |
|---|---|
| `uv sync --locked` | ok |
| `ruff check`, `ruff format --check` | clean |
| `mypy castudy` (strict, whole package) | clean, 13 files |
| `pytest -q` | 16 passed in ~2.3 s, including the migration round trip, model/migration parity and constraint tests |
| `caf2 db upgrade` on dev DB, run twice | ok, idempotent; 16 tables (15 + `alembic_version`) |
| v1 Docker state | unchanged. The only new volume is `castudy2_castudy2-db`; sandbox containers were removed by `--rm` |
| CI on GitHub | **not run**: the repo is local until the owner approves creating it |

## Surprises
- `sqlalchemy.Real` doesn't exist; the type is `REAL`. Caught at the first import.
- Autogenerate comparison reports `alembic_version` as an extra table, and can't compare an index written as `text("path text_pattern_ops")`. Fixed with a shared `include_name` filter and `postgresql_ops`. Parity is now enforced by a test.
- v1's dev container `ca_study_guide-db-1` restarts automatically whenever Colima starts, because of its restart policy. It is harmless, but any check of "v1 untouched" must compare against the state right after Colima starts.

## Carry into B1
- The schema has a single `source_item.category` string. B1's spike on the real listings should fix the category vocabulary before the lanes start, then add a CHECK or lookup table in migration `0002`.
- The tests are fast (a fresh database per test inside one sandbox), so lanes can each add DB tests without slowing CI.
- Remaining B1 uncertainties from the 2.0 plan:
  - whether the CDN blocks automated downloads
  - where MTPs are listed (bosmtp)
  - which listings need Playwright
- B1 needs the v1 crawler code (`caf_l1` discover/fetcher/robots), which is coupled to v1's ORM. Port its parsing logic, not its persistence.
