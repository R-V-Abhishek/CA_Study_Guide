from alembic import context
from sqlalchemy import create_engine, text

from castudy.db.migrate import include_name
from castudy.db.models import SCHEMA, Base

config = context.config


def run_migrations_online() -> None:
    engine = create_engine(config.get_main_option("sqlalchemy.url") or "")
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_schemas=True,
            version_table_schema=SCHEMA,
            include_name=include_name,
        )
        context.run_migrations()
    engine.dispose()


run_migrations_online()
