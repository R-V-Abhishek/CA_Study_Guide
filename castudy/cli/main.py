"""`caf2` command line."""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from castudy import __version__
from castudy.acquire.client import PoliteClient
from castudy.acquire.download import FetchOutcome, run_fetch
from castudy.acquire.importer import Overrides, import_inbox
from castudy.acquire.models import CATEGORIES
from castudy.acquire.report import build_report, render_text
from castudy.db import migrate
from castudy.settings import get_settings
from castudy.store.blob_store import BlobStore

app = typer.Typer(no_args_is_help=True, help="CA Study Guide 2.0")
db_app = typer.Typer(no_args_is_help=True, help="Database schema commands")
app.add_typer(db_app, name="db")


@app.command()
def version() -> None:
    """Print the castudy version."""
    typer.echo(__version__)


@db_app.command("upgrade")
def db_upgrade(revision: str = typer.Argument("head")) -> None:
    """Apply migrations up to REVISION (default: head)."""
    migrate.upgrade(get_settings().database_url, revision)
    typer.echo(f"Database upgraded to {revision}")


@contextmanager
def _session(database_url: str) -> Iterator[Session]:
    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def _check_categories(categories: list[str] | None) -> list[str] | None:
    if not categories:
        return None
    unknown = sorted(set(categories) - set(CATEGORIES))
    if unknown:
        raise typer.BadParameter(
            f"unknown {', '.join(unknown)}; choose from {', '.join(CATEGORIES)}",
            param_hint="--category",
        )
    return categories


@app.command()
def fetch(
    discover_only: Annotated[
        bool, typer.Option("--discover-only", help="Only update the manifest.")
    ] = False,
    category: Annotated[
        list[str] | None,
        typer.Option("--category", help="Limit the manifest update and downloads (repeatable)."),
    ] = None,
    limit: Annotated[int | None, typer.Option("--limit", min=0, help="Cap file requests.")] = None,
    recheck: Annotated[
        bool,
        typer.Option("--recheck", help="Also re-check files already held (304s; ~20 min)."),
    ] = False,
    saved_page: Annotated[
        list[Path] | None,
        typer.Option("--saved-page", exists=True, dir_okay=False, help="Owner-saved page."),
    ] = None,
) -> None:
    """Discover ICAI publications, update the manifest and download in-scope files.

    This is the only command that touches the network (ICAI, through one polite client).
    """
    categories = _check_categories(category)
    settings = get_settings()
    trigger = " ".join(
        [
            "caf2 fetch",
            *(["--discover-only"] if discover_only else []),
            *(f"--category {name}" for name in categories or ()),
            *([f"--limit {limit}"] if limit is not None else []),
            *(["--recheck"] if recheck else []),
            *(f"--saved-page {path.name}" for path in saved_page or ()),
        ]
    )
    with PoliteClient() as client, _session(settings.database_url) as session:
        try:
            outcome = run_fetch(
                client,
                session,
                BlobStore(settings.blob_root),
                trigger=trigger,
                discover_only=discover_only,
                categories=categories,
                limit=limit,
                recheck=recheck,
                saved_pages=saved_page or (),
            )
        except NotImplementedError as exc:
            typer.echo(f"Cannot read saved page: {exc}. See docs/owner/mtp-access.md.", err=True)
            raise typer.Exit(2) from exc
    typer.echo(fetch_summary(outcome))


def fetch_summary(outcome: FetchOutcome) -> str:
    found = outcome.discovery
    lines = [
        f"Run {outcome.run_id} {outcome.status}: {len(found.pages)} pages,"
        f" {len(found.unrouted)} unrouted, {len(found.page_errors)} page errors,"
        f" {len(found.links)} links, {found.rows_inserted} rows inserted,"
        f" {found.rows_changed} rows changed, {len(found.conflicts)} conflicts",
    ]
    if outcome.downloads is not None:
        got = outcome.downloads
        lines.append(
            f"Downloads: {got.new} new, {got.changed} changed, {got.unchanged} unchanged,"
            f" {got.not_modified} not modified, {len(got.failed)} failed"
        )
    lines += [f"  page error: {error.url}: {error.error}" for error in found.page_errors]
    return "\n".join(lines)


@app.command()
def status(
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead.")] = False,
) -> None:
    """Print the completeness report (database only, no network)."""
    with _session(get_settings().database_url) as session:
        report = build_report(session)
    if as_json:
        typer.echo(json.dumps(report.as_json(), indent=2, ensure_ascii=False))
    else:
        typer.echo(render_text(report), nl=False)


@app.command("import")
def import_(
    inbox: Annotated[
        Path | None, typer.Option("--inbox", help="Default: settings inbox_root.")
    ] = None,
    paper: Annotated[int | None, typer.Option("--paper", min=1, max=6)] = None,
    series: Annotated[int | None, typer.Option("--series", min=1, max=2)] = None,
    attempt: Annotated[str | None, typer.Option("--attempt", help="YYYY-MM")] = None,
    role: Annotated[str | None, typer.Option("--role", help="question or answer")] = None,
) -> None:
    """Import MTP PDFs the owner downloaded into the inbox (docs/owner/mtp-access.md)."""
    if attempt is not None and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", attempt):
        raise typer.BadParameter("expected YYYY-MM", param_hint="--attempt")
    if role not in (None, "question", "answer"):
        raise typer.BadParameter("expected question or answer", param_hint="--role")
    settings = get_settings()
    folder = inbox or settings.inbox_root
    if not folder.is_dir():
        raise typer.BadParameter(f"{folder} is not a directory", param_hint="--inbox")
    overrides = Overrides(
        paper=paper,
        series=2 if series == 2 else 1 if series == 1 else None,
        attempt=attempt,
        role="answer" if role == "answer" else "question" if role == "question" else None,
    )
    with _session(settings.database_url) as session:
        result = import_inbox(session, BlobStore(settings.blob_root), folder, overrides)
    typer.echo(
        f"Imported {len(result.imported)}, already imported {len(result.already)},"
        f" unresolved {len(result.unresolved)}, invalid {len(result.invalid)}"
    )
    for name in result.imported:
        typer.echo(f"  imported: {name}")
    for name in result.already:
        typer.echo(f"  already imported (no-op): {name}")
    for name, missing in result.unresolved.items():
        typer.echo(f"  left in inbox, unresolved {', '.join(missing)}: {name}")
    for name, reason in result.invalid.items():
        typer.echo(f"  left in inbox, invalid: {name}: {reason}")
