"""Database access for study tracking: the concept context, the log and rollover."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import and_, delete, func, select
from sqlalchemy import exists as sql_exists
from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION
from castudy.db.models import Concept, Note, PlanEntry, Sheet, StudyLog
from castudy.study.planner import (
    Missed,
    Unit,
    derive_capacity,
    make_units,
    pass_weight,
    roll_over,
    weight_of,
)
from castudy.study.rules import Done
from castudy.study.tree import Node, StudyTree

VANISHED_ORDINAL = 100000  # B3 parks referenced concepts that left the tree at 100000 + id


@dataclass(frozen=True)
class Row:
    id: int
    parent_id: int | None
    path: str
    title: str
    kind: str
    paper: int
    ordinal: int
    pages: int
    share: float | None


@dataclass
class Context:
    tree: StudyTree  # live concepts only
    rows: dict[int, Row]  # every concept of the edition, vanished ones included
    sheet_ids: dict[int, int] = field(default_factory=dict)  # concept id -> published sheet id

    def weight(self, concept_id: int, pass_no: int) -> int:
        """Planned pages for one pass of a concept (`planner.pass_weight`)."""
        node = self.tree.nodes.get(concept_id)
        return pass_weight(weight_of(node.pages if node else 0), pass_no)


def load_context(db: Session) -> Context:
    rows: dict[int, Row] = {}
    for c in db.execute(
        select(
            Concept.id,
            Concept.parent_id,
            Concept.path,
            Concept.title,
            Concept.kind,
            Concept.paper,
            Concept.ordinal,
            Concept.page_start,
            Concept.page_end,
            Concept.weightage,
        ).where(Concept.edition == EDITION)
    ):
        pages = c.page_end - c.page_start + 1 if c.page_start is not None else 0
        share = float(c.weightage) if isinstance(c.weightage, Decimal) else None
        rows[c.id] = Row(
            c.id, c.parent_id, c.path, c.title, c.kind, c.paper, c.ordinal, pages, share
        )
    tree = StudyTree.build(
        Node(r.id, r.parent_id, r.path, r.paper, r.ordinal, r.pages)
        for r in rows.values()
        if r.ordinal < VANISHED_ORDINAL
    )
    sheet_ids = {
        concept_id: sheet_id
        for concept_id, sheet_id in db.execute(
            select(Sheet.concept_id, Sheet.id).where(Sheet.status == "published")
        )
    }
    return Context(tree, rows, sheet_ids)


def load_log(db: Session, account_id: int) -> list[StudyLog]:
    return list(db.scalars(select(StudyLog).where(StudyLog.account_id == account_id)))


def done_map(log: list[StudyLog]) -> Done:
    done: Done = defaultdict(dict)
    for row in log:
        done[row.pass_no][row.concept_id] = row.day
    return done


def delete_log(db: Session, account_id: int, pass_no: int, concept_ids: list[int]) -> None:
    db.execute(
        delete(StudyLog).where(
            StudyLog.account_id == account_id,
            StudyLog.pass_no == pass_no,
            StudyLog.concept_id.in_(concept_ids),
        )
    )


def unit_inputs(ctx: Context, papers: list[int]) -> list[Unit]:
    kinds = {i: r.kind for i, r in ctx.rows.items()}
    shares = {i: r.share for i, r in ctx.rows.items()}
    return make_units(ctx.tree, kinds, shares, papers)


def roll_over_missed(
    db: Session,
    ctx: Context,
    account_id: int,
    settings_papers: list[int],
    daily_pages: int | None,
    hours_per_week: float,
    minutes_per_topic: int,
    weekdays: list[int],
    today: date,
) -> int:
    """Move missed, unlogged entries to the next study day with spare capacity; commits."""
    logged = sql_exists().where(
        and_(
            StudyLog.account_id == PlanEntry.account_id,
            StudyLog.concept_id == PlanEntry.concept_id,
            StudyLog.pass_no == PlanEntry.pass_no,
        )
    )
    stale = list(
        db.scalars(
            select(PlanEntry).where(
                PlanEntry.account_id == account_id, PlanEntry.day < today, ~logged
            )
        )
    )
    if not stale:
        return 0
    units = unit_inputs(ctx, settings_papers)
    capacity = derive_capacity(daily_pages, hours_per_week, len(weekdays), minutes_per_topic, units)
    used: defaultdict[date, int] = defaultdict(int)
    for day, concept_id, pass_no in db.execute(
        select(PlanEntry.day, PlanEntry.concept_id, PlanEntry.pass_no).where(
            PlanEntry.account_id == account_id, PlanEntry.day >= today, ~logged
        )
    ):
        used[day] += ctx.weight(concept_id, pass_no)
    moved = roll_over(
        [Missed(e.id, e.day, ctx.weight(e.concept_id, e.pass_no)) for e in stale],
        used,
        today,
        capacity,
        weekdays,
    )
    now = datetime.now(UTC)
    for entry in stale:
        entry.day = moved[entry.id]
        entry.rolled_at = now
    db.commit()
    return len(stale)


def count_rows(db: Session, account_id: int, concept_ids: list[int]) -> dict[int, int]:
    """Study, plan and note rows per concept (for progress on vanished concepts)."""
    totals: defaultdict[int, int] = defaultdict(int)
    for model in (StudyLog, PlanEntry, Note):
        for concept_id, n in db.execute(
            select(model.concept_id, func.count())
            .where(model.account_id == account_id, model.concept_id.in_(concept_ids))
            .group_by(model.concept_id)
        ):
            if concept_id is not None:
                totals[concept_id] += n
    return dict(totals)
