"""A neutral invented unit for the sheet-check tests: no ICAI text anywhere.

One paper, one chapter, one unit (document `doc`, pages 1-5 of a 6-page file) with three topics:
T1 pages 1-2, T2 pages 3-4 (examined: 14 marks in one question), T3 page 5. The sixth page of the
file lies outside the unit.
"""

import json
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION
from castudy.db.models import (
    Concept,
    Document,
    DocumentPage,
    ExamMark,
    ExamSlot,
    Item,
)
from castudy.testing.concepts import sha

FIXTURE = Path(__file__).parent / "fixtures" / "neutral_sheet.json"

PAGES = {
    1: (
        "A widget is counted once, when it is made. Widgets are small items that a person or a "
        "press produces. Make, mark and move are the three steps that every widget goes through "
        "before it leaves the shop floor on its way to the stores."
    ),
    2: "Two kinds exist. By hand: a person makes it and it is counted when finished. By machine.",
    3: (
        "Rate of output. A shift made 40 widgets in 8 hours. The rate is widgets divided by "
        "hours. Para 12 says the rate is kept per shift."
    ),
    4: "Record a sale. Cash 100 and Sales 100 are recorded for the same sale. Do not count twice.",
    5: "A closing note on spare parts that the unit mentions only briefly.",
    6: "A page of another unit.",
}


@dataclass
class Seed:
    concept_id: int
    document_id: int
    topics: dict[str, int]
    item_id: int


def add_unit(session: Session) -> Seed:
    document = Document(
        sha256=sha("neutral-unit"), page_count=6, byte_size=1000, extract_status="ok"
    )
    exam_doc = Document(sha256=sha("neutral-exam"), page_count=2, byte_size=1000)
    session.add_all([document, exam_doc])
    session.flush()
    for number, text in PAGES.items():
        session.add(
            DocumentPage(
                document_id=document.id,
                page_no=number,
                text=text,
                source="native",
                chars=len(text),
            )
        )
    ids: dict[str, int] = {}

    def node(
        key: str, path: str, parent: str | None, ordinal: int, kind: str, **extra: Any
    ) -> None:
        concept = Concept(
            edition=EDITION,
            parent_id=ids[parent] if parent else None,
            path=path,
            depth=path.count("/"),
            ordinal=ordinal,
            paper=1,
            title=f"{kind.title()} {key}",
            kind=kind,
            source="manual",
            **extra,
        )
        session.add(concept)
        session.flush()
        ids[key] = concept.id

    node("P", "P1", None, 1, "paper")
    node("C", "P1/C1", "P", 1, "chapter")
    span = {"document_id": document.id}
    node("U", "P1/C1/U1", "C", 1, "unit", page_start=1, page_end=5, **span)
    node("T1", "P1/C1/U1/T1", "U", 1, "topic", page_start=1, page_end=2, **span)
    node("T2", "P1/C1/U1/T2", "U", 2, "topic", page_start=3, page_end=4, **span)
    node("T3", "P1/C1/U1/T3", "U", 3, "topic", page_start=5, page_end=5, **span)

    item = Item(
        document_id=exam_doc.id,
        kind="question",
        number="Q1",
        ordinal=1,
        page_start=1,
        page_end=1,
        marks=Decimal(14),
        question_text="An invented question about the rate of output.",
        status="published",
    )
    session.add(item)
    session.flush()
    slot = ExamSlot(
        document_id=exam_doc.id,
        paper=1,
        attempt="2025-05",
        number="Q1",
        ordinal=1,
        item_id=item.id,
        marks=Decimal(14),
        kind="descriptive",
    )
    session.add(slot)
    session.flush()
    session.add(
        ExamMark(
            slot_id=slot.id,
            item_id=item.id,
            concept_id=ids["T2"],
            chapter_id=ids["C"],
            marks=Decimal(14),
            rule_version=1,
        )
    )
    session.flush()
    return Seed(ids["U"], document.id, {k: v for k, v in ids.items() if k.startswith("T")}, item.id)


def sheet_for(seed: Seed) -> dict[str, Any]:
    """The neutral fixture pointed at the seeded unit: valid, and it passes K1-K7."""
    data: dict[str, Any] = deepcopy(json.loads(FIXTURE.read_text()))
    data["concept_id"] = seed.concept_id
    data["omitted"] = [{"topic_id": seed.topics["T3"], "reason": "A closing note"}]
    for cite in _cites(data):
        cite["document_id"] = seed.document_id
    for block in data["sections"][0]["blocks"]:
        if block["kind"] == "hook":
            block["exam_item_ids"] = [seed.item_id]
        if block["kind"] == "pitfall":
            block["comment_ids"] = []
    return data


def _cites(obj: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(obj, dict):
        if "document_id" in obj and "page" in obj:
            found.append(obj)
        for value in obj.values():
            found += _cites(value)
    elif isinstance(obj, list):
        for value in obj:
            found += _cites(value)
    return found


def block(data: dict[str, Any], kind: str) -> dict[str, Any]:
    found: dict[str, Any] = next(b for b in data["sections"][0]["blocks"] if b["kind"] == kind)
    return found
