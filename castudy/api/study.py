"""Study tracking, calendar, plan, revisions, weak areas and progress (lane B).

Signatures are frozen (L0). Rules: `castudy.study.rules`; planner: `castudy.study.planner`.
"""

from collections import defaultdict
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BeforeValidator
from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from castudy.api.deps import CurrentAccount, Db, Today
from castudy.api.problems import ApiError, not_found
from castudy.api.schemas import (
    Calendar,
    CalendarDay,
    ConceptRef,
    EntryMarkChange,
    EntryMarksIn,
    EntryMarksResult,
    MarkIn,
    MarkResult,
    OverloadWeek,
    PaperProgress,
    PassNo,
    PassProgress,
    PlanDraft,
    PlanDraftIn,
    PlanEntryOut,
    PlanEntryPatch,
    PlanList,
    Progress,
    RevisionDue,
    RevisionQueue,
    StudyMark,
    StudySettings,
    UnmarkResult,
    UnplacedPass,
    VanishedProgress,
    WeakArea,
    WeakAreas,
)
from castudy.api.session import load_settings
from castudy.db.models import Account, Attempt, ItemConcept, PlanEntry, StudyLog
from castudy.study import planner, revision, rules, store, weak
from castudy.study.tree import leaf_progress

router = APIRouter(tags=["study"])

From = Annotated[date, Query(alias="from")]
To = Annotated[date, Query(alias="to")]


def _ref(ctx: store.Context, concept_id: int) -> ConceptRef:
    row = ctx.rows[concept_id]
    return ConceptRef(
        id=row.id,
        path=row.path,
        title=row.title,
        paper=row.paper,
        kind=row.kind,  # type: ignore[arg-type]
    )


def _chapter(ctx: store.Context, concept_id: int) -> ConceptRef | None:
    """The nearest chapter at or above a concept, else the nearest module, else None (C2)."""
    module: int | None = None
    current: int | None = concept_id
    while current is not None:
        row = ctx.rows[current]
        if row.kind == "chapter":
            return _ref(ctx, current)
        if row.kind == "module" and module is None:
            module = current
        current = row.parent_id
    return _ref(ctx, module) if module is not None else None


def _settings(db: Session, account_id: int) -> StudySettings:
    account = db.get(Account, account_id)
    assert account is not None
    return load_settings(account)


def _live(ctx: store.Context, concept_id: int) -> None:
    if concept_id not in ctx.tree.nodes:
        raise not_found("concept", concept_id)


def _rolled(
    db: Session, ctx: store.Context, account_id: int, st: StudySettings, today: date
) -> None:
    store.roll_over_missed(
        db,
        ctx,
        account_id,
        st.papers,
        st.daily_pages,
        float(st.hours_per_week),
        st.minutes_per_topic,
        st.study_weekdays,
        today,
    )


def _entry_out(
    ctx: store.Context, entry: PlanEntry | planner.DraftEntry, done_keys: set[tuple[int, int]]
) -> PlanEntryOut:
    if isinstance(entry, PlanEntry):
        return PlanEntryOut(
            id=entry.id,
            concept=_ref(ctx, entry.concept_id),
            pass_no=entry.pass_no,  # type: ignore[arg-type]
            day=entry.day,
            planned_day=entry.planned_day,
            origin=entry.origin,  # type: ignore[arg-type]
            rolled_over=entry.day != entry.planned_day,
            done=(entry.concept_id, entry.pass_no) in done_keys,
            pages=ctx.weight(entry.concept_id, entry.pass_no),
            chapter=_chapter(ctx, entry.concept_id),
            sheet_id=ctx.sheet_ids.get(entry.concept_id),
        )
    return PlanEntryOut(
        id=None,
        concept=_ref(ctx, entry.concept_id),
        pass_no=entry.pass_no,  # type: ignore[arg-type]
        day=entry.day,
        planned_day=entry.day,
        origin="auto",
        rolled_over=False,
        done=False,
        pages=entry.weight,
        chapter=_chapter(ctx, entry.concept_id),
        sheet_id=ctx.sheet_ids.get(entry.concept_id),
    )


def _done_keys(done: rules.Done) -> set[tuple[int, int]]:
    return {(c, p) for p, rows in done.items() for c in rows}


