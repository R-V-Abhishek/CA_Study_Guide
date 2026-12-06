"""Shared read helpers for the library, attention and practice routers (lane A)."""

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import Select, and_, exists, func, select
from sqlalchemy.orm import Session, aliased

from castudy.api.problems import not_found
from castudy.api.schemas import (
    ConceptRef,
    DocumentRef,
    ItemSummary,
    LinkOut,
    PageSpan,
)
from castudy.db.models import (
    Concept,
    Corrigendum,
    Document,
    Item,
    ItemConcept,
    SourceItem,
)

EXCERPT_CHARS = 200


def concept_ref(row: Concept) -> ConceptRef:
    return ConceptRef(id=row.id, path=row.path, title=row.title, paper=row.paper, kind=row.kind)  # type: ignore[arg-type]


def document_ref(document: Document, source: SourceItem) -> DocumentRef:
    return DocumentRef(
        id=document.id,
        title=source.title,
        category=source.category,
        paper=source.paper,
        attempt=source.attempt,
    )


def subtree_filter(concept: Concept, other: type[Concept] | Any) -> Any:
    """Rows of `other` (a Concept alias) in `concept`'s subtree: the concept and its path prefix."""
    return and_(
        other.edition == concept.edition,
        (other.path == concept.path) | other.path.like(concept.path + "/%"),
    )


def get_concept(db: Session, concept_id: int) -> Concept:
    row = db.get(Concept, concept_id)
    if row is None:
        raise not_found("concept", concept_id)
    return row


def summary_select() -> Select[Any]:
    """Item rows with their document, source and primary concept, ready for `summaries`."""
    primary = aliased(Concept)
    return (
        select(
            Item,
            func.left(Item.question_text, EXCERPT_CHARS).label("excerpt"),
            Document,
            SourceItem,
            primary,
        )
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .outerjoin(
            ItemConcept, and_(ItemConcept.item_id == Item.id, ItemConcept.is_primary.is_(True))
        )
        .outerjoin(primary, primary.id == ItemConcept.concept_id)
    )


def summaries(db: Session, stmt: Select[Any]) -> list[ItemSummary]:
    return [
        ItemSummary(
            id=item.id,
            document=document_ref(document, source),
            parent_item_id=item.parent_item_id,
            kind=item.kind,
            number=item.number,
            marks=item.marks,
            excerpt=excerpt,
            primary_concept=concept_ref(concept) if concept else None,
            tag_status=item.tag_status,
            status=item.status,
            outdated=item.outdated,
        )
        for item, excerpt, document, source, concept in db.execute(stmt).all()
    ]


def get_summary(db: Session, item_id: int) -> ItemSummary:
    found = summaries(db, summary_select().where(Item.id == item_id))
    if not found:
        raise not_found("item", item_id)
    return found[0]


def links_for(db: Session, condition: Any) -> list[LinkOut]:
    """Corrigendum rows matching `condition` (an expression over Corrigendum)."""
    doc = aliased(Document)
    rows = db.execute(
        select(Corrigendum, SourceItem.title, Concept)
        .join(doc, Corrigendum.document_id == doc.id)
        .join(SourceItem, doc.source_item_id == SourceItem.id)
        .join(Concept, Corrigendum.concept_id == Concept.id)
        .where(condition)
        .order_by(Corrigendum.id)
    ).all()
    return [
        LinkOut(
            kind=link.kind,  # type: ignore[arg-type]
            document_id=link.document_id,
            document_title=title,
            concept=concept_ref(concept),
            item_id=link.item_id,
            note=link.note,
        )
        for link, title, concept in rows
    ]


def page_span(document_id: int, start: int, end: int) -> PageSpan:
    return PageSpan(document_id=document_id, start=start, end=end)


def has_children(item: type[Item]) -> Any:
    child = aliased(Item)
    return exists().where(child.parent_item_id == item.id)


def chunks(values: Sequence[Any] | Iterable[Any], size: int = 5000) -> Iterable[list[Any]]:
    seq = list(values)
    for start in range(0, len(seq), size):
        yield seq[start : start + size]
