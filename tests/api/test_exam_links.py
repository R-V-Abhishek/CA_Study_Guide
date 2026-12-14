"""A1 lane B endpoints: exam links per item and RTP/MTP overlap per paper (synthetic seeds)."""

from datetime import UTC, datetime
from decimal import Decimal
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.analysis.common import ANALYSE_TRIGGER, LINK_METHOD, RULE_VERSION
from castudy.db.models import (
    Document,
    ExamMark,
    ExamSlot,
    IngestRun,
    Item,
    ItemLink,
    SourceItem,
)
from castudy.testing.api import Seed

API = "/api"
_ids = count(1)


def exam_paper(session: Session, paper: int, attempt: str) -> int:
    n = 9000 + next(_ids)
    source = SourceItem(
        url=f"https://example.test/exam{n}.pdf",
        listing_url="https://example.test/",
        category="suggested_answer",
        title=f"Suggested answers {attempt}",
        paper=paper,
        attempt=attempt,
        status="downloaded",
        sha256=f"{n:064x}",
        role="answer",
    )
    session.add(source)
    session.flush()
    doc = Document(
        sha256=source.sha256,
        source_item_id=source.id,
        page_count=3,
        byte_size=10,
        extract_status="ok",
    )
    session.add(doc)
    session.flush()
    return doc.id


def exam_item(
    session: Session,
    document: int,
    number: str,
    text: str = "Question text",
    parent: int | None = None,
) -> int:
    item = Item(
        document_id=document,
        parent_item_id=parent,
        kind="question",
        number=number,
        ordinal=next(_ids),
        page_start=1,
        page_end=1,
        question_text=text,
        status="published",
    )
    session.add(item)
    session.flush()
    return item.id


def exam_mark(
    session: Session, document: int, paper: int, attempt: str, chapter: int, marks: str
) -> None:
    item = exam_item(session, document, f"Q{next(_ids)}")
    slot = ExamSlot(
        document_id=document,
        paper=paper,
        attempt=attempt,
        number=f"Q{next(_ids)}",
        ordinal=next(_ids),
        item_id=item,
        marks=Decimal(marks),
        kind="descriptive",
    )
    session.add(slot)
    session.flush()
    session.add(
        ExamMark(
            slot_id=slot.id,
            item_id=item,
            concept_id=chapter,
            chapter_id=chapter,
            marks=Decimal(marks),
            rule_version=RULE_VERSION,
        )
    )


def link(session: Session, item: int, other: int, kind: str, score: float) -> None:
    session.add(
        ItemLink(item_id=item, other_item_id=other, kind=kind, score=score, method=LINK_METHOD)
    )


def test_item_exam_links_both_directions(client: TestClient, engine: Engine, seed: Seed) -> None:
    with Session(engine) as s:
        doc_a = exam_paper(s, 1, "2026-05")
        doc_b = exam_paper(s, 1, "2026-11")
        first = exam_item(s, doc_a, "(a)", parent=exam_item(s, doc_a, "Q3"))
        later = exam_item(s, doc_b, "Q4")
        practice = seed.items["mtp_q1"]
        link(s, practice, first, "asked_in_exam", 0.8)
        link(s, later, first, "repeat_of", 0.45)
        link(s, seed.items["mtp_q3"], first, "similar", 0.2)
        s.add(
            IngestRun(
                trigger=ANALYSE_TRIGGER,
                status="succeeded",
                report={},
                started_at=datetime(2026, 12, 1, tzinfo=UTC),
                finished_at=datetime(2026, 12, 1, 0, 1, tzinfo=UTC),
            )
        )
        s.commit()

    body = client.get(f"{API}/items/{practice}/exam-links").json()
    assert body["item_id"] == practice
    assert body["n"] == 1
    assert body["rule_version"] == RULE_VERSION
    assert body["generated_at"] is not None
    (only,) = body["links"]
    assert only["kind"] == "asked_in_exam"
    assert only["direction"] == "exam"
    assert only["item_id"] == first
    assert only["number"] == "Q3(a)"
    assert only["score"] == pytest.approx(0.8)
    assert only["document"]["id"] == doc_a
    assert only["document"]["attempt"] == "2026-05"

    exam = client.get(f"{API}/items/{first}/exam-links").json()
    assert [(x["kind"], x["direction"], x["item_id"]) for x in exam["links"]] == [
        ("asked_in_exam", "practice", practice),
        ("repeat_of", "practice", later),
        ("similar", "practice", seed.items["mtp_q3"]),
    ]
    assert [x["score"] for x in exam["links"]] == sorted(
        (x["score"] for x in exam["links"]), reverse=True
    )

    # the later exam item sits on both sides of the chain
    chain = client.get(f"{API}/items/{later}/exam-links").json()
    assert [(x["kind"], x["direction"]) for x in chain["links"]] == [("repeat_of", "exam")]


