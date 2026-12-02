# B0 — Bootstrap: detailed stage plan

Status: **approved 2026-12-02; done 2026-12-02** (see [B0 retro](B0-retro.md)).
There is no previous stage, so no retro. Inputs are the approved [2.0 plan](../2.0-plan.md) and the read-only discovery below.

## Goal
Set up a clean, tested foundation that every later lane builds on: repo, tooling, the core schema and
migrations, a test database harness, the CLI skeleton, and CI. B0 contains no ICAI logic.

## Discovery (done, read-only)
- **Identity:** `/Users/rva/Projects/ca-study-2` resolves to the personal identity (`~/.gitconfig-personal`).
- **Toolchain:** uv 0.11.19 and Python 3.12.13 are available.
- **Docker:** context is `colima`, and Colima is **not running**. DB tests need it.
- **v1's test harness:** `caf_common/postgres_sandbox.py` starts owned, temporary PG16 containers and never touches Compose volumes. It is a good fit, but it imports v1's `db_safety` guards.
- **Reuse candidates by coupling:**

  | Module | Lines | Coupling | Stage it enters 2.0 |
  |---|---|---|---|
  | `blob_store.py` | 75 | only `db_safety` | B0 |
  | `l2_extract` (blocks, segmenter, pairing, validators, profiles, render) | ~1,700 | **no database dependency** | B2 |
  | `l1_acquire` (discover, fetcher, robots) | ~640 | v1 SQLAlchemy models and `db_safety` | B1 |
  | `api/auth.py` | 582 | v1 database and settings | B4 |

## Decisions for B0
1. **One Python distribution, not a workspace.** It is a single `castudy` package with subpackages:
   - `db/`
   - `store/`
   - `acquire/`
   - `extract/`
   - `concepts/`
   - `study/`
   - `api/`
   - `cli/`

   v1's 11-package workspace added ceremony without isolation. Separate subpackages still give parallel lanes disjoint files.
2. **Copy reused code in the stage that uses it.** B0 brings in only `blob_store.py` and `postgres_sandbox.py`, with v1's `db_safety` replaced by a small explicit guard. Code we can't test yet stays in v1 until its stage.
3. **Schema:**
   - Alembic migration `0001_core` creates the plan's data model in one schema, `castudy`.
   - Constraints, foreign keys and indexes are explicit.
   - "Frozen" means lanes code against it. Later stages add numbered migrations; released migrations are never edited.
4. **Dev Postgres:** Compose project `castudy2`, its own named volume, host port `55432` on loopback. This avoids every v1 container, volume and port.
5. **CLI:** `caf2` (Typer) with `db upgrade` and `version` only.
6. **Quality bar:**
   - `ruff check` and `ruff format --check`
   - `pytest`
   - mypy on `castudy/db` and `castudy/store`
   - CI on GitHub Actions: lint, test and migration round-trip, using a service-container Postgres.
7. **Repo docs:** `AGENTS.md` (shared agent rules adapted from v1, plus the stage protocol), `CLAUDE.md` → `@AGENTS.md`, `README.md`.

## Lanes
B0 is small and everything else depends on it, so I build it **in one lane**. Parallel lanes start from B1.

## Tasks
1. `pyproject.toml`: Python 3.12; deps sqlalchemy 2, alembic, psycopg[binary], pydantic-settings, typer, structlog; dev deps pytest, ruff, mypy. Then `uv lock`.
2. Settings (`castudy/settings.py`): DB URL and blob root from env / `.env`. `.env.example` is committed and `.env` is ignored.
3. `castudy/store/blob_store.py` (from v1) with tests: put/get, hash verification, idempotent writes.
4. `castudy/db/`: models for every table in the plan, Alembic environment, `0001_core`.
5. Test harness: `castudy/testing/pg_sandbox.py` (from v1, guards simplified) and pytest fixtures.
6. Tests:
   - migration upgrade → downgrade → upgrade round-trip
   - the model matches the migration (autogenerate produces no diff)
   - key constraints: concept tree parent, unique source URL, sha256 uniqueness
7. `docker-compose.yml` (dev Postgres), `caf2 db upgrade` and `caf2 version`.
8. `.github/workflows/ci.yml`, `.gitignore`, `AGENTS.md`, `CLAUDE.md`, `README.md`.
9. Checkpoint commit locally. **Creating the GitHub repo and pushing waits for your explicit OK.**

## Uncertainty register
| # | Unknown | Risk | How we resolve it | Fallback | Owner decision? |
|---|---|---|---|---|---|
| U1 | Colima is stopped; DB tests need Docker | Can't run DB tests | Start Colima with its existing profile (no resize or reset), then stop it afterwards if it wasn't running | CI runs the DB tests on push | Yes: OK to start Colima during B0 |
| U2 | The schema will meet reality in B1–B3 (e.g. multi-part questions, sub-questions, tables in answers) | Rework | Model `item` with a self-referencing `parent_item_id` and ordered parts now; store the text blocks as JSONB alongside plain text | Additive migrations in later stages | No |
| U3 | Concept tree storage: adjacency list vs `ltree` | Cascade queries (mark subtree, progress 7/12) | Adjacency list plus materialised `path` text with a `text_pattern_ops` index; subtree = prefix match; benchmarked in B4 | Switch to the `ltree` extension | No |
| U4 | Python 3.12 vs newer | Image or runtime mismatch on caf-home | Keep 3.12 to match the proven runtime | — | No |
| U5 | GitHub repo creation | Outward-facing account action | Stay local until approved | — | Yes, at the end of B0 |

## Exit criteria
- `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy castudy/db castudy/store` are all clean.
- `uv run pytest -q` passes, including the migration round-trip and model/migration parity on a sandboxed PG16.
- `docker compose up -d db && uv run caf2 db upgrade` works against the dev database, and v1's containers and volumes are untouched (checked before and after).
- A review of the diff finds no secrets, `.env` or data files committed.
- `docs/stages/B0-retro.md` is written, and it feeds the B1 plan.
