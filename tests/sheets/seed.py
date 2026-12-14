"""A synthetic paper for the sheet-rollup and API tests (neutral text, no ICAI material).

Paper 1 has three chapters. C1 holds four units ("Ind AS 7" ... "Ind AS 12"), each with topics;
C2 has no units (the chapter is its own sheet); C3 has one unit. Two exam attempts tag leaves at
every level, so each rung of the rollup has a case.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis.slots import rebuild_slots
from castudy.concepts.models import EDITION
from castudy.db.models import (
    Concept,
    Document,
    DocumentPage,
    ExaminerComment,
    Item,
    ItemConcept,
    Sheet,
    SheetBlock,
    SheetCite,
    SourceItem,
)
from castudy.sheets.views import source_signature
from castudy.testing.concepts import sha
from tests.analysis.exam_seed import Q, add_exam

ATTEMPTS = ("2025-05", "2026-01")


@dataclass
class World:
    concepts: dict[str, int]
    material: dict[str, int]  # "A" / "B" -> study-material document id
    exams: dict[str, int] = field(default_factory=dict)  # attempt -> document id
    items: dict[tuple[str, str], int] = field(default_factory=dict)  # (attempt, "Q2(a)") -> id


def _document(session: Session, name: str, pages: int) -> Document:
    source = SourceItem(
        url=f"https://example.test/{name}.pdf",
        listing_url="https://example.test/",
        category="study_material",
        title=name,
        paper=1,
        edition=EDITION,
        status="downloaded",
        sha256=sha(name),
        role="combined",
    )
    session.add(source)
    session.flush()
    document = Document(
        sha256=sha(name),
        source_item_id=source.id,
        page_count=pages,
        byte_size=10,
        extract_status="ok",
    )
    session.add(document)
    session.flush()
    return document


def page_text(chapter: int, number: int, leftover: bool = False) -> str:
    """A running head with the folio (and, on some pages, a stale second folio)."""
    stale = f" 9.{number + 3}" if leftover else ""
    return f"Neutral head {chapter}.{number}{stale}\nBody text of page {number}."


def seed_world(session: Session) -> World:
    ids: dict[str, int] = {}
    paths: dict[str, str] = {}
    children: Counter[str | None] = Counter()

    def node(key: str, parent: str | None, kind: str, title: str, **extra: Any) -> None:
        path = key if parent is None else f"{paths[parent]}/{key}"
        children[parent] += 1
        concept = Concept(
            edition=EDITION,
            parent_id=ids[parent] if parent else None,
            path=path,
            depth=path.count("/"),
            ordinal=children[parent],
            paper=1,
            title=title,
            kind=kind,
            source="manual",
            **extra,
        )
        session.add(concept)
        session.flush()
        ids[key] = concept.id
        paths[key] = path

    material = {
        "A": _document(session, "material-a", 24).id,
        "B": _document(session, "material-b", 10).id,
    }
    for name, pages, chapter in (("A", 24, 1), ("B", 10, 2)):
        for number in range(1, pages + 1):
            text = page_text(chapter, number, leftover=number % 2 == 0)
            session.add(
                DocumentPage(
                    document_id=material[name],
                    page_no=number,
                    text=text,
                    source="native",
                    chars=len(text),
                )
            )
    a, b = material["A"], material["B"]
    section = {"weightage_section": "P1-I", "weightage_low": 20, "weightage_high": 30}
    node("P1", None, "paper", "Neutral Paper")
    node("C1", "P1", "chapter", "Chapter one", weightage=Decimal(60), **section)
    titles = ("Ind AS 7 Cash flows", "Ind AS 8 Policies", "Ind AS 10 Events", "Ind AS 12 Taxes")
    for index, title in enumerate(titles):
        unit, start = f"C1U{index + 1}", 6 * index + 1
        node(unit, "C1", "unit", title, document_id=a, page_start=start, page_end=start + 5)
        for topic in (1, 2):
            first = start + 3 * (topic - 1)
            node(
                f"{unit}T{topic}", unit, "topic", f"Topic {topic} of {title}",
                document_id=a, page_start=first, page_end=first + 2,
            )  # fmt: skip
    node(
        "C2", "P1", "chapter", "Chapter two", document_id=b, page_start=1, page_end=5,
        weightage=Decimal(30), weightage_section="P1-II", weightage_low=10, weightage_high=20,
    )  # fmt: skip
    node("C2T1", "C2", "topic", "Only topic", document_id=b, page_start=1, page_end=5)
    node("C3", "P1", "chapter", "Chapter three", weightage=Decimal(10), **section)
    node("C3U1", "C3", "unit", "Sole unit", document_id=b, page_start=6, page_end=10)

    world = World(ids, material)
    first = [  # (attempt 1) every rung: tag, citation, comment, manual, unresolved, sole unit
        Q("Q1", children=[Q("(a)", "4", "C1U1T1"), Q("(b)", "3", "C1U2")]),
        Q(
            "Q2",
            children=[
                Q("(a)", "5", "C1", cites=["INDAS:8", "AS:2"]),  # one unit named: U2
                Q("(b)", "6", "C1"),  # the comment phrase: U1
                Q("(c)", "7", "C1"),  # a manual tag: U3
                Q("(d)", "2", "C1"),  # nothing: unresolved
            ],
        ),
        Q("Q3", children=[Q("(a)", "9", "C1", cites=["INDAS:7", "INDAS:8"]), Q("(b)", "8", "C1")]),
        Q("Q4", children=[Q("(a)", "1", "C3"), Q("(b)", "2", "C2T1")]),
    ]
    second = [Q("Q1", children=[Q("(a)", "6", "C1U1T2"), Q("(b)", "2", "C2")])]
    for attempt, paper in zip(ATTEMPTS, (first, second), strict=True):
        world.exams[attempt] = add_exam(session, ids, attempt=attempt, items=paper, max_marks="50")
    for attempt, document_id in world.exams.items():
        by_id = {
            i.id: i for i in session.scalars(select(Item).where(Item.document_id == document_id))
        }
        for item in by_id.values():
            parent = by_id.get(item.parent_item_id) if item.parent_item_id else None
            world.items[(attempt, f"{parent.number if parent else ''}{item.number}")] = item.id

    for number, phrase in (("Q2(b)", "Ind AS 7"), ("Q3(a)", "Ind AS 8")):
        session.add(
            ExaminerComment(
                document_id=world.exams[ATTEMPTS[0]],
                paper=1,
                attempt=ATTEMPTS[0],
                number=number,
                item_id=world.items[(ATTEMPTS[0], number)],
                text=f"Neutral remark on {number}.",
                page_start=1,
                page_end=1,
                topic_phrase=phrase,
            )
        )
    session.add(
        ItemConcept(
            item_id=world.items[(ATTEMPTS[0], "Q2(c)")],
            concept_id=ids["C1U3"],
            method="manual",
            score=1.0,
            is_primary=False,
            evidence={},
            tagger_version="test",
        )
    )
    session.flush()
    rebuild_slots(session, frozenset({1}))
    session.flush()
    return world


def add_sheet(
    session: Session,
    world: World,
    concept: str,
    *,
    status: str = "published",
    sections: int = 2,
    stale: bool = False,
    omitted: list[dict[str, Any]] | None = None,
) -> Sheet:
    """A sheet of `sections` sections, one block each, citing page 3n-2 of material A (and 3)."""
    texts = {
        (world.material["A"], page): session.get_one(DocumentPage, (world.material["A"], page)).text
        for page in {3, *(3 * n - 2 for n in range(1, sections + 1))}
    }
    now = datetime(2026, 12, 14, tzinfo=UTC)
    sheet = Sheet(
        concept_id=world.concepts[concept],
        paper=1,
        edition=EDITION,
        title=f"Sheet for {concept}",
        format_version=1,
        status=status,
        drafted_by="test-drafter",
        verified_by="test-verifier",
        source_signature=("0" * 64) if stale else source_signature(texts),
        checks={
            "sections": [
                {
                    "number": str(n),
                    "title": f"Section {n}",
                    "subtitle": f"About part {n}",
                    "cites": [{"document_id": world.material["A"], "page": 3 * n - 2}],
                }
                for n in range(1, sections + 1)
            ]
        },
        omitted=omitted or [],
        drafted_at=now,
        published_at=now if status == "published" else None,
    )
    session.add(sheet)
    session.flush()
    for n in range(1, sections + 1):
        block = SheetBlock(
            sheet_id=sheet.id,
            ordinal=n,
            section_no=n,
            kind="key_idea",
            body={"kind": "key_idea", "text": f"Neutral idea {n}."},
        )
        session.add(block)
        session.flush()
        session.add(
            SheetCite(block_id=block.id, document_id=world.material["A"], page_no=3 * n - 2)
        )
        if n == 1:
            session.add(SheetCite(block_id=block.id, document_id=world.material["A"], page_no=3))
    session.flush()
    return sheet