def _mark_out(ctx: store.Context, row: StudyLog) -> StudyMark:
    via = row.via
    if row.cascade_root_id is not None:
        root_path = ctx.rows[row.cascade_root_id].path
        if root_path.startswith(ctx.rows[row.concept_id].path + "/"):
            via = "auto"  # an ancestor completed by the marked concept
    return StudyMark(
        concept=_ref(ctx, row.concept_id),
        pass_no=row.pass_no,  # type: ignore[arg-type]
        day=row.day,
        via=via,  # type: ignore[arg-type]
        cascade_root_id=row.cascade_root_id,
    )


@router.post("/study/marks", response_model=MarkResult)
def mark(body: MarkIn, db: Db, account: CurrentAccount, today: Today) -> MarkResult:
    """Preview (apply=false) or log a pass on a concept, cascading to its descendants."""
    ctx = store.load_context(db)
    _live(ctx, body.concept_id)
    done = store.done_map(store.load_log(db, account.id))
    try:
        plan_ = rules.plan_mark(ctx.tree, done, body.concept_id, body.pass_no)
    except rules.PassOrderError as error:
        raise ApiError(409, "pass_order", str(error)) from error
    if body.apply and not plan_.already_done:
        rows = [StudyLog(concept_id=body.concept_id, via="direct", cascade_root_id=None)]
        rows += [
            StudyLog(concept_id=i, via="cascade", cascade_root_id=body.concept_id)
            for i in (*plan_.cascaded, *plan_.auto)
        ]
        for row in rows:
            row.account_id = account.id
            row.pass_no = body.pass_no
            row.day = body.day
        db.add_all(rows)
        db.commit()
    return MarkResult(
        applied=body.apply and not plan_.already_done,
        concept=_ref(ctx, body.concept_id),
        pass_no=body.pass_no,
        day=body.day,
        already_done=plan_.already_done,
        cascaded=[_ref(ctx, i) for i in plan_.cascaded],
        auto_completed=[_ref(ctx, i) for i in plan_.auto],
    )


@router.delete("/study/marks", response_model=UnmarkResult)
def unmark(
    db: Db,
    account: CurrentAccount,
    concept_id: int,
    pass_no: Annotated[PassNo, BeforeValidator(int)],  # query strings: "1" is not Literal[1]
    confirm: int | None = Query(None, description="`confirm` from the preview; applies it"),
) -> UnmarkResult:
    """Without `confirm`: a preview. With a stale `confirm`: 409 confirm_mismatch."""
    ctx = store.load_context(db)
    _live(ctx, concept_id)
    done = store.done_map(store.load_log(db, account.id))
    try:
        plan_ = rules.plan_unmark(ctx.tree, done, concept_id, pass_no)
    except rules.PassOrderError as error:
        raise ApiError(409, "pass_order", str(error)) from error
    removed = len(plan_.removed)
    if confirm is not None:
        if confirm != removed:
            raise ApiError(
                409, "confirm_mismatch", f"confirm is {confirm} but {removed} rows would go"
            )
        store.delete_log(db, account.id, pass_no, [*plan_.removed, *plan_.reopened])
        db.commit()
    return UnmarkResult(
        applied=confirm is not None,
        concept=_ref(ctx, concept_id),
        pass_no=pass_no,
        removed=removed,
        reopened=[_ref(ctx, i) for i in plan_.reopened],
        confirm=removed,
    )


def _entry_targets(
    db: Session, ctx: store.Context, account_id: int, entry_ids: list[int]
) -> list[tuple[int, int]]:
    wanted = set(entry_ids)
    entries = db.scalars(
        select(PlanEntry)
        .where(PlanEntry.account_id == account_id, PlanEntry.id.in_(wanted))
        .order_by(PlanEntry.id)
    ).all()
    missing = wanted - {entry.id for entry in entries}
    if missing:
        raise not_found("plan entry", min(missing))
    for entry in entries:
        _live(ctx, entry.concept_id)
    return [(entry.concept_id, entry.pass_no) for entry in entries]


