"""Write one processed unit to the database (contract 5).

Items upsert on (document_id, parent_item_id, number), so item ids survive re-runs
(B4 attempts and flags will point at them). Items that vanish from a re-extraction are
deleted and reported by number; nothing is deleted silently.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from castudy.db.models import Document, DocumentPage, Item
from castudy.extract.checks import blocking_failures, checks_json
from castudy.extract.models import CheckResult, ExtractedItem, ExtractionUnit
from castudy.extract.process import PageRow, ProcessedUnit


@dataclass
class SaveStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: list[str] = field(default_factory=list)  # "document_id:path" of vanished items
    published: int = 0
    attention: int = 0


def _item_values(
    item: ExtractedItem,
    unit: ExtractionUnit,
    ordinal: int,
    results: list[CheckResult],
) -> dict[str, Any]:
    answer_doc = None
    if item.answer is not None:
        answer_doc = unit.doc(item.answer.doc).document_id
    blocks: dict[str, Any] = {
        "refs": [
            {"doc": b.doc, "page": b.page_no, "bbox": [round(v, 1) for v in b.bbox]}
            for b in item.blocks
        ]
    }
    if item.qp is not None and unit.qp is not None:
        blocks["qp"] = {
            "document_id": unit.qp.document_id,
            "page_start": item.qp.start,
            "page_end": item.qp.end,
        }
    if item.or_group:
        blocks["or_group"] = item.or_group
    if item.choices:
        blocks["choices"] = [g.model_dump(mode="json") for g in item.choices]
    if unit.corrigenda:
        blocks["corrigenda"] = [d.document_id for d in unit.corrigenda]
    if unit.primary.part:
        blocks["part"] = unit.primary.part
    if item.meta:
        blocks["meta"] = item.meta
    return {
        "answer_document_id": answer_doc,
        "kind": item.kind,
        "ordinal": ordinal,
        "page_start": item.question.start,
        "page_end": item.question.end,
        "answer_page_start": item.answer.start if item.answer else None,
        "answer_page_end": item.answer.end if item.answer else None,
        "marks": item.marks,
        "question_text": item.question_text,
        "answer_text": item.answer_text,
        "blocks": blocks,
        "mcq_options": list(item.mcq_options) if item.mcq_options is not None else None,
        "mcq_key": item.mcq_key,
        "checks": checks_json(results),
        "status": "attention" if blocking_failures(results) else "published",
    }


def _same(row: Item, values: dict[str, Any]) -> bool:
    for key, value in values.items():
        current = getattr(row, key)
        if isinstance(current, Decimal) and value is not None:
            if current != Decimal(value):
                return False
        elif current != value:
            return False
    return True


def save_blueprint(session: Session, processed: ProcessedUnit) -> None:
    """Store the paper blueprint (declared maximum, top-level choice groups) for mocks."""
    result = processed.result
    record = session.get_one(Document, processed.unit.primary.document_id)
    record.max_marks = result.max_marks
    record.choices = [g.model_dump(mode="json") for g in result.choices]


def save_unit(session: Session, processed: ProcessedUnit, now: datetime) -> SaveStats:
    unit, result = processed.unit, processed.result
    stats = SaveStats()
    document_id = unit.primary.document_id

    existing = {
        (row.parent_item_id, row.number): row
        for row in session.scalars(select(Item).where(Item.document_id == document_id))
    }
    kept: set[int] = set()

    def save(item: ExtractedItem, parent_id: int | None, ordinal: int, path: str) -> None:
        values = _item_values(item, unit, ordinal, processed.item_checks.get(path, []))
        row = existing.get((parent_id, item.number))
        if row is None:
            row = Item(
                document_id=document_id, parent_item_id=parent_id, number=item.number, **values
            )
            session.add(row)
            session.flush()
            stats.inserted += 1
        elif _same(row, values):
            stats.unchanged += 1
        else:
            for key, value in values.items():
                setattr(row, key, value)
            stats.updated += 1
        kept.add(row.id)
        if values["status"] == "published":
            stats.published += 1
        else:
            stats.attention += 1
        for i, child in enumerate(item.children, start=1):
            save(child, row.id, i, f"{path}/{child.number}")

    for i, item in enumerate(result.items, start=1):
        save(item, None, i, item.number)

    vanished = [row for row in existing.values() if row.id not in kept]
    # Children before parents (deeper rows have a parent that is also vanishing or kept).
    by_id = {row.id: row for row in vanished}

    def depth(row: Item) -> int:
        d, parent = 0, row.parent_item_id
        while parent in by_id:
            d, parent = d + 1, by_id[parent].parent_item_id
        return d

    for row in sorted(vanished, key=depth, reverse=True):
        stats.deleted.append(f"{document_id}:{row.number}#{row.id}")
        session.execute(delete(Item).where(Item.id == row.id))

    save_blueprint(session, processed)
    for doc in unit.documents:
        rows: list[PageRow] = processed.page_rows.get(doc.document_id, [])
        session.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.document_id))
        session.add_all(
            DocumentPage(
                document_id=doc.document_id,
                page_no=row.page_no,
                text=row.text,
                source=row.source,
                chars=row.chars,
                ocr_confidence=row.ocr_confidence,
                has_table=row.has_table,
            )
            for row in rows
        )
        record = session.get_one(Document, doc.document_id)
        record.extractor = result.extractor
        record.extractor_version = result.version
        record.extract_signature = processed.signature
        record.extracted_at = now
        record.extract_status = processed.outcome
        record.extract_note = (
            processed.note
            if doc is unit.primary
            else (f"{processed.note + '; ' if processed.note else ''}extracted with {unit.key}")
        )
    return stats
