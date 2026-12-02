import hashlib
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.acquire.importer import (
    Overrides,
    identify,
    import_inbox,
    infer_paper,
    infer_role,
    infer_series,
)
from castudy.db.models import Document, SourceItem
from castudy.store.blob_store import BlobStore


def make_pdf(path: Path, *lines: str) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    for n, line in enumerate(lines):
        page.insert_text((72, 72 + 14 * n), line)
    data: bytes = pdf.tobytes()
    path.write_bytes(data)
    return data


@pytest.mark.parametrize(
    ("text", "paper"),
    [
        ("PAPER - 4: DIRECT TAX LAWS AND INTERNATIONAL TAXATION", 4),
        ("Paper 5: Indirect Tax Laws", 5),
        ("INDIRECT TAX LAWS", 5),
        ("Direct Tax Laws & International Taxation", 4),
        ("ADVANCED AUDITING, ASSURANCE AND PROFESSIONAL ETHICS", 3),
        ("Integrated Business Solutions", 6),
        ("Paper 1: Advanced Financial Management", None),  # number and title disagree
        ("Mock Test Paper", None),
    ],
)
def test_infer_paper(text: str, paper: int | None) -> None:
    assert infer_paper(text) == paper


def test_infer_series_and_role() -> None:
    assert infer_series("MOCK TEST PAPER – SERIES II") == 2
    assert infer_series("Series-1") == 1 and infer_series("Series: I") == 1
    assert infer_series("Series I and Series II") is None
    assert infer_role("Test Series: May 2027\nANSWERS") == "answer"
    assert infer_role("Mock Test Paper - Series I: Answers") == "answer"
    assert infer_role("Suggested Answer to Question 1") == "answer"
    assert infer_role("Question 1 is compulsory.\nAnswer any four out of the remaining") == (
        "question"
    )
    assert infer_role("Working notes should form part of the answers.") == "question"


def test_identify_with_overrides() -> None:
    text = "MOCK TEST PAPER SERIES I\nMay 2027 Examination\nPaper 2"
    assert identify(text).missing() == []
    found = identify("Mock test paper", Overrides(paper=3, series=2, attempt="2027-05"))
    assert (found.paper, found.series, found.attempt, found.role) == (3, 2, "2027-05", "question")


def test_import_inbox(engine: Engine, tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    good = make_pdf(
        inbox / "p4-s1-a.pdf",
        "MOCK TEST PAPER - SERIES I",
        "FINAL COURSE: GROUP II",
        "PAPER 4: DIRECT TAX LAWS AND INTERNATIONAL TAXATION",
        "May 2027 Examination",
        "ANSWERS",
    )
    make_pdf(inbox / "unknown.pdf", "Mock Test Paper", "Some content")
    (inbox / "fake.pdf").write_bytes(b"<html>login page</html>")
    (inbox / "notes.txt").write_text("ignored")
    store = BlobStore(tmp_path / "blobs")

    with Session(engine) as session:
        result = import_inbox(session, store, inbox)
    assert result.imported == ["p4-s1-a.pdf"]
    assert result.unresolved == {"unknown.pdf": ["paper", "series", "attempt"]}
    assert "not a PDF" in result.invalid["fake.pdf"]
    assert sorted(p.name for p in inbox.iterdir()) == [
        "done", "fake.pdf", "notes.txt", "unknown.pdf",
    ]  # fmt: skip
    assert (inbox / "done" / "p4-s1-a.pdf").read_bytes() == good

    sha = hashlib.sha256(good).hexdigest()
    with Session(engine) as session:
        row = session.scalars(select(SourceItem)).one()
        assert row.url == f"import:sha256:{sha}"
        assert row.listing_url == "owner-import:p4-s1-a.pdf"
        assert (row.category, row.status, row.language) == ("mtp", "downloaded", "en")
        assert (row.paper, row.attempt, row.part, row.role) == (4, "2027-05", "S1", "answer")
        doc = session.scalars(select(Document)).one()
        assert (doc.sha256, doc.source_item_id, doc.page_count) == (sha, row.id, 1)
    assert store.read(sha) == good

    # same bytes again: a no-op; the flags resolve the unknown file
    (inbox / "copy.pdf").write_bytes(good)
    overrides = Overrides(paper=2, series=2, attempt="2027-05", role="question")
    with Session(engine) as session:
        again = import_inbox(session, store, inbox, overrides)
        assert again.already == ["copy.pdf"] and again.imported == ["unknown.pdf"]
        rows = session.scalars(select(SourceItem).order_by(SourceItem.id)).all()
        assert [(r.paper, r.part, r.role) for r in rows] == [
            (4, "S1", "answer"),
            (2, "S2", "question"),
        ]
    assert sorted(p.name for p in (inbox / "done").iterdir()) == [
        "copy.pdf", "p4-s1-a.pdf", "unknown.pdf",
    ]  # fmt: skip