def _entry_marks_out(
    ctx: store.Context, body: EntryMarksIn, today: date, changes: list[rules.LogChange]
) -> EntryMarksResult:
    return EntryMarksResult(
        applied=body.apply and bool(changes),
        day=today,
        changes=[
            EntryMarkChange(
                concept=_ref(ctx, change.concept_id),
                pass_no=change.pass_no,  # type: ignore[arg-type]
                direct=change.root_id is None,
            )
            for change in changes
        ],
    )


@router.post("/study/entry-marks", response_model=EntryMarksResult)
def mark_entries(
    body: EntryMarksIn, db: Db, account: CurrentAccount, today: Today
) -> EntryMarksResult:
    """Preview (apply=false) or log today the topics of several plan entries, all or none."""
    ctx = store.load_context(db)
    targets = _entry_targets(db, ctx, account.id, body.entry_ids)
    done = store.done_map(store.load_log(db, account.id))
    try:
        changes = rules.plan_mark_many(ctx.tree, done, targets, today, body.include_earlier)
    except rules.PassOrderError as error:
        raise ApiError(409, "pass_order", str(error)) from error
    if body.apply and changes:
        db.add_all(
            StudyLog(
                account_id=account.id,
                concept_id=change.concept_id,
                pass_no=change.pass_no,
                day=today,
                via="direct" if change.root_id is None else "cascade",
                cascade_root_id=change.root_id,
            )
            for change in changes
        )
        db.commit()
    return _entry_marks_out(ctx, body, today, changes)


@router.post("/study/entry-marks/undo", response_model=EntryMarksResult)
def unmark_entries(
    body: EntryMarksIn, db: Db, account: CurrentAccount, today: Today
) -> EntryMarksResult:
    """Preview (apply=false) or remove the marks of several plan entries, all or none."""
    ctx = store.load_context(db)
    targets = _entry_targets(db, ctx, account.id, body.entry_ids)
    done = store.done_map(store.load_log(db, account.id))
    try:
        changes = rules.plan_unmark_many(ctx.tree, done, targets, today, body.include_earlier)
    except rules.PassOrderError as error:
        raise ApiError(409, "pass_order", str(error)) from error
    if body.apply and changes:
        by_pass: defaultdict[int, list[int]] = defaultdict(list)
        for change in changes:
            by_pass[change.pass_no].append(change.concept_id)
        for pass_no, concept_ids in by_pass.items():
            store.delete_log(db, account.id, pass_no, concept_ids)
        db.commit()
    return _entry_marks_out(ctx, body, today, changes)


@router.get("/calendar", response_model=Calendar)
def calendar(start: From, end: To, db: Db, account: CurrentAccount, today: Today) -> Calendar:
    """Planned vs learnt per day, both ends inclusive (at most 92 days)."""
    if end < start:
        raise ApiError(400, "range_invalid", "`to` is before `from`")
    if (end - start).days + 1 > 92:
        raise ApiError(400, "range_too_long", "the calendar range is at most 92 days")
    ctx = store.load_context(db)
    _rolled(db, ctx, account.id, _settings(db, account.id), today)
    done_keys = {
        (c, p)
        for c, p in db.execute(
            select(StudyLog.concept_id, StudyLog.pass_no).where(StudyLog.account_id == account.id)
        )
    }
    planned: defaultdict[date, list[PlanEntryOut]] = defaultdict(list)
    for entry in db.scalars(
        select(PlanEntry)
        .where(PlanEntry.account_id == account.id, PlanEntry.day.between(start, end))
        .order_by(PlanEntry.day, PlanEntry.pass_no, PlanEntry.id)
    ):
        planned[entry.day].append(_entry_out(ctx, entry, done_keys))
    learnt: defaultdict[date, list[StudyLog]] = defaultdict(list)
    for row in db.scalars(
        select(StudyLog)
        .where(StudyLog.account_id == account.id, StudyLog.day.between(start, end))
        .order_by(StudyLog.pass_no, StudyLog.id)
    ):
        learnt[row.day].append(row)
    days = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        marks = learnt[day]
        days.append(
            CalendarDay(
                day=day,
                planned=planned[day],
                learnt=[_mark_out(ctx, m) for m in marks],
                planned_pages=sum(e.pages for e in planned[day]),
                learnt_pages=sum(
                    ctx.weight(m.concept_id, m.pass_no)
                    for m in marks
                    if ctx.tree.is_leaf(m.concept_id) or m.concept_id not in ctx.tree.nodes
                ),
            )
        )
    return Calendar(days=days)


