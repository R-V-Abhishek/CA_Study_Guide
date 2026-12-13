""" "Asked in exam" links and RTP/MTP overlap (A1 lane B). Signatures frozen (L0)."""

import re
from collections import defaultdict

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis.common import RULE_VERSION, exam_papers, last_generated_at
from castudy.api.analysis import PaperNo
from castudy.api.deps import CurrentAccount, Db
from castudy.api.problems import not_found
from castudy.api.schemas import (
    ChapterOverlap,
    ExamLink,
    ExamLinks,
    OverlapAnalysis,
    OverlapRow,
)
from castudy.db.models import (
    Concept,
    Document,
    ExamMark,
    ExamSlot,
    Item,
    ItemConcept,
    ItemLink,
    SourceItem,
)
from castudy.library.query import concept_ref, document_ref

router = APIRouter(tags=["analysis"])
SOURCES = ("rtp", "mtp")


def _natural(path: str) -> list[object]:
    """Sort key putting C2 before C10."""
    return [int(p) if p.isdigit() else p for p in re.findall(r"\d+|\D+", path)]


@router.get("/analysis/papers/{paper}/overlap", response_model=OverlapAnalysis)
def paper_overlap(paper: PaperNo, db: Db, account: CurrentAccount) -> OverlapAnalysis:
    """Analysis 9: RTP/MTP chapter coverage against the exam, with base rates."""
    attempts = sorted({e.attempt for e in exam_papers(db, frozenset({paper}))})
    concepts = {c.id: c for c in db.scalars(select(Concept).where(Concept.paper == paper))}

    def chapter_of(concept_id: int) -> int | None:
        current: int | None = concept_id
        while current is not None:
            row = concepts.get(current)
            if row is None:
                return None
            if row.kind == "chapter":
                return current
            current = row.parent_id
        return None

    examined: dict[str, set[int]] = defaultdict(set)  # attempt -> chapters with marks
    for attempt, chapter_id in db.execute(
        select(ExamSlot.attempt, ExamMark.chapter_id)
        .join(ExamSlot, ExamSlot.id == ExamMark.slot_id)
        .where(
            ExamSlot.paper == paper,
            ExamMark.chapter_id.is_not(None),
            ExamMark.marks > 0,
        )
        .distinct()
    ):
        assert chapter_id is not None
        examined[attempt].add(chapter_id)

    covered: dict[tuple[str, str], set[int]] = defaultdict(set)  # (source, attempt) -> chapters
    for category, source_attempt, concept_id in db.execute(
        select(SourceItem.category, SourceItem.attempt, ItemConcept.concept_id)
        .select_from(Item)
        .join(Document, Document.id == Item.document_id)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .join(ItemConcept, (ItemConcept.item_id == Item.id) & ItemConcept.is_primary)
        .where(
            SourceItem.paper == paper,
            SourceItem.category.in_(SOURCES),
            SourceItem.attempt.in_(attempts),
            Item.status == "published",
        )
        .distinct()
    ):
        chapter = chapter_of(concept_id)
        if chapter is not None:
            covered[category, source_attempt or ""].add(chapter)

    chapters = sorted(
        (c for c in concepts.values() if c.kind == "chapter"), key=lambda c: _natural(c.path)
    )
    n_attempts = len(attempts)
    rate = {
        c.id: (sum(c.id in examined[a] for a in attempts) / n_attempts if n_attempts else 0.0)
        for c in chapters
    }

    rows = []
    for attempt in attempts:
        for source in SOURCES:
            chapter_ids = covered.get((source, attempt), set())
            if not chapter_ids:
                continue
            hit = len(chapter_ids & examined[attempt])
            rows.append(
                OverlapRow(
                    attempt=attempt,
                    source=source,  # type: ignore[arg-type]
                    covered=len(chapter_ids),
                    examined=hit,
                    share=hit / len(chapter_ids),
                    base_rate=sum(rate[c] for c in chapter_ids) / len(chapter_ids),
                )
            )

    def count(source: str, chapter_id: int) -> tuple[int, int]:
        seen = [a for a in attempts if chapter_id in covered.get((source, a), ())]
        return len(seen), sum(chapter_id in examined[a] for a in seen)

    per_chapter = []
    for c in chapters:
        rtp_covered, rtp_examined = count("rtp", c.id)
        mtp_covered, mtp_examined = count("mtp", c.id)
        per_chapter.append(
            ChapterOverlap(
                chapter=concept_ref(c),
                base_rate=rate[c.id],
                rtp_covered=rtp_covered,
                rtp_examined=rtp_examined,
                mtp_covered=mtp_covered,
                mtp_examined=mtp_examined,
            )
        )
    return OverlapAnalysis(
        n=len(attempts),  # exam attempts held for the paper (contract 4)
        rule_version=RULE_VERSION,
        generated_at=last_generated_at(db),
        paper=paper,
        rows=rows,
        chapters=per_chapter,
    )


def full_number(db: Session, item: Item) -> str:
    """The printed number with its parents: "Q3(a)", "Q5(c) alt", "CS II MCQ 4"."""
    number = item.number
    parent_id = item.parent_item_id
    while parent_id is not None:
        parent = db.get_one(Item, parent_id)
        joiner = "" if number.startswith("(") else " "
        number = f"{parent.number}{joiner}{number}"
        parent_id = parent.parent_item_id
    return number


@router.get("/items/{item_id}/exam-links", response_model=ExamLinks)
def item_exam_links(item_id: int, db: Db, account: CurrentAccount) -> ExamLinks:
    """Analysis 8: exam questions this item reproduces, or practice items reproducing it."""
    if db.get(Item, item_id) is None:
        raise not_found("item", item_id)
    found = db.execute(
        select(ItemLink, Item, Document, SourceItem)
        .join(
            Item,
            ((ItemLink.item_id == item_id) & (Item.id == ItemLink.other_item_id))
            | ((ItemLink.other_item_id == item_id) & (Item.id == ItemLink.item_id)),
        )
        .join(Document, Document.id == Item.document_id)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .where((ItemLink.item_id == item_id) | (ItemLink.other_item_id == item_id))
        .order_by(ItemLink.score.desc(), Item.id)
    )
    links = [
        ExamLink(
            kind=link.kind,  # type: ignore[arg-type]
            direction="exam" if link.item_id == item_id else "practice",
            score=link.score,
            item_id=other.id,
            number=full_number(db, other),
            document=document_ref(document, source),
        )
        for link, other, document, source in found
    ]
    return ExamLinks(
        n=len({link.document.attempt for link in links if link.document.attempt}),
        rule_version=RULE_VERSION,
        generated_at=last_generated_at(db),
        item_id=item_id,
        links=links,
    )
