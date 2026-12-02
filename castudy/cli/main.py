"""`caf2` command line."""

import typer

from castudy import __version__
from castudy.db import migrate
from castudy.settings import get_settings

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