@router.get("/plan", response_model=PlanList)
def plan(start: From, end: To, db: Db, account: CurrentAccount, today: Today) -> PlanList:
    """Plan entries in the range; missed entries are rolled over (and flagged) first."""
    if end < start:
        raise ApiError(400, "range_invalid", "`to` is before `from`")
    ctx = store.load_context(db)
    _rolled(db, ctx, account.id, _settings(db, account.id), today)
    done_keys = {
        (c, p)
        for c, p in db.execute(
            select(StudyLog.concept_id, StudyLog.pass_no).where(StudyLog.account_id == account.id)
        )
    }
    entries = db.scalars(
        select(PlanEntry)
        .where(PlanEntry.account_id == account.id, PlanEntry.day.between(start, end))
        .order_by(PlanEntry.day, PlanEntry.pass_no, PlanEntry.id)
    )
    return PlanList(entries=[_entry_out(ctx, e, done_keys) for e in entries])


@router.post("/plan/draft", response_model=PlanDraft)
def draft_plan(body: PlanDraftIn, db: Db, account: CurrentAccount, today: Today) -> PlanDraft:
    """Draft auto entries for every unplanned pass; manual entries are never touched."""
    st = _settings(db, account.id)
    if st.exam_date is None:
        raise ApiError(409, "exam_date_required", "set the exam date in /settings first")
    start = body.start or today
    ctx = store.load_context(db)
    _rolled(db, ctx, account.id, st, today)
    done = store.done_map(store.load_log(db, account.id))
    done_keys = _done_keys(done)
    units = store.unit_inputs(ctx, st.papers)
    capacity = planner.derive_capacity(
        st.daily_pages,
        float(st.hours_per_week),
        len(st.study_weekdays),
        st.minutes_per_topic,
        units,
    )
    replace: list[int] = []
    held: list[planner.Held] = []
    for entry in db.scalars(select(PlanEntry).where(PlanEntry.account_id == account.id)):
        if (entry.concept_id, entry.pass_no) in done_keys:
            continue
        if entry.origin == "auto" and entry.day >= start:
            replace.append(entry.id)
        else:
            held.append(
                planner.Held(
                    entry.concept_id,
                    entry.pass_no,
                    entry.day,
                    ctx.weight(entry.concept_id, entry.pass_no),
                )
            )
    result = planner.draft(
        units, done, held, start, st.exam_date, capacity, st.study_weekdays, st.revision_intervals
    )
    if body.apply:
        db.execute(delete(PlanEntry).where(PlanEntry.id.in_(replace)))
        rows = [
            PlanEntry(
                account_id=account.id,
                concept_id=e.concept_id,
                pass_no=e.pass_no,
                day=e.day,
                planned_day=e.day,
                origin="auto",
            )
            for e in result.entries
        ]
        db.add_all(rows)
        db.commit()
        out = [_entry_out(ctx, row, done_keys) for row in rows]
    else:
        out = [_entry_out(ctx, e, done_keys) for e in result.entries]
    return PlanDraft(
        applied=body.apply,
        fits=result.fits,
        pages_per_day=capacity,
        study_days=result.study_days,
        pages=sum(e.weight for e in result.entries),
        entries=out,
        overload=[
            OverloadWeek(week_start=w, planned_pages=p, capacity_pages=c)
            for w, p, c in result.overload
        ],
        unplaced=[_ref(ctx, i) for i in result.unplaced],
        unplaced_by_pass=[
            UnplacedPass(pass_no=p, count=n)  # type: ignore[arg-type]
            for p, n in sorted(result.unplaced_by_pass.items())
        ],
    )


@router.patch("/plan/entries/{entry_id}", response_model=PlanEntryOut)
def move_plan_entry(
    entry_id: int, body: PlanEntryPatch, db: Db, account: CurrentAccount, today: Today
) -> PlanEntryOut:
    entry = db.get(PlanEntry, entry_id)
    if entry is None or entry.account_id != account.id:
        raise not_found("plan entry", entry_id)
    entry.day = entry.planned_day = body.day
    entry.origin = "manual"
    entry.rolled_at = None
    db.commit()
    ctx = store.load_context(db)
    done = store.done_map(store.load_log(db, account.id))
    return _entry_out(ctx, entry, _done_keys(done))


