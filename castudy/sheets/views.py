"""Database to response: the revision-sheet list and sheet (API 1.6.0).

Only `published` sheets are served. The blocks are what the drafter wrote; the exam strip,
"Examiner said" and the weightage are composed here from A1's tables, never drafted.

Section metadata (number, title, subtitle, cites) has no table of its own: `caf2 sheets load`
stores it as `sheet.checks["sections"]`, a list of `{number, title, subtitle, cites:
[{document_id, page}]}`. Without it a section is rebuilt from its blocks (number, a generic
title, the union of the block cites).
"""

import hashlib
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from castudy.analysis.common import last_generated_at
from castudy.api.problems import not_found
from castudy.api.schemas import (
    ExaminerSaid,
    SheetBlockOut,
    SheetCiteOut,
    SheetList,
    SheetListEntry,
    SheetOmitted,
    SheetOut,
    SheetSectionOut,
)
from castudy.db.models import (
    Concept,
    DocumentPage,
    ExaminerComment,
    Sheet,
    SheetBlock,
    SheetCite,
)
from castudy.library.query import concept_ref
from castudy.sheets.folio import document_folios
from castudy.sheets.rollup import PaperRollup, ResolvedMark, build_strip, load_rollup
from castudy.sheets.schema import FORMAT_VERSION

type Page = tuple[int, int]  # (document id, file page)


def source_signature(pages: Mapping[Page, str]) -> str:
    """SHA-256 over the cited pages' text, in (document, page) order.

    The loader stores this in `sheet.source_signature`; a re-extraction or a new edition that
    changes any cited page changes it, and the sheet is served as `stale`.
    """
    digest = hashlib.sha256()
    for (document_id, page_no), text in sorted(pages.items()):
        digest.update(f"{document_id}:{page_no}\n{text}\n".encode())
    return digest.hexdigest()


def current_signature(db: Session, cited: Iterable[Page]) -> str | None:
    """The signature of the cited pages as they are now; None when a cited page is gone."""
    wanted = set(cited)
    pages: dict[Page, str] = {}
    if wanted:
        pages = {
            (d, p): text
            for d, p, text in db.execute(
                select(DocumentPage.document_id, DocumentPage.page_no, DocumentPage.text).where(
                    tuple_(DocumentPage.document_id, DocumentPage.page_no).in_(wanted)
                )
            )
        }
    return source_signature(pages) if len(pages) == len(wanted) else None


def generated_at(db: Session) -> datetime:
    return last_generated_at(db) or datetime.now(UTC)


def published(db: Session, sheet_id: int) -> Sheet | None:
    sheet = db.get(Sheet, sheet_id)
    return sheet if sheet is not None and sheet.status == "published" else None


def _updated_at(sheet: Sheet) -> datetime:
    return sheet.published_at or sheet.verified_at or sheet.drafted_at


def list_sheets(db: Session, paper: int | None) -> SheetList:
    query = (
        select(Sheet, Concept)
        .join(Concept, Concept.id == Sheet.concept_id)
        .where(Sheet.status == "published")
        .order_by(Sheet.paper, Concept.path)
    )
    if paper is not None:
        query = query.where(Sheet.paper == paper)
    found = list(db.execute(query))
    counts = dict(
        db.execute(
            select(SheetBlock.sheet_id, func.count())
            .where(SheetBlock.sheet_id.in_([s.id for s, _ in found]))
            .group_by(SheetBlock.sheet_id)
        ).all()
    )
    rollups: dict[int, PaperRollup] = {}
    entries = []
    for sheet, concept in found:
        if sheet.paper not in rollups:
            rollups[sheet.paper] = load_rollup(db, sheet.paper)
        rollup = rollups[sheet.paper]
        strip = build_strip(rollup, rollup.for_concept(concept).marks)
        entries.append(
            SheetListEntry(
                id=sheet.id,
                concept=concept_ref(concept),
                title=sheet.title,
                status=sheet.status,  # type: ignore[arg-type]
                blocks=counts.get(sheet.id, 0),
                exam_marks=strip.marks,
                exam_attempts=strip.attempts,
                updated_at=_updated_at(sheet),
            )
        )
    return SheetList(
        paper=paper,
        format_version=max((s.format_version for s, _ in found), default=FORMAT_VERSION),
        generated_at=generated_at(db),
        entries=entries,
    )


def _cite_out(
    cites: Iterable[Page], folios: dict[int, dict[int, str | None]]
) -> list[SheetCiteOut]:
    return [
        SheetCiteOut(document_id=d, page=p, folio=folios.get(d, {}).get(p))
        for d, p in sorted(set(cites))
    ]


