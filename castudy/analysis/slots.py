"""Exam slots and mark attribution (lane A; contracts 1 and 2)."""

from collections import defaultdict
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from castudy.analysis.attribution import LeafMark, Node, build_trees, leaf_marks
from castudy.analysis.common import RULE_VERSION, ExamPaper, SlotSummary, exam_papers
from castudy.db.models import Concept, ExamMark, ExamSlot, Item, ItemConcept


def chapter_lookup(session: Session) -> dict[int, int | None]:
    """Concept id -> the chapter at or above it (None when no chapter ancestor exists)."""
    rows = session.execute(select(Concept.id, Concept.parent_id, Concept.kind)).all()
    parent = {r.id: r.parent_id for r in rows}
    kind = {r.id: r.kind for r in rows}
    found: dict[int, int | None] = {}
    for concept_id in parent:
        node: int | None = concept_id
        while node is not None and kind[node] != "chapter":
            node = parent[node]
        found[concept_id] = node
    return found


def choice_labels(choices: list[Any]) -> dict[str, str]:
    """Question number -> "4 of Q2-Q6" from `document.choices`."""
    labels: dict[str, str] = {}
    for group in choices or []:
        numbers = group["numbers"]
        span = f"{numbers[0]}-{numbers[-1]}" if len(numbers) > 2 else ", ".join(numbers)
        for number in numbers:
            labels[number] = f"{group['pick']} of {span}"
    return labels


def set_marks(leaves: list[LeafMark], keep: Callable[[LeafMark], bool] | None = None) -> Decimal:
    """Leaf marks with each OR set counted once (its largest member)."""
    total = Decimal(0)
    sets: dict[str, Decimal] = defaultdict(Decimal)
    for leaf in leaves:
        if keep is not None and not keep(leaf):
            continue
        marks = leaf.marks or Decimal(0)
        if leaf.alt_set is None:
            total += marks
        else:
            sets[leaf.alt_set] = max(sets[leaf.alt_set], marks)
    return total + sum(sets.values(), Decimal(0))


def rebuild_slots(session: Session, papers: frozenset[int]) -> dict[int, SlotSummary]:
    """Replace `exam_slot`/`exam_mark` rows for `papers`; never commits."""
    session.execute(delete(ExamSlot).where(ExamSlot.paper.in_(papers)))  # marks cascade
    chapter_of = chapter_lookup(session)
    summaries: dict[int, SlotSummary] = {}
    for exam in exam_papers(session, papers):
        summary = summaries.setdefault(exam.paper, SlotSummary())
        summary.attempts += 1
        _rebuild_document(session, exam, chapter_of, summary)
    return summaries


def _rebuild_document(
    session: Session, exam: ExamPaper, chapter_of: dict[int, int | None], summary: SlotSummary
) -> None:
    rows = session.execute(
        select(
            Item.id,
            Item.parent_item_id,
            Item.number,
            Item.kind,
            Item.ordinal,
            Item.marks,
            Item.status,
            Item.blocks,
        )
        .where(Item.document_id == exam.document_id)
        .order_by(Item.ordinal, Item.id)
    ).all()
    primary = dict(
        session.execute(
            select(ItemConcept.item_id, ItemConcept.concept_id).where(
                ItemConcept.item_id.in_([r.id for r in rows]), ItemConcept.is_primary
            )
        )
        .tuples()
        .all()
    )
    nodes = [
        Node(
            r.id,
            r.number,
            r.kind,
            r.marks,
            r.status == "published",
            r.blocks.get("or_group"),
            r.blocks.get("choices") or [],
        )
        for r in rows
    ]
    roots = build_trees(nodes, {r.id: r.parent_item_id for r in rows})
    by_item = {r.id: r for r in rows}
    labels = choice_labels(exam.choices)
    counted: list[LeafMark] = []
    chapters: dict[int, int | None] = {}
    for root in roots:
        row = by_item[root.item_id]
        slot = ExamSlot(
            document_id=exam.document_id,
            paper=exam.paper,
            attempt=exam.attempt,
            number=row.number,
            ordinal=row.ordinal,
            item_id=row.id,
            marks=row.marks,
            choice_group=labels.get(row.number),
            or_group=row.blocks.get("or_group"),
            kind=row.kind if row.kind in ("mcq", "case_scenario") else "descriptive",
        )
        session.add(slot)
        session.flush()
        summary.slots += 1
        for leaf in leaf_marks(root):
            if not leaf.published:
                summary.not_counted += 1
                continue
            concept = primary.get(leaf.item_id)
            chapter = chapter_of.get(concept) if concept is not None else None
            session.add(
                ExamMark(
                    slot_id=slot.id,
                    item_id=leaf.item_id,
                    concept_id=concept,
                    chapter_id=chapter,
                    marks=leaf.marks,
                    alt_set=leaf.alt_set,
                    rule_version=RULE_VERSION,
                )
            )
            counted.append(leaf)
            chapters[leaf.item_id] = chapter
    session.flush()
    summary.leaves += len(counted)
    summary.marks += set_marks(counted)
    summary.attributed_marks += set_marks(counted, lambda leaf: chapters[leaf.item_id] is not None)
