from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from castudy.db.migrate import downgrade, include_name, upgrade
from castudy.db.models import SCHEMA, Base

SHA = "a" * 64


def test_migrations_round_trip(database_url: str) -> None:
    upgrade(database_url)
    downgrade(database_url, "base")
    upgrade(database_url)
    engine = create_engine(database_url)
    tables = set(inspect(engine).get_table_names(schema=SCHEMA))
    engine.dispose()
    assert tables == {t.name for t in Base.metadata.sorted_tables} | {"alembic_version"}


def test_models_match_migrations(engine: Engine) -> None:
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "include_schemas": True,
                "include_name": include_name,
            },
        )
        assert compare_metadata(context, Base.metadata) == []


def _insert(engine: Engine, table: str, **values: Any) -> int:
    columns = ", ".join(values)
    params = ", ".join(f":{key}" for key in values)
    with engine.begin() as connection:
        row = connection.execute(
            text(f"INSERT INTO {SCHEMA}.{table} ({columns}) VALUES ({params}) RETURNING id"),
            values,
        ).one()
    return int(row[0])


def _source(engine: Engine, url: str = "https://example.test/a.pdf", **extra: Any) -> int:
    return _insert(
        engine, "source_item", url=url, listing_url="https://example.test/", category="rtp",
        title="RTP", **extra,
    )  # fmt: skip


def test_source_url_unique(engine: Engine) -> None:
    _source(engine)
    with pytest.raises(IntegrityError):
        _source(engine)


def test_downloaded_requires_hash(engine: Engine) -> None:
    with pytest.raises(IntegrityError):
        _source(engine, status="downloaded")
    _source(engine, url="https://example.test/b.pdf", status="downloaded", sha256=SHA)


def test_document_hash_format(engine: Engine) -> None:
    with pytest.raises(IntegrityError):
        _insert(engine, "document", sha256="XYZ", page_count=1, byte_size=1)


def _concept(engine: Engine, path: str, ordinal: int, parent_id: int | None = None) -> int:
    return _insert(
        engine, "concept", edition="2027-05", parent_id=parent_id, path=path,
        depth=path.count("."), ordinal=ordinal, paper=1, title=path, kind="topic",
        source="contents",
    )  # fmt: skip


def test_concept_tree_uniqueness(engine: Engine) -> None:
    root = _concept(engine, "1.", 1)
    _concept(engine, "1.1.", 1, root)
    with pytest.raises(IntegrityError):  # sibling ordinal reused
        _concept(engine, "1.2.", 1, root)
    with pytest.raises(IntegrityError):  # second root with the same ordinal
        _concept(engine, "2.", 1)


def test_published_mcq_needs_options_and_key(engine: Engine) -> None:
    doc = _insert(engine, "document", sha256=SHA, page_count=3, byte_size=10)
    base = dict(document_id=doc, kind="mcq", ordinal=1, page_start=1, page_end=1,
                question_text="Q")  # fmt: skip
    with pytest.raises(IntegrityError):
        _insert(engine, "item", number="1", status="published", **base)
    _insert(engine, "item", number="2", status="attention", **base)


def test_study_log_cascade_and_attempt_rules(engine: Engine) -> None:
    account = _insert(engine, "account", auth_subject="auth0|owner", display_name="Owner")
    concept = _concept(engine, "1.", 1)
    log = dict(account_id=account, concept_id=concept, pass_no=1, day="2026-12-02")
    with pytest.raises(IntegrityError):  # a cascade row must name its root
        _insert(engine, "study_log", via="cascade", **log)
    with pytest.raises(IntegrityError):
        _insert(engine, "study_log", via="direct", **{**log, "pass_no": 5})
    _insert(engine, "study_log", via="direct", **log)

    doc = _insert(engine, "document", sha256=SHA, page_count=1, byte_size=1)
    item = _insert(engine, "item", document_id=doc, kind="question", number="1", ordinal=1,
                   page_start=1, page_end=1, question_text="Q", status="published")  # fmt: skip
    with pytest.raises(IntegrityError):  # neither a grade nor an MCQ choice
        _insert(engine, "attempt", account_id=account, item_id=item)
    _insert(engine, "attempt", account_id=account, item_id=item, grade="partly")


def test_source_item_acquisition_checks(engine: Engine) -> None:
    with pytest.raises(IntegrityError):  # unknown category
        _insert(engine, "source_item", url="https://example.test/c1.pdf",
                listing_url="https://example.test/", category="video", title="x")  # fmt: skip
    with pytest.raises(IntegrityError):  # skipped needs a reason
        _source(engine, url="https://example.test/c2.pdf", status="skipped")
    with pytest.raises(IntegrityError):
        _source(engine, url="https://example.test/c3.pdf", attempt="Nov 2026")
    with pytest.raises(IntegrityError):
        _source(engine, url="https://example.test/c4.pdf", language="fr")
    with pytest.raises(IntegrityError):
        _source(engine, url="https://example.test/c5.pdf", role="answers")
    _source(
        engine, url="https://example.test/c6.pdf", status="skipped", skip_reason="hindi",
        language="hi", role="question", group_no=1, attempt="2026-11", edition="2026-05",
    )  # fmt: skip
