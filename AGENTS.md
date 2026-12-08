# Repository instructions for coding agents

CA Study Guide 2.0 is a deterministic ICAI content pipeline and study tracker for CA Final. The approved design is in
[docs/2.0-plan.md](docs/2.0-plan.md). Before editing, read it, [docs/stages/README.md](docs/stages/README.md) (stage status, how to start a session, environment notes), and the current stage's plan.

## Stage protocol (every stage)
1. Write a retro of the previous stage: `docs/stages/<id>-retro.md`.
2. Write a detailed plan from that retro, `docs/stages/<id>-plan.md`, covering:
   - scope and non-goals
   - contracts first
   - parallel lanes
   - exit criteria
   - an uncertainty register (unknown → risk → resolution → fallback → owner decision?)
3. Run spikes for the top uncertainties, then update the plan.
4. Get the owner's approval of the plan before building.
5. Build in parallel lanes. Each lane is a subagent in its own git worktree, works only on its own files and codes against frozen contracts. One integrator reviews, merges sequentially, and reruns all checks after each merge.
6. Verify the exit criteria, then make a checkpoint commit or PR.

## Principles
- **No LLM produces content,** with one exception. Extraction and tagging are deterministic, and LLMs may only audit samples at development or ingest time. The exception is **revision sheets** (stage R1, owner decision 2026-12-08): agents draft them at development time, never in the running app. Every block cites its source pages, every sheet is checked against those pages, and the app labels sheets as drafted.
- **Every published item passes the automated checks;** failures go to the "needs attention" list. Golden-set fixtures are regression tests: never weaken or delete one to make a change pass.
- **Source files are immutable** and addressed by SHA-256 (`castudy/store`). Always keep the link from an item to its source page.
- **Never take passwords, session cookies or tokens, even with permission.** For login-gated files (MTPs), follow [docs/owner/mtp-access.md](docs/owner/mtp-access.md).
- **ICAI material stays private** (the repo is public): never commit PDFs or downloaded data (`data/` and `*.pdf` are ignored).
- **ICAI traffic goes through one shared rate limiter.** Downloads only run when the owner triggers them.

## Commands
```sh
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy castudy
uv run pytest -q              # starts disposable postgres:16 containers (needs Docker/Colima)
docker compose up -d db       # dev database on 127.0.0.1:55432 (project "castudy2")
uv run caf2 db upgrade
```

## Conventions
- Use Python 3.12 and `uv` only: no pip, no `from __future__`.
- Use modern type hints; mypy runs in strict mode.
- Use Typer for the CLI.
- Schema changes are new Alembic migrations in `castudy/db/migrations/versions/`. Released migrations are never edited.
- `tests/test_schema.py` must keep the models and migrations identical.
- Use the personal Git identity and Conventional Commits. 2.0 lives on branch `v2` of `R-V-Abhishek/CA_Study_Guide`; stage work uses plain descriptive branch names (no `codex/` prefix) merged into `v2`. `main` stays v1 until the final merge.
- v1 lives in `/Users/rva/Projects/CA_Study_Guide` and stays frozen and in production until cutover (stage D1). Never modify its data, containers or volumes from this repo.