def test_item_without_links_and_unknown_item(client: TestClient, seed: Seed) -> None:
    body = client.get(f"{API}/items/{seed.items['mcq1']}/exam-links").json()
    assert body["n"] == 0 and body["links"] == [] and body["generated_at"] is None
    missing = client.get(f"{API}/items/999999/exam-links")
    assert missing.status_code == 404


def test_overlap_by_chapter(client: TestClient, engine: Engine, seed: Seed) -> None:
    c1, c2 = seed.concepts["P1/M1/C1"], seed.concepts["P1/M1/C2"]
    with Session(engine) as s:
        may = exam_paper(s, 1, "2026-05")
        nov = exam_paper(s, 1, "2026-11")
        exam_mark(s, may, 1, "2026-05", c1, "10")
        exam_mark(s, nov, 1, "2026-11", c2, "8")
        exam_mark(s, nov, 1, "2026-11", c1, "0")  # no marks: not examined
        s.commit()

    body = client.get(f"{API}/analysis/papers/1/overlap").json()
    assert body["paper"] == 1 and body["rule_version"] == RULE_VERSION
    rows = {(r["attempt"], r["source"]): r for r in body["rows"]}
    assert body["n"] == 2  # exam attempts held for the paper (contract 4)
    assert len(rows) == 2  # the seed holds RTP and MTP for 2026-11 only
    rtp = rows["2026-11", "rtp"]  # covers C1, which the November exam did not examine
    assert (rtp["covered"], rtp["examined"], rtp["share"]) == (1, 0, 0.0)
    assert rtp["base_rate"] == pytest.approx(0.5)  # C1 was examined in 1 of 2 attempts
    mtp = rows["2026-11", "mtp"]  # covers C1 and C2; November examined C2
    assert (mtp["covered"], mtp["examined"], mtp["share"]) == (2, 1, 0.5)
    assert mtp["base_rate"] == pytest.approx(0.5)

    chapters = {c["chapter"]["id"]: c for c in body["chapters"]}
    assert set(chapters) >= {c1, c2}
    assert all(
        c["chapter"]["kind"] == "chapter" and c["chapter"]["paper"] == 1 for c in chapters.values()
    )
    assert chapters[c1]["base_rate"] == pytest.approx(0.5)
    assert (chapters[c1]["rtp_covered"], chapters[c1]["rtp_examined"]) == (1, 0)
    assert (chapters[c1]["mtp_covered"], chapters[c1]["mtp_examined"]) == (1, 0)
    assert (chapters[c2]["rtp_covered"], chapters[c2]["rtp_examined"]) == (0, 0)
    assert (chapters[c2]["mtp_covered"], chapters[c2]["mtp_examined"]) == (1, 1)


def test_overlap_without_exams_or_unknown_paper(client: TestClient, seed: Seed) -> None:
    empty = client.get(f"{API}/analysis/papers/1/overlap").json()
    assert empty["rows"] == [] and empty["n"] == 0
    assert all(c["base_rate"] == 0.0 for c in empty["chapters"])
    assert client.get(f"{API}/analysis/papers/7/overlap").status_code == 422
