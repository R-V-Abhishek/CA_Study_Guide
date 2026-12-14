"""Printed folios (R1 S6) on synthetic page texts."""

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.db.models import DocumentPage
from castudy.sheets import folio
from castudy.sheets.folio import derive_folios, document_folios, tokens
from tests.sheets.seed import seed_world


def test_tokens_are_chapter_and_number_pairs() -> None:
    assert tokens("HEAD 7 5.64 2.64 FINANCIAL") == [(5, 64), (2, 64)]
    assert tokens("version 1.2.3 and 4.5.6") == []
    assert tokens("no folio here") == []


def test_the_sequence_wins_over_a_leftover_second_folio() -> None:
    pages = {
        18: "UNIT TITLE 5.61 6.61",
        19: "5.62 2.62 BOOK",
        20: "UNIT TITLE 5.63 6.63",
        21: "5.64 2.64 BOOK",
    }
    assert derive_folios(pages) == {18: "5.61", 19: "5.62", 20: "5.63", 21: "5.64"}


def test_a_wrapped_running_head_reads_its_second_line() -> None:
    pages = {p: f"LONG CHAPTER NAME\nCONTINUED   13.{p + 57}" for p in (16, 18, 20)}
    pages |= {p: f"13.{p + 57} BOOK\n{p}" for p in (17, 19)}
    assert derive_folios(pages) == {p: f"13.{p + 57}" for p in range(16, 21)}


def test_pages_without_a_supported_sequence_are_null() -> None:
    pages = {
        1: "COVER",
        2: "lone 3.9",  # nothing else agrees with it
        3: "text 4.1",
        4: "text 4.2",
        5: "text 4.3 and 4.9",  # the 4.9 token has no company
    }
    assert derive_folios(pages) == {1: None, 2: None, 3: "4.1", 4: "4.2", 5: "4.3"}


def test_a_tie_between_sequences_is_null() -> None:
    pages = {1: "x 1.1 2.1", 2: "x 1.2 2.2"}  # both sequences hold on both pages
    assert derive_folios(pages) == {1: None, 2: None}


def test_numbering_may_restart_inside_a_document() -> None:
    pages = {1: "A 1.1", 2: "A 1.2", 3: "A 1.3", 4: "Annexure 7.1", 5: "Annexure 7.2"}
    assert derive_folios(pages) == {1: "1.1", 2: "1.2", 3: "1.3", 4: "7.1", 5: "7.2"}


def test_document_folios_reads_the_database_and_caches(engine: Engine) -> None:
    folio.clear_cache()
    with Session(engine) as session:
        world = seed_world(session)
        a = world.material["A"]
        found = document_folios(session, {a})[a]
        assert found[1] == "1.1" and found[2] == "1.2" and found[24] == "1.24"
        # unchanged page rows (same count and characters): the cached folios are served
        text = session.get_one(DocumentPage, (a, 2)).text
        session.query(DocumentPage).filter_by(document_id=a, page_no=2).update(
            {"text": "x" * len(text)}
        )
        assert document_folios(session, {a})[a][2] == "1.2"
        # a re-extraction changes the characters: the folios are derived again
        session.query(DocumentPage).filter_by(document_id=a, page_no=2).update({"chars": 1})
        assert document_folios(session, {a})[a][2] is None
        assert document_folios(session, set()) == {}
