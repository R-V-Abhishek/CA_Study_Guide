"""R1 contract 4 step 1: the brief a drafter works from (invented unit, no ICAI text)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.sheets.brief import (
    BriefError,
    build_brief,
    parse_pages,
    resolve_concept,
    write_brief,
)
from tests.sheets.unit_seed import Seed, add_unit


@pytest.fixture
def unit(engine: Engine) -> Iterator[tuple[Session, Seed]]:
    with Session(engine) as session:
        seed = add_unit(session)
        session.commit()
        yield session, seed


def test_a_concept_resolves_by_id_or_path(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    assert resolve_concept(session, "P1/C1/U1").id == seed.concept_id
    assert resolve_concept(session, str(seed.concept_id)).path == "P1/C1/U1"
    with pytest.raises(BriefError):
        resolve_concept(session, "P1/C9")


def test_the_brief_has_pages_topics_and_unit_level_exam_history(
    unit: tuple[Session, Seed],
) -> None:
    session, seed = unit
    brief, text = build_brief(session, resolve_concept(session, "P1/C1/U1"))
    assert brief["unit"]["document_id"] == seed.document_id
    assert brief["unit"]["pages"] == [1, 5]
    assert [t["title"] for t in brief["topics"] if t["kind"] == "topic"] == [
        "Topic T1",
        "Topic T2",
        "Topic T3",
    ]
    (mark,) = brief["exam"]
    assert (mark["attempt"], mark["label"], mark["marks"], mark["page"]) == ("2025-05", "Q1", 14, 1)
    assert mark["item_id"] == seed.item_id
    assert brief["budget"] == {"source_pages": 5, "chars": 6000, "a4_pages": 2, "block_chars": 600}
    assert any("25" in rule for rule in brief["rules"])
    assert text.count("=== PAGE ") == 5 and "=== PAGE 6" not in text  # page 6 is another unit


def test_write_brief_makes_the_two_files(unit: tuple[Session, Seed], tmp_path: Path) -> None:
    session, _ = unit
    out = write_brief(session, resolve_concept(session, "P1/C1/U1"), tmp_path)
    assert out == tmp_path / "p1-c1-u1"
    assert json.loads((out / "brief.json").read_text())["unit"]["title"] == "Unit U"
    assert (out / "pages.txt").read_text().startswith("=== PAGE 1 ===")


def test_page_ranges() -> None:
    assert parse_pages("5-7") == [5, 6, 7]
    assert parse_pages("3,7,10-11") == [3, 7, 10, 11]
    with pytest.raises(BriefError):
        parse_pages("9-5")
