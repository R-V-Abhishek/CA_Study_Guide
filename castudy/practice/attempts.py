"""Scoring one answer and choosing the next practice item."""

from decimal import Decimal
from typing import Any

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session, aliased

from castudy.api.problems import ApiError
from castudy.api.schemas import AttemptIn, PracticeMode
from castudy.db.models import Attempt, Concept, Item, ItemConcept
from castudy.library.query import get_concept, has_children, subtree_filter
from castudy.practice.blueprint import GRADE_FRACTION, ZERO


def score_answer(item: Item, body: AttemptIn) -> tuple[str | None, bool | None, str | None]:
    """(mcq_choice, correct, grade) for an answer; MCQs are scored, others self-graded."""
    if item.kind == "mcq":
        if body.mcq_choice is None:
            raise ApiError(422, "mcq_needs_choice", "an MCQ is answered with mcq_choice")
        options = item.mcq_options or []
        choice = body.mcq_choice.strip().upper()
        if choice not in [chr(ord("A") + i) for i in range(len(options))]:
            raise ApiError(422, "bad_choice", f"{body.mcq_choice!r} is not an option")
        if item.mcq_key is None:
            raise ApiError(409, "no_key", "this MCQ has no answer key")
        return choice, choice == item.mcq_key.strip().upper(), None
    if body.grade is None:
        raise ApiError(422, "grade_needs_grade", "only MCQs are answered with mcq_choice")
    return None, None, body.grade


def awarded(item_marks: Decimal | None, attempt: Attempt) -> Decimal:
    marks = item_marks or ZERO
    if attempt.mcq_choice is not None:
        return marks if attempt.correct else ZERO
    return marks * GRADE_FRACTION[attempt.grade or "missed"]


def next_item_id(
    db: Session,
    account_id: int,
    *,
    concept: int | None,
    document: int | None,
    mode: PracticeMode,
    kind: str | None,
    include_outdated: bool,
) -> tuple[int | None, int]:
    """(id of the next item or None, items in scope not yet attempted)."""
    if (concept is None) == (document is None):
        raise ApiError(400, "bad_scope", "give exactly one of concept or document")
    scope = select(Item.id).where(Item.status == "published", ~has_children(Item))
    if kind:
        scope = scope.where(Item.kind == kind)
    if not include_outdated:
        scope = scope.where(Item.outdated.is_(False))
    if document is not None:
        scope = scope.where(Item.document_id == document)
    else:
        assert concept is not None
        root = get_concept(db, concept)
        other = aliased(Concept)
        scope = (
            scope.join(
                ItemConcept, and_(ItemConcept.item_id == Item.id, ItemConcept.is_primary.is_(True))
            )
            .join(other, other.id == ItemConcept.concept_id)
            .where(subtree_filter(root, other))
        )
    ids = scope.subquery()

    # latest attempt per item of this account
    latest = (
        select(
            Attempt.item_id,
            func.max(Attempt.attempted_at).label("at"),
            func.count().label("n"),
        )
        .where(Attempt.account_id == account_id)
        .group_by(Attempt.item_id)
        .subquery()
    )
    last: Any = aliased(Attempt)
    weak = case(
        (last.correct.is_(False), True),
        (last.grade.in_(("partly", "missed")), True),
        else_=False,
    )
    base = (
        select(Item.id)
        .join(ids, ids.c.id == Item.id)
        .outerjoin(latest, latest.c.item_id == Item.id)
        .outerjoin(
            last,
            and_(
                last.account_id == account_id,
                last.item_id == Item.id,
                last.attempted_at == latest.c.at,
            ),
        )
    )
    remaining = db.scalar(
        select(func.count()).select_from(base.where(latest.c.item_id.is_(None)).subquery())
    )
    if mode == "unattempted":
        stmt = base.where(latest.c.item_id.is_(None)).order_by(Item.id)
    elif mode == "weak":
        stmt = base.where(weak).order_by(latest.c.at, Item.id)
    else:
        stmt = base.order_by(latest.c.at.nulls_first(), Item.id)
    return db.scalars(stmt.limit(1)).first(), remaining or 0
