"""`caf2 sheets ...` (R1). Signatures are frozen in L0; lane A fills the bodies."""

import json
from pathlib import Path
from typing import Annotated

import typer

from castudy.sheets.schema import export_json_schema

SCHEMA_FILE = Path(__file__).parents[2] / "docs" / "sheets" / "sheet.schema.json"

app = typer.Typer(no_args_is_help=True, help="Revision sheets (R1)")


def _not_built(name: str) -> None:
    typer.echo(f"caf2 sheets {name} is not built yet", err=True)
    raise typer.Exit(2)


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
        str, typer.Argument(help="Concept id or path of the unit, e.g. P1/M2/C13/U3.")
    ],
) -> None:
    """Write data/sheets/briefs/<slug>/: page text, topic tree, exam history, comments, rules."""
    _not_built("brief")


@app.command()
def check(
    sheet_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
) -> None:
    """Run checks K1-K7 on a draft; exit 1 when any fails."""
    _not_built("check")


@app.command()
def load(
    sheet_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    verdicts: Annotated[
        Path | None, typer.Option("--verdicts", help="Verifier and golden-check verdicts (JSON).")
    ] = None,
) -> None:
    """Upsert a draft into the DB; it is published only when every gate passes."""
    _not_built("load")


@app.command()
def status(paper: Annotated[int | None, typer.Option(min=1, max=6)] = None) -> None:
    """Per unit: sheet status, blocks, checks, exam marks."""
    _not_built("status")