@router.get("/revision-queue", response_model=RevisionQueue)
def revision_queue(db: Db, account: CurrentAccount, today: Today) -> RevisionQueue:
    st = _settings(db, account.id)
    ctx = store.load_context(db)
    done = store.done_map(store.load_log(db, account.id))
    queue = revision.revision_queue(ctx.tree, done, st.revision_intervals, st.exam_date, today)
    return RevisionQueue(
        entries=[
            RevisionDue(
                concept=_ref(ctx, d.concept_id),
                pass_no=d.pass_no,  # type: ignore[arg-type]
                due=d.due,
                previous_done=d.previous_done,
                overdue_days=d.overdue_days,
                compressed=d.compressed,
                sheet_id=ctx.sheet_ids.get(d.concept_id),
            )
            for d in queue
        ]
    )


@router.get("/weak-areas", response_model=WeakAreas)
def weak_areas(
    db: Db,
    account: CurrentAccount,
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> WeakAreas:
    score = case(
        (Attempt.correct.is_(True), 1.0),
        (Attempt.correct.is_(False), 0.0),
        (Attempt.grade == "got", 1.0),
        (Attempt.grade == "partly", 0.5),
        else_=0.0,
    )
    got = case(((Attempt.correct.is_(True)) | (Attempt.grade == "got"), 1), else_=0)
    partly = case((Attempt.grade == "partly", 1), else_=0)
    missed = case(((Attempt.correct.is_(False)) | (Attempt.grade == "missed"), 1), else_=0)
    rows = db.execute(
        select(
            ItemConcept.concept_id,
            func.count(),
            func.sum(score),
            func.sum(got),
            func.sum(partly),
            func.sum(missed),
            func.max(Attempt.attempted_at),
        )
        .join(ItemConcept, (ItemConcept.item_id == Attempt.item_id) & ItemConcept.is_primary)
        .where(Attempt.account_id == account.id)
        .group_by(ItemConcept.concept_id)
    ).all()
    ctx = store.load_context(db)
    ranked = weak.weakest(
        [weak.Aggregate(c, n, float(s), g, p, m, last) for c, n, s, g, p, m, last in rows],
        {i: r.parent_id for i, r in ctx.rows.items()},
        {i: r.kind for i, r in ctx.rows.items()},
        {i: r.paper for i, r in ctx.rows.items()},
        paper,
        limit,
    )
    return WeakAreas(
        entries=[
            WeakArea(
                concept=_ref(ctx, a.concept_id),
                attempts=a.attempts,
                score=round(a.score_sum / a.attempts, 4),
                got=a.got,
                partly=a.partly,
                missed=a.missed,
                last_attempted=a.last_attempted,
            )
            for a in ranked
        ]
    )


@router.get("/progress", response_model=Progress)
def progress(db: Db, account: CurrentAccount) -> Progress:
    ctx = store.load_context(db)
    log = store.load_log(db, account.id)
    pairs = [(r.concept_id, r.pass_no) for r in log if r.concept_id in ctx.tree.nodes]
    counts = leaf_progress(ctx.tree, pairs)
    done_one = {c for c, p in pairs if p == 1}
    papers = []
    for root in ctx.tree.roots():
        node = ctx.tree.nodes[root]
        leaves = ctx.tree.leaves(root)
        papers.append(
            PaperProgress(
                paper=node.paper,
                passes=[
                    PassProgress(pass_no=p, done=d, total=t)  # type: ignore[arg-type]
                    for p, (d, t) in sorted(counts[root].items())
                ],
                pages_done=sum(ctx.tree.nodes[i].pages for i in leaves if i in done_one),
                pages_total=sum(ctx.tree.nodes[i].pages for i in leaves),
            )
        )
    gone = [i for i in ctx.rows if i not in ctx.tree.nodes]
    totals = store.count_rows(db, account.id, gone) if gone else {}
    vanished = [
        VanishedProgress(concept_id=i, path=ctx.rows[i].path, title=ctx.rows[i].title, rows=n)
        for i, n in sorted(totals.items())
        if n
    ]
    return Progress(papers=sorted(papers, key=lambda p: p.paper), vanished=vanished)
