"""A synthetic exam-paper seed for the pattern-engine tests (no ICAI text).

Paper 1 gets three chapters (C1, C2 in section P1-I and C3 in P1-II), each with one topic.
`add_exam` writes one attempt's suggested-answer file from a small nested spec.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION
from castudy.db.models import Concept, Document, Item, ItemCitation, ItemConcept, SourceItem
from castudy.testing.concepts import sha


@dataclass
class Q:
    """One exam item: `tag` is a concept key from `add_concepts` ("C1", "C1T1", ...)."""

    number: str
    marks: str | None = None
    tag: str | None = None
    kind: str = "question"
    status: str = "published"
    or_group: str | None = None
    choices: list[dict[str, Any]] | None = None
    cites: list[str] = field(default_factory=list)
    children: list["Q"] = field(default_factory=list)


def add_concepts(session: Session, paper: int = 1) -> dict[str, int]:
    """Paper -> chapters C1..C3 (+ one topic each); returns key -> concept id."""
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
            paper=paper,
            title=f"{kind.title()} {key}",
            kind=kind,
            source="manual",
            **extra,
        )
        session.add(concept)
        session.flush()
        ids[key] = concept.id

    p = f"P{paper}"
    node("P", p, None, 1, "paper")
    sections = {"C1": ("P1-I", 20, 30), "C2": ("P1-I", 20, 30), "C3": ("P1-II", 10, 20)}
    for ordinal, (key, (section, low, high)) in enumerate(sections.items(), start=1):
        node(
            key,
            f"{p}/{key}",
            "P",
            ordinal,
            "chapter",
            page_start=1,
            page_end=10 * ordinal,
            weightage_section=section,
            weightage_low=low,
            weightage_high=high,
            weightage=Decimal(30),
        )
        node(f"{key}T1", f"{p}/{key}/T1", key, 1, "topic", page_start=1, page_end=2)
    return ids


def add_exam(
    session: Session,
    concepts: dict[str, int],
    *,
    attempt: str,
    items: list[Q],
    paper: int = 1,
    max_marks: str | None = "100",
    choices: list[dict[str, Any]] | None = None,
    extract_status: str = "ok",
) -> int:
    """Write a suggested-answer document with `items`; returns the document id."""
    name = f"exam-{paper}-{attempt}"
    source = SourceItem(
        url=f"https://example.test/{name}.pdf",
        listing_url="https://example.test/",
        category="suggested_answer",
        title=name,
        paper=paper,
        attempt=attempt,
        status="downloaded",
        sha256=sha(name),
        role="answer",
    )
    session.add(source)
    session.flush()
    document = Document(
        sha256=sha(name),
        source_item_id=source.id,
        page_count=8,
        byte_size=1000,
        extract_status=extract_status,
        max_marks=Decimal(max_marks) if max_marks else None,
        choices=choices or [],
    )
    session.add(document)
    session.flush()

    def write(spec: Q, ordinal: int, parent: int | None) -> None:
        blocks: dict[str, Any] = {}
        if spec.or_group:
            blocks["or_group"] = spec.or_group
        if spec.choices:
            blocks["choices"] = spec.choices
        mcq = spec.kind == "mcq"
        item = Item(
            document_id=document.id,
            parent_item_id=parent,
            kind=spec.kind,
            number=spec.number,
            ordinal=ordinal,
            page_start=ordinal,
            page_end=ordinal,
            marks=Decimal(spec.marks) if spec.marks else None,
            question_text=f"synthetic {spec.number}",
            status=spec.status,
            blocks=blocks,
            mcq_options=["a", "b", "c", "d"] if mcq else None,
            mcq_key="A" if mcq else None,
        )
        session.add(item)
        session.flush()
        if spec.tag:
            session.add(
                ItemConcept(
                    item_id=item.id,
                    concept_id=concepts[spec.tag],
                    method="source",
                    score=1.0,
                    is_primary=True,
                    evidence={},
                    tagger_version="test",
                )
            )
        for key in spec.cites:
            session.add(ItemCitation(item_id=item.id, key=key))
        for index, child in enumerate(spec.children, start=1):
            write(child, index, item.id)

    for ordinal, spec in enumerate(items, start=1):
        write(spec, ordinal, None)
    session.flush()
    return document.id


def standard_paper(attempt: str, **tags: str) -> list[Q]:
    """A small paper: Q1 compulsory with an unmarked parent, Q2/Q3 a choice, an OR in Q2.

    `tags` overrides the chapter of a leaf: q1a, q1b, q2a, q2b, q2c, q2calt, q3a.
    """
    t = {"q1a": "C1T1", "q1b": "C2T1", "q2a": "C1", "q2b": "C2", "q2c": "C1", "q2calt": "C3"}
    t |= {"q3a": "C3T1", **tags}
    return [
        Q("Q1", marks="10", children=[Q("(a)", tag=t["q1a"]), Q("(b)", tag=t["q1b"])]),
        Q(
            "Q2",
            children=[
                Q("(a)", marks="6", tag=t["q2a"], cites=["INDAS:115"]),
                Q("(b)", marks="4", tag=t["q2b"]),
                Q("(c)", marks="4", tag=t["q2c"], or_group="Q2(c)"),
                Q("(c) alt", marks="4", tag=t["q2calt"], or_group="Q2(c)"),
            ],
        ),
        Q("Q3", children=[Q("(a)", marks="14", tag=t["q3a"], cites=["INDAS:115", "SA:701"])]),
    ]
