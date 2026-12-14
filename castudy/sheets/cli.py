"""`caf2 sheets ...` (R1). Signatures are frozen in L0; lane A fills the bodies."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from castudy.settings import get_settings
from castudy.sheets.brief import (
    BriefError,
    parse_pages,
    render_pages,
    resolve_concept,
    write_brief,
)
from castudy.sheets.checks import Verdicts, run_checks
from castudy.sheets.load import LoadError, load_sheet, render_status, status_rows
from castudy.sheets.schema import export_json_schema

SCHEMA_FILE = Path(__file__).parents[2] / "docs" / "sheets" / "sheet.schema.json"

app = typer.Typer(no_args_is_help=True, help="Revision sheets (R1)")


@contextmanager
def _session() -> Iterator[Session]:
    engine = create_engine(get_settings().database_url)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except (BriefError, LoadError, ValueError, OSError) as exc:
        typer.echo(f"sheets: {exc}", err=True)
        raise typer.Exit(1) from exc


def _read_verdicts(path: Path | None) -> Verdicts | None:
    if path is None:
        return None
    try:
        return Verdicts.model_validate_json(path.read_text())
    except ValidationError as exc:
        typer.echo(f"sheets: {path} is not a verdicts file: {exc}", err=True)
        raise typer.Exit(1) from exc


def render_schema() -> str:
    return json.dumps(export_json_schema(), indent=2, sort_keys=True) + "\n"


@app.command()
def schema(
    write: Annotated[
        bool, typer.Option("--write", help="Rewrite docs/sheets/sheet.schema.json.")
    ] = False,
) -> None:
    """Print the JSON Schema of a sheet file (no ICAI text in it)."""
    text = render_schema()
    if write:
        SCHEMA_FILE.write_text(text)
        typer.echo(f"Wrote {SCHEMA_FILE}")
    else:
        typer.echo(text, nl=False)


@app.command()
def brief(
    concept: Annotated[
        str, typer.Argument(help="Concept id or path of the unit, e.g. P1/M3/C8/U2.")
    ],
) -> None:
    """Write data/sheets/briefs/<slug>/: page text, topic tree, exam history, comments, rules."""
    with _errors(), _session() as session:
        out = write_brief(session, resolve_concept(session, concept))
    typer.echo(f"Wrote {out}/brief.json and pages.txt")


@app.command()
def render(
    concept: Annotated[str, typer.Argument(help="Concept id or path of the unit.")],
    pages: Annotated[str, typer.Option(help="File pages, e.g. 5-9 or 3,7,10-11.")],
    document: Annotated[
        int | None, typer.Option(help="Needed when the unit has several files.")
    ] = None,
) -> None:
    """Render pages to PNG in data/sheets/briefs/<slug>/renders/ (for the drafter and verifier)."""
    settings = get_settings()
    with _errors(), _session() as session:
        written = render_pages(
            session,
            resolve_concept(session, concept),
            parse_pages(pages),
            settings.blob_root,
            settings.cache_root,
            document,
        )
    typer.echo(f"Wrote {len(written)} renders to {written[0].parent}" if written else "No pages")


@app.command()
def check(
    sheet_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    verdicts: Annotated[
        Path | None,
        typer.Option("--verdicts", help="Verdicts (JSON): computed_ok blocks relax K3."),
    ] = None,
    report: Annotated[Path | None, typer.Option(help="Write the JSON report here.")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print the JSON report only.")] = False,
) -> None:
    """Run checks K1-K7 on a draft; exit 1 when any fails."""
    with _errors(), _session() as session:
        result, _ = run_checks(session, sheet_file.read_text(), _read_verdicts(verdicts))
    payload = json.dumps(result.to_json(), indent=1, ensure_ascii=False)
    if report is not None:
        report.write_text(payload + "\n")
    typer.echo(payload if as_json else result.summary())
    if not result.passed:
        raise typer.Exit(1)


@app.command()
def load(
    sheet_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    verdicts: Annotated[
        Path | None, typer.Option("--verdicts", help="Verifier and golden-check verdicts (JSON).")
    ] = None,
) -> None:
    """Upsert a draft into the DB; it is published only when every gate passes."""
    with _errors(), _session() as session, session.begin():
        result = load_sheet(session, sheet_file.read_text(), _read_verdicts(verdicts))
    action = "Created" if result.created else "Updated"
    blocks = "blocks replaced" if result.blocks_replaced else "blocks unchanged"
    typer.echo(f"{action} sheet {result.sheet_id}: {result.status} ({blocks})")
    for warning in result.warnings:
        typer.echo(f"WARN {warning}", err=True)
    if result.status != "published":
        typer.echo("Not published yet:")
        for reason in result.unmet:
            typer.echo(f"  - {reason}")


@app.command()
def status(paper: Annotated[int | None, typer.Option(min=1, max=6)] = None) -> None:
    """Per unit: sheet status, blocks, checks, exam marks."""
    with _session() as session:
        typer.echo(render_status(status_rows(session, paper)))
