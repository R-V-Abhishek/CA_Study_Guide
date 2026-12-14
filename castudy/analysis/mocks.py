"""Mock analytics (analysis 12): one mock's score by slot and chapter, and its pace."""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis import views
from castudy.analysis.attribution import CENT
from castudy.analysis.common import RULE_VERSION, SECONDS_PER_MARK, last_generated_at
from castudy.analysis.slots import chapter_lookup
from castudy.api.problems import ApiError, not_found
from castudy.api.schemas import MockAnalysis, MockChapterScore, MockSlotScore
from castudy.db.models import Attempt, Document, ItemConcept, MockSession, SourceItem
from castudy.library.query import document_ref
from castudy.practice import blueprint as bp
from castudy.practice.attempts import awarded

ZERO = Decimal(0)
BUDGET_MINUTES_PER_MARK = SECONDS_PER_MARK / 60  # 1.8


def mock_analysis(db: Session, account_id: int, mock_id: int) -> MockAnalysis:
    mock = db.get(MockSession, mock_id)
    if mock is None or mock.account_id != account_id:
        raise not_found("mock", mock_id)
    if mock.document_id is None:  # imported from v1: a score only, no paper or questions
        raise ApiError(409, "imported_mock", "this mock was imported from v1 and has no questions")
    blueprint = bp.thaw(mock.composition)
    attempts = list(db.scalars(select(Attempt).where(Attempt.mock_session_id == mock.id)))
    awards = {
        a.item_id: awarded(blueprint.by_id[a.item_id].marks, a).quantize(CENT) for a in attempts
    }
    seconds = {a.item_id: a.seconds for a in attempts if a.seconds is not None}
    leaves = {q.item_id: q.marks or ZERO for q in blueprint.questions if not q.children}
    best, _ = bp.totals(blueprint, leaves)
    # the questions the student took: the best-scored of each choice, then the larger marks
    preference = {i: awards.get(i, ZERO) * 1000 + m for i, m in leaves.items()}
    _, taken = bp.totals(blueprint, preference)
    root_of: dict[int, int] = {}
    for root in blueprint.roots:
        stack = [root]
        while stack:
            node = stack.pop()
            root_of[node.item_id] = root.item_id
            stack.extend(node.children)

    primary = dict(
        db.execute(
            select(ItemConcept.item_id, ItemConcept.concept_id).where(
                ItemConcept.item_id.in_(list(leaves)), ItemConcept.is_primary
            )
        )
        .tuples()
        .all()
    )
    chapter_of = chapter_lookup(db)

    slot_marks: dict[int, Decimal] = defaultdict(Decimal)
    slot_scored: dict[int, Decimal] = defaultdict(Decimal)
    slot_seconds: dict[int, int] = defaultdict(int)
    chapter_marks: dict[int | None, Decimal] = defaultdict(Decimal)
    chapter_scored: dict[int | None, Decimal] = defaultdict(Decimal)
    for item_id, marks in leaves.items():
        slot_id = root_of[item_id]
        concept = primary.get(item_id)
        chapter = chapter_of.get(concept) if concept is not None else None
        if item_id in taken:
            slot_marks[slot_id] += marks
            chapter_marks[chapter] += marks
            slot_scored[slot_id] += awards.get(item_id, ZERO)
            chapter_scored[chapter] += awards.get(item_id, ZERO)
        if item_id in seconds:
            slot_seconds[slot_id] += seconds[item_id]

    slots = [
        MockSlotScore(
            number=root.number,
            marks=slot_marks[root.item_id],
            scored=slot_scored[root.item_id],
            seconds=slot_seconds.get(root.item_id),
            budget_seconds=int(slot_marks[root.item_id] * SECONDS_PER_MARK),
        )
        for root in blueprint.roots
        if root.item_id in slot_marks or root.item_id in slot_scored
    ]
    refs = views.concept_refs(db, {c for c in set(chapter_marks) | set(chapter_scored) if c})
    chapters = [
        MockChapterScore(
            chapter=refs.get(c) if c is not None else None,
            marks=chapter_marks[c],
            scored=chapter_scored[c],
        )
        for c in sorted(
            set(chapter_marks) | set(chapter_scored),
            key=lambda c: (c is None, -chapter_marks[c], c or 0),
        )
    ]
    total_seconds = sum(seconds.values()) if seconds else None
    document = db.get_one(Document, mock.document_id)
    source = db.get_one(SourceItem, document.source_item_id)
    return MockAnalysis(
        n=1,
        rule_version=RULE_VERSION,
        generated_at=last_generated_at(db),
        mock_id=mock.id,
        document=document_ref(document, source),
        slots=slots,
        chapters=chapters,
        seconds=total_seconds,
        minutes_per_mark=(
            round(total_seconds / 60 / float(best), 3)
            if total_seconds is not None and best
            else None
        ),
        budget_minutes_per_mark=BUDGET_MINUTES_PER_MARK,
    )
