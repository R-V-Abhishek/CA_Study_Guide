"""The server Playwright tests run against (F0): a disposable seeded Postgres plus the built app.

    uv run python -m castudy.testing.browser_server --dist web/dist-test --port 8765

It never reads `.env` and never touches the dev database or `data/`: the database is a fresh
`PostgresSandbox` container, migrated and seeded with `seed_browser`, removed on exit
(SIGINT or SIGTERM); blobs and page renders live in a temporary directory removed with it.
Auth0 is not configured, so only the dev sign-in works.
"""

import signal
import tempfile
import time
from pathlib import Path
from types import FrameType
from typing import Annotated

import typer
import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from castudy.api.app import create_app
from castudy.db.migrate import upgrade
from castudy.settings import Settings
from castudy.testing.browser_seed import seed_browser
from castudy.testing.pg_sandbox import PostgresSandbox


def _exit_on_sigterm(signum: int, _frame: FrameType | None) -> None:
    # uvicorn shuts down gracefully, then re-raises the signal it caught; exiting by exception
    # (not the default handler) lets `PostgresSandbox.__exit__` remove the container.
    raise SystemExit(128 + signum)


def main(
    dist: Annotated[Path, typer.Option(help="Built web app to serve.")] = Path("web/dist-test"),
    port: Annotated[int, typer.Option(help="Port on 127.0.0.1.")] = 8765,
) -> None:
    started = time.monotonic()
    signal.signal(signal.SIGTERM, _exit_on_sigterm)
    if not (dist / "index.html").is_file():
        raise typer.BadParameter(f"{dist}/index.html not found; run `pnpm build:test` in web/")
    with PostgresSandbox("f0-browser") as pg, tempfile.TemporaryDirectory() as tmp:
        url = pg.url().render_as_string(hide_password=False)
        upgrade(url)
        engine = create_engine(url)
        blob_root, cache_root = Path(tmp) / "blobs", Path(tmp) / "cache"
        with Session(engine) as session:
            seed_browser(session, blob_root)
            session.commit()
        base = f"http://127.0.0.1:{port}"
        settings = Settings(  # type: ignore[call-arg]
            _env_file=None,
            env="test",
            database_url=url,
            public_base_url=base,
            web_dist=dist.resolve(),
            blob_root=blob_root,
            cache_root=cache_root,
        )
        app = create_app(settings, engine)
        typer.echo(f"browser server ready on {base} in {time.monotonic() - started:.1f}s")
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    typer.run(main)
