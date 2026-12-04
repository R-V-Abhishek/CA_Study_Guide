"""End-to-end: generated PDFs (no ICAI text) → caf2 extract → items, pages, outcomes."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.db.models import Document, DocumentPage, Item, SourceItem
from castudy.extract import process, run
from castudy.extract.models import ExtractedItem, ExtractionResult, ExtractionUnit, PageSpan
from castudy.extract.registry import Extractor, UnitPages
from castudy.store.blob_store import BlobStore

VERSION = {"v": "1"}
ITEMS = {"n": 3}


def fake_rtp(unit: ExtractionUnit, pages: UnitPages) -> ExtractionResult:
    """Q1..Qn, one per page line that starts with 'Question'."""
    lines = [ln for ln in pages["primary"][0].body if ln.text.startswith("Question")]
    items = tuple(
        ExtractedItem(
            kind="question",
            number=f"Q{i}",
            question=PageSpan(start=1, end=1),
            answer=PageSpan(start=2, end=2),
            marks=Decimal(5),
            question_text=line.text,
            answer_text="Answer text.",
        )
        for i, line in enumerate(lines[: ITEMS["n"]], start=1)
    )
    return ExtractionResult(unit_key=unit.key, extractor="fake", version=VERSION["v"], items=items)


def _get_extractor(family: str) -> Extractor:
    if family == "rtp":
        return Extractor("fake", VERSION["v"], fake_rtp)
    from castudy.extract.registry import get_extractor

    return get_extractor(family)


def _pdf(*pages: str) -> bytes:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    for text in pages:
        page = doc.new_page()  # type: ignore[no-untyped-call]
        page.insert_text((72, 100), text, fontsize=11)  # type: ignore[no-untyped-call]
    data: bytes = doc.tobytes()  # type: ignore[no-untyped-call]
    return data


@pytest.fixture
def world(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    monkeypatch.setattr(process, "get_extractor", _get_extractor)
    monkeypatch.setattr(run, "get_extractor", _get_extractor)
    VERSION["v"], ITEMS["n"] = "1", 3
    store = BlobStore(tmp_path / "blobs")
    files = {
        "rtp": _pdf(
            "Question 1 about tax.\nQuestion 2 about audit.\nQuestion 3 about law.",
            "Answers follow here for every question.",
        ),
        "syllabus": _pdf("Syllabus text for the paper, page text only."),
    }
    with Session(engine) as session:
        for i, (category, data) in enumerate(files.items(), start=1):
            sha = store.put(data)
            source = SourceItem(
                url=f"https://example.test/{i}.pdf",
                listing_url="https://example.test/",
                category=category,
                title=category,
                paper=4 if category == "rtp" else None,
                attempt="2026-11",
                role="combined" if category == "rtp" else "reference",
                status="downloaded",
                sha256=sha,
            )
            session.add(source)
            session.flush()
            session.add(
                Document(
                    sha256=sha,
                    source_item_id=source.id,
                    page_count=2 if category == "rtp" else 1,
                    byte_size=len(data),
                )
            )
        session.commit()
        yield session


def _extract(session: Session, tmp_path: Path, **kw: object) -> run.ExtractOutcome:
    return run.run_extract(
        session,
        blob_root=tmp_path / "blobs",
        cache_root=tmp_path / "cache",
        trigger="test",
        jobs=1,
        **kw,
    )  # type: ignore[arg-type]


def test_extract_fills_pages_items_and_outcomes(world: Session, tmp_path: Path) -> None:
    out = _extract(world, tmp_path)
    assert out.units == 2 and out.inserted == 3 and out.published == 3
    statuses = dict(world.execute(select(Document.page_count, Document.extract_status)).all())
    assert statuses == {2: "ok", 1: "excluded"}
    assert world.scalar(select(Document.extract_note).where(Document.page_count == 1)) == (
        "syllabus: page text only"
    )
    assert world.query(DocumentPage).count() == 3
    assert (tmp_path / "cache" / "vocabulary.txt").exists()


def test_rerun_changes_nothing_and_keeps_ids(world: Session, tmp_path: Path) -> None:
    _extract(world, tmp_path)
    ids = sorted(world.scalars(select(Item.id)))
    again = _extract(world, tmp_path)
    assert again.units == 0 and again.skipped == 2
    forced = _extract(world, tmp_path, force=True)
    assert forced.inserted == forced.updated == 0 and forced.unchanged == 3
    assert sorted(world.scalars(select(Item.id))) == ids


def test_version_bump_reextracts_only_its_family_and_reports_vanished(
    world: Session, tmp_path: Path
) -> None:
    _extract(world, tmp_path)
    ids = dict(world.execute(select(Item.number, Item.id)).all())
    VERSION["v"], ITEMS["n"] = "2", 2
    out = _extract(world, tmp_path)
    assert out.units == 1 and out.skipped == 1
    assert len(out.deleted) == 1 and ":Q3#" in out.deleted[0]
    assert dict(world.execute(select(Item.number, Item.id)).all()) == {
        "Q1": ids["Q1"],
        "Q2": ids["Q2"],
    }
