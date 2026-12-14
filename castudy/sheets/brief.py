"""Briefs (R1 contract 4, step 1): everything a drafter needs about one unit, from the database.

`caf2 sheets brief <concept>` writes `data/sheets/briefs/<slug>/brief.json` and `pages.txt`;
renders are made on demand (`caf2 sheets render`). The scope helpers here are also what checks
K2, K5 and K6 measure a sheet against, so a brief and its checks agree on what "the unit" is.
"""

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION
from castudy.db.models import (
    Concept,
    Corrigendum,
    Document,
    DocumentPage,
    ExaminerComment,
    ExamMark,
    ExamSlot,
    Item,
)
from castudy.extract.render import render_page
from castudy.sheets.folds import FOLDS
from castudy.store.blob_store import BlobStore

BRIEF_ROOT = Path("data/sheets/briefs")
CHARS_PER_PAGE = 300  # O3: sheet characters per source page
A4_CHARS = 3000
MIN_A4 = 2
MAX_A4 = 10
QUESTION_CHARS = 1500  # an exam question is shown in full up to this length

RULES = [
    "Cite file pages (1-based), each as {document_id, page}; the app shows the printed folio.",
    "Cite only pages of this unit's documents inside the page ranges given here.",
    "Every number, percentage, amount, date and reference (para, Ind AS, section, Schedule) in a "
    "block must appear in the text of the pages that block cites (check K3).",
    "In example steps and answer, a figure you computed yourself is allowed only if the verifier "
    "marks the block computed_ok; give the working.",
    "A hook may state the marks and attempts of the exam items it lists in exam_item_ids.",
    "Condense, do not paste: no run of 25 or more words may match the cited pages (K7).",
    "Plain text with **bold** only; no HTML. Formulas are TeX and must render with Temml (K4).",
    "A block is at most 600 characters (K6); keep the whole sheet inside budget.chars.",
    "Cover every topic that has exam marks with a block citing a page in its span; list topics "
    "you leave out in `omitted` with a reason (K5).",
    "Page text garbles formulas, tables and journal entries: look at the renders for those.",
    "If the study material prints an error, add a `printed` block; do not silently correct it.",
]


class BriefError(Exception):
    """The concept can't be briefed (unknown, or no pages)."""


@dataclass(frozen=True)
class Scope:
    """A concept, its descendants, and the pages they cover."""

    concept: Concept
    nodes: tuple[Concept, ...]  # the concept and every descendant, by path
    spans: dict[int, tuple[int, int]]  # document id -> (first page, last page)
    folded: dict[int, str] = field(default_factory=dict)  # document id -> folded unit path

    @property
    def topics(self) -> list[Concept]:
        return [n for n in self.nodes if n.kind == "topic"]

    @property
    def pages(self) -> int:
        return sum(end - start + 1 for start, end in self.spans.values())

    def contains(self, document_id: int, page: int) -> bool:
        span = self.spans.get(document_id)
        return span is not None and span[0] <= page <= span[1]


def resolve_concept(session: Session, ref: str, edition: str = EDITION) -> Concept:
    """A concept by numeric id or by path such as P1/M3/C8/U2."""
    if ref.isdigit():
        concept = session.get(Concept, int(ref))
    else:
        concept = session.scalar(
            select(Concept).where(Concept.edition == edition, Concept.path == ref.strip("/"))
        )
    if concept is None:
        raise BriefError(f"no concept {ref!r} in edition {edition}")
    return concept


def concept_slug(concept: Concept) -> str:
    return concept.path.lower().replace("/", "-")


def _subtree(session: Session, concept: Concept) -> list[Concept]:
    nodes = session.scalars(
        select(Concept).where(
            Concept.edition == concept.edition,
            or_(Concept.path == concept.path, Concept.path.like(f"{concept.path}/%")),
        )
    ).all()
    return sorted(nodes, key=lambda n: _path_key(n.path))


def _add_spans(spans: dict[int, tuple[int, int]], nodes: list[Concept]) -> None:
    for node in nodes:
        if node.document_id is None or node.page_start is None or node.page_end is None:
            continue
        first, last = spans.get(node.document_id, (node.page_start, node.page_end))
        spans[node.document_id] = (min(first, node.page_start), max(last, node.page_end))


