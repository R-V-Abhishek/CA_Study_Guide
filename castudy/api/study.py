"""Study tracking, calendar, plan, revisions, weak areas and progress (lane B).

Signatures are frozen (L0). Rules: `castudy.study.rules`; planner: `castudy.study.planner`.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from castudy.api.deps import CurrentAccount, Db, Today
from castudy.api.problems import not_implemented
from castudy.api.schemas import (
    Calendar,
    MarkIn,
    MarkResult,
    PassNo,
    PlanDraft,
    PlanDraftIn,
    PlanEntryOut,
    PlanEntryPatch,
    PlanList,
    Progress,
    RevisionQueue,
    UnmarkResult,
    WeakAreas,
)

router = APIRouter(tags=["study"])

From = Annotated[date, Query(alias="from")]
To = Annotated[date, Query(alias="to")]


@router.post("/study/marks", response_model=MarkResult)
def mark(body: MarkIn, db: Db, account: CurrentAccount, today: Today) -> MarkResult:
    """Preview (apply=false) or log a pass on a concept, cascading to its descendants."""
    raise not_implemented()


@router.delete("/study/marks", response_model=UnmarkResult)
def unmark(
    db: Db,
    account: CurrentAccount,
    concept_id: int,
    pass_no: PassNo,
    confirm: int | None = Query(None, description="`confirm` from the preview; applies it"),
) -> UnmarkResult:
    """Without `confirm`: a preview. With a stale `confirm`: 409 confirm_mismatch."""
    raise not_implemented()


@router.get("/calendar", response_model=Calendar)
def calendar(start: From, end: To, db: Db, account: CurrentAccount, today: Today) -> Calendar:
    """Planned vs learnt per day, both ends inclusive (at most 92 days)."""
    raise not_implemented()


@router.get("/plan", response_model=PlanList)
def plan(start: From, end: To, db: Db, account: CurrentAccount, today: Today) -> PlanList:
    """Plan entries in the range; missed entries are rolled over (and flagged) first."""
    raise not_implemented()


@router.post("/plan/draft", response_model=PlanDraft)
def draft_plan(body: PlanDraftIn, db: Db, account: CurrentAccount, today: Today) -> PlanDraft:
    """Draft auto entries for every unplanned pass; manual entries are never touched."""
    raise not_implemented()


@router.patch("/plan/entries/{entry_id}", response_model=PlanEntryOut)
def move_plan_entry(
    entry_id: int, body: PlanEntryPatch, db: Db, account: CurrentAccount, today: Today
) -> PlanEntryOut:
    raise not_implemented()


@router.get("/revision-queue", response_model=RevisionQueue)
def revision_queue(db: Db, account: CurrentAccount, today: Today) -> RevisionQueue:
    raise not_implemented()


@router.get("/weak-areas", response_model=WeakAreas)
def weak_areas(
    db: Db,
    account: CurrentAccount,
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> WeakAreas:
    raise not_implemented()


@router.get("/progress", response_model=Progress)
def progress(db: Db, account: CurrentAccount) -> Progress:
    raise not_implemented()
