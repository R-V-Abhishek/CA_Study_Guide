"""Alembic entry points used by the CLI and tests."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from castudy.db.models import SCHEMA

MIGRATIONS = Path(__file__).parent / "migrations"


def include_name(name: str | None, type_: str, _parent: object) -> bool:
    """Compare only our schema, and never treat Alembic's own table as a model."""
    if type_ == "schema":
        return name == SCHEMA
    return not (type_ == "table" and name == "alembic_version")


def alembic_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def upgrade(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)


def downgrade(database_url: str, revision: str) -> None:
    command.downgrade(alembic_config(database_url), revision)