def concept_scope(session: Session, concept: Concept) -> Scope:
    """The concept's subtree, plus the units folded into it (castudy.sheets.folds)."""
    nodes = _subtree(session, concept)
    spans: dict[int, tuple[int, int]] = {}
    _add_spans(spans, nodes)
    folded: dict[int, str] = {}
    for path in FOLDS.get(concept.path, []):
        host = session.scalar(
            select(Concept).where(Concept.edition == concept.edition, Concept.path == path)
        )
        if host is None:
            raise BriefError(f"{concept.path} folds {path}, which does not exist")
        extra = _subtree(session, host)
        nodes += extra
        own: dict[int, tuple[int, int]] = {}
        _add_spans(own, extra)
        for document_id, span in own.items():
            if document_id in spans:
                raise BriefError(f"{path} shares document {document_id} with {concept.path}")
            folded[document_id] = path
            spans[document_id] = span
    if not spans:
        raise BriefError(f"{concept.path} has no document pages (a unit or a single-file chapter?)")
    return Scope(concept, tuple(nodes), spans, folded)


def _path_key(path: str) -> list[tuple[str, int]]:
    return [(part[:1], int(part[1:]) if part[1:].isdigit() else 0) for part in path.split("/")]


def page_rows(session: Session, pages: set[tuple[int, int]]) -> dict[tuple[int, int], DocumentPage]:
    if not pages:
        return {}
    wanted = {d for d, _ in pages}
    rows = session.scalars(select(DocumentPage).where(DocumentPage.document_id.in_(wanted)))
    return {(r.document_id, r.page_no): r for r in rows if (r.document_id, r.page_no) in pages}


def scope_pages(session: Session, scope: Scope) -> list[DocumentPage]:
    rows: list[DocumentPage] = []
    for document_id, (first, last) in sorted(scope.spans.items()):
        rows += session.scalars(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == document_id,
                DocumentPage.page_no.between(first, last),
            )
            .order_by(DocumentPage.page_no)
        )
    return rows


def pages_text(
    rows: list[DocumentPage], multi_document: bool, folded: dict[int, str] | None = None
) -> str:
    """`=== PAGE n ===` markers (with `[has_table]`), as the S1 drafter used them."""
    out: list[str] = []
    for row in rows:
        marker = (
            f"DOC {row.document_id} PAGE {row.page_no}" if multi_document else f"PAGE {row.page_no}"
        )
        tag = " [has_table]" if row.has_table else ""
        if folded and row.document_id in folded:
            tag += f" [folded from {folded[row.document_id]}]"
        out.append(f"=== {marker}{tag} ===\n{row.text.rstrip()}\n")
    return "\n".join(out)


def _number(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def item_label(slot_number: str, item_number: str) -> str:
    if item_number == slot_number or item_number.startswith(slot_number):
        return item_number
    return (
        f"{slot_number}{item_number}"
        if not item_number[:1].isalnum()
        else f"{slot_number} {item_number}"
    )


def exam_history(session: Session, scope: Scope) -> list[dict[str, Any]]:
    """Unit-level exam marks: one row per attributed mark on the unit or anything under it."""
    ids = {n.id: n for n in scope.nodes}
    rows = session.execute(
        select(ExamMark, ExamSlot, Item)
        .join(ExamSlot, ExamMark.slot_id == ExamSlot.id)
        .join(Item, ExamMark.item_id == Item.id)
        .where(ExamMark.concept_id.in_(ids))
        .order_by(ExamSlot.attempt, ExamSlot.ordinal, Item.ordinal, Item.id)
    ).all()
    return [
        {
            "attempt": slot.attempt,
            "slot": slot.number,
            "item_id": item.id,
            "number": item.number,
            "label": item_label(slot.number, item.number),
            "marks": _number(mark.marks),
            "page": item.page_start,
            "exam_document_id": item.document_id,
            "concept_id": mark.concept_id,
            "concept": ids[mark.concept_id].title if mark.concept_id in ids else None,
            "outdated": item.outdated,
            "outdated_reason": item.outdated_reason,
            "question_text": item.question_text[:QUESTION_CHARS],
        }
        for mark, slot, item in rows
    ]


def examiner_comments(session: Session, item_ids: set[int]) -> list[dict[str, Any]]:
    if not item_ids:
        return []
    rows = session.scalars(
        select(ExaminerComment)
        .where(ExaminerComment.item_id.in_(item_ids))
        .order_by(ExaminerComment.attempt, ExaminerComment.id)
    )
    return [
        {
            "id": c.id,
            "attempt": c.attempt,
            "number": c.number,
            "item_id": c.item_id,
            "topic_phrase": c.topic_phrase,
            "text": c.text,
        }
        for c in rows
    ]


def corrigenda(session: Session, scope: Scope) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(Corrigendum)
        .where(Corrigendum.concept_id.in_([n.id for n in scope.nodes]))
        .order_by(Corrigendum.id)
    )
    return [
        {
            "id": c.id,
            "kind": c.kind,
            "document_id": c.document_id,
            "concept_id": c.concept_id,
            "item_id": c.item_id,
            "note": c.note,
        }
        for c in rows
    ]


