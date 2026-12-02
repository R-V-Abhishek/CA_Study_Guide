from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text

from castudy.testing.pg_sandbox import PostgresSandbox


@pytest.fixture(scope="session")
def pg() -> Iterator[PostgresSandbox]:
    with PostgresSandbox("tests") as sandbox:
        yield sandbox


@pytest.fixture
def database_url(pg: PostgresSandbox, request: pytest.FixtureRequest) -> Iterator[str]:
    """A fresh, empty database per test inside the shared sandbox."""
    name = f"t_{abs(hash(request.node.nodeid)) % 10**12}"
    admin = create_engine(pg.url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    yield pg.url(name).render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    from castudy.db.migrate import upgrade

    upgrade(database_url)
    eng = create_engine(database_url)
    yield eng
    eng.dispose()