def _section_meta(
    sheet: Sheet, blocks: list[SheetBlock], cites: dict[int, list[Page]]
) -> list[dict[str, Any]]:
    stored = sheet.checks.get("sections")
    if isinstance(stored, list) and stored:
        return [dict(s) for s in stored]
    numbers = sorted({b.section_no for b in blocks})
    return [
        {
            "number": str(no),
            "title": f"Section {no}",
            "subtitle": "",
            "cites": [
                {"document_id": d, "page": p}
                for b in blocks
                if b.section_no == no
                for d, p in cites.get(b.id, [])
            ],
        }
        for no in numbers
    ]


def _overlaps(rollup: PaperRollup, mark: ResolvedMark, cited: set[Page]) -> bool:
    """The mark's topic span (a tag below the unit) holds a page the section cites."""
    tag = rollup.rows.get(mark.tag_id) if mark.tag_id else None
    if tag is None or tag.kind in ("unit", "chapter") or tag.page_start is None:
        return False
    end = tag.page_end if tag.page_end is not None else tag.page_start
    return any(d == tag.document_id and tag.page_start <= p <= end for d, p in cited)


def _examiner_said(
    db: Session, rollup: PaperRollup, marks: list[ResolvedMark]
) -> list[ExaminerSaid]:
    items = rollup.data.items
    related: set[int] = set()
    for mark in marks:
        current = items.get(mark.fact.item_id)
        while current is not None:
            related.add(current.id)
            current = items.get(current.parent_item_id) if current.parent_item_id else None
    if not related:
        return []
    comments = db.scalars(
        select(ExaminerComment)
        .where(ExaminerComment.item_id.in_(related))
        .order_by(ExaminerComment.attempt.desc(), ExaminerComment.id)
    )
    return [
        ExaminerSaid(
            comment_id=c.id, attempt=c.attempt, label=c.number, text=c.text, item_id=c.item_id
        )
        for c in comments
    ]


def get_sheet(db: Session, sheet_id: int) -> SheetOut:
    sheet = published(db, sheet_id)
    if sheet is None:
        raise not_found("sheet", sheet_id)
    concept = db.get_one(Concept, sheet.concept_id)
    blocks = list(
        db.scalars(
            select(SheetBlock).where(SheetBlock.sheet_id == sheet.id).order_by(SheetBlock.ordinal)
        )
    )
    cites: dict[int, list[Page]] = defaultdict(list)
    for block_id, document_id, page_no in db.execute(
        select(SheetCite.block_id, SheetCite.document_id, SheetCite.page_no).where(
            SheetCite.block_id.in_([b.id for b in blocks])
        )
    ):
        cites[block_id].append((document_id, page_no))
    meta = _section_meta(sheet, blocks, cites)
    all_cited = {p for pages in cites.values() for p in pages} | {
        (c["document_id"], c["page"]) for m in meta for c in m.get("cites", [])
    }
    folios = document_folios(db, {d for d, _ in all_cited})

    rollup = load_rollup(db, sheet.paper)
    unit = rollup.for_concept(concept)
    sections = []
    for section in meta:
        number = int(section["number"])
        section_cites = {(c["document_id"], c["page"]) for c in section.get("cites", [])}
        # at chapter-level fallback the marks are not this unit's, so no section claims them
        mine = [m for m in unit.marks if _overlaps(rollup, m, section_cites)]
        mine = mine if unit.resolved_to_unit else []
        sections.append(
            SheetSectionOut(
                number=str(section["number"]),
                title=section["title"],
                subtitle=section.get("subtitle", ""),
                cites=_cite_out(section_cites, folios),
                blocks=[
                    SheetBlockOut(
                        id=b.id,
                        ordinal=b.ordinal,
                        kind=b.kind,  # type: ignore[arg-type]
                        body=b.body,
                        cites=_cite_out(cites.get(b.id, []), folios),
                    )
                    for b in blocks
                    if b.section_no == number
                ],
                exam=build_strip(rollup, mine) if mine else None,
            )
        )
    topics = {
        c.id: c
        for c in db.scalars(
            select(Concept).where(Concept.id.in_([o["topic_id"] for o in sheet.omitted]))
        )
    }
    signature = current_signature(db, all_cited)
    return SheetOut(
        id=sheet.id,
        concept=concept_ref(concept),
        title=sheet.title,
        status=sheet.status,  # type: ignore[arg-type]
        format_version=sheet.format_version,
        generated_at=generated_at(db),
        drafted_by=sheet.drafted_by,
        verified_by=sheet.verified_by,
        published_at=sheet.published_at,
        stale=signature != sheet.source_signature,
        exam=build_strip(rollup, unit.marks),
        resolved_to_unit=unit.resolved_to_unit,
        examiner_said=_examiner_said(db, rollup, unit.marks),
        weightage=rollup.weightage(unit.chapter),
        sections=sections,
        omitted=[
            SheetOmitted(
                topic=concept_ref(topics[o["topic_id"]]) if o["topic_id"] in topics else None,
                reason=o["reason"],
            )
            for o in sheet.omitted
        ],
    )