def budget(source_pages: int) -> dict[str, int]:
    """O3: about 300 characters per source page, 2 to 10 A4 pages of 3,000 characters."""
    chars = min(max(CHARS_PER_PAGE * source_pages, MIN_A4 * A4_CHARS), MAX_A4 * A4_CHARS)
    return {"source_pages": source_pages, "chars": chars, "a4_pages": round(chars / A4_CHARS)}


def build_brief(session: Session, concept: Concept) -> tuple[dict[str, Any], str]:
    """The brief (brief.json content) and the page text (pages.txt content)."""
    scope = concept_scope(session, concept)
    pages = scope_pages(session, scope)
    exam = exam_history(session, scope)
    primary = max(scope.spans, key=lambda d: scope.spans[d][1] - scope.spans[d][0])
    documents = {
        d.id: d for d in session.scalars(select(Document).where(Document.id.in_(scope.spans)))
    }
    brief: dict[str, Any] = {
        "unit": {
            "concept_id": concept.id,
            "path": concept.path,
            "edition": concept.edition,
            "paper": concept.paper,
            "kind": concept.kind,
            "title": concept.title,
            "document_id": primary,
            "pages": list(scope.spans[primary]),
            "documents": [
                {
                    "document_id": d,
                    "pages": list(span),
                    "page_count": documents[d].page_count,
                    "sha256": documents[d].sha256,
                    "folded_from": scope.folded.get(d),
                }
                for d, span in sorted(scope.spans.items())
            ],
            "weightage": {
                "section": concept.weightage_section,
                "low": _number(concept.weightage_low),
                "high": _number(concept.weightage_high),
            },
        },
        "topics": [
            {
                "id": n.id,
                "depth": n.depth,
                "kind": n.kind,
                "title": n.title,
                "document_id": n.document_id,
                "page_start": n.page_start,
                "page_end": n.page_end,
                "exam_marks": sum((m["marks"] or 0) for m in exam if m["concept_id"] == n.id),
            }
            for n in scope.nodes
        ],
        "exam": exam,
        "examiner_comments": examiner_comments(session, {m["item_id"] for m in exam}),
        "corrigenda": corrigenda(session, scope),
        "budget": {**budget(scope.pages), "block_chars": 600},
        "rules": RULES,
    }
    return brief, pages_text(pages, multi_document=len(scope.spans) > 1, folded=scope.folded)


def write_brief(session: Session, concept: Concept, root: Path = BRIEF_ROOT) -> Path:
    brief, text = build_brief(session, concept)
    out = root / concept_slug(concept)
    out.mkdir(parents=True, exist_ok=True)
    (out / "brief.json").write_text(json.dumps(brief, indent=1, ensure_ascii=False) + "\n")
    (out / "pages.txt").write_text(text)
    return out


_PAGES = re.compile(r"^(\d+)(?:-(\d+))?$")


def parse_pages(spec: str) -> list[int]:
    """'5-9' -> [5..9]; '3,7,10-11' -> [3, 7, 10, 11]."""
    pages: list[int] = []
    for part in spec.split(","):
        match = _PAGES.match(part.strip())
        if match is None:
            raise BriefError(f"bad page range {part!r}; use e.g. 5-9 or 3,7")
        first = int(match[1])
        last = int(match[2] or match[1])
        if last < first:
            raise BriefError(f"bad page range {part!r}")
        pages += range(first, last + 1)
    return pages


def render_pages(
    session: Session,
    concept: Concept,
    pages: list[int],
    blob_root: Path,
    cache_root: Path,
    document_id: int | None = None,
    root: Path = BRIEF_ROOT,
) -> list[Path]:
    """PNG renders into `<brief>/renders/` (names pNN.png, as the S1 drafter's renders)."""
    scope = concept_scope(session, concept)
    if document_id is None:
        if len(scope.spans) > 1:
            raise BriefError(
                f"{concept.path} spans documents {sorted(scope.spans)}; pass --document"
            )
        document_id = next(iter(scope.spans))
    if document_id not in scope.spans:
        raise BriefError(f"document {document_id} is not part of {concept.path}")
    document = session.get(Document, document_id)
    assert document is not None
    blob = BlobStore(blob_root).path_for(document.sha256)
    if not blob.exists():
        raise BriefError(f"source file missing: {blob} (set CASTUDY_BLOB_ROOT)")
    out = root / concept_slug(concept) / "renders"
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for page in pages:
        if not scope.contains(document_id, page):
            raise BriefError(
                f"page {page} is outside {concept.path} (pages {scope.spans[document_id]})"
            )
        png = render_page(blob, document.sha256, page, cache_root)
        target = out / f"p{page:02d}.png"
        target.write_bytes(png.read_bytes())
        written.append(target)
    return written
