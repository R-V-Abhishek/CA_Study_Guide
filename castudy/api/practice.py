"""Practice, attempts and timed mocks (lane A). Signatures are frozen (L0)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from castudy.api.deps import CurrentAccount, Db
from castudy.api.library import build_item_detail
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, encode_cursor
from castudy.api.problems import ApiError, not_found
from castudy.api.schemas import (
    AttemptIn,
    AttemptOut,
    ImportedMock,
    ItemKind,
    Mock,
    MockAnswerIn,
    MockIn,
    MockList,
    MockQuestionResult,
    MockResult,
    MockSummary,
    NextItem,
    PracticeMode,
)
from castudy.db.models import Account, Attempt, Document, Item, MockSession, SourceItem
from castudy.library.query import document_ref
from castudy.practice import blueprint as bp
from castudy.practice.attempts import awarded, next_item_id, score_answer

router = APIRouter(tags=["practice"])
CENT = Decimal("0.01")


@router.get("/practice/next", response_model=NextItem)
def practice_next(
    db: Db,
    account: CurrentAccount,
    concept: int | None = None,
    document: int | None = None,
    mode: PracticeMode = "unattempted",
    kind: ItemKind | None = None,
    include_outdated: bool | None = None,  # None: the account's show_outdated setting (O5)
) -> NextItem:
    """The next item in a concept subtree or a document; exactly one of concept/document."""
    if include_outdated is None:
        row = db.get_one(Account, account.id)
        include_outdated = bool(row.settings.get("show_outdated", False))
    item_id, remaining = next_item_id(
        db,
        account.id,
        concept=concept,
        document=document,
        mode=mode,
        kind=kind,
        include_outdated=include_outdated,
    )
    detail = build_item_detail(db, account.id, item_id) if item_id is not None else None
    return NextItem(item=detail, remaining=remaining)


def _store_attempt(db: Session, account_id: int, body: AttemptIn, mock_id: int | None) -> Attempt:
    item = db.get(Item, body.item_id)
    if item is None:
        raise not_found("item", body.item_id)
    if item.status != "published" and mock_id is None:
        raise ApiError(409, "item_unavailable", "this item is under review")
    choice, correct, grade = score_answer(item, body)
    attempt = None
    if mock_id is not None:
        attempt = db.scalars(
            select(Attempt).where(Attempt.mock_session_id == mock_id, Attempt.item_id == item.id)
        ).first()
    if attempt is None:
        attempt = Attempt(account_id=account_id, item_id=item.id, mock_session_id=mock_id)
        db.add(attempt)
    attempt.mcq_choice, attempt.correct, attempt.grade = choice, correct, grade
    attempt.seconds = body.seconds
    attempt.attempted_at = datetime.now(UTC)
    db.commit()
    return attempt


@router.post("/attempts", response_model=AttemptOut, status_code=201)
def create_attempt(body: AttemptIn, db: Db, account: CurrentAccount) -> AttemptOut:
    """MCQs are scored against the key; other kinds store the self-grade."""
    return AttemptOut.model_validate(_store_attempt(db, account.id, body, None))


# ------------------------------------------------------------------------------ mocks


def _get_mock(db: Session, account_id: int, mock_id: int) -> MockSession:
    mock = db.get(MockSession, mock_id)
    if mock is None or mock.account_id != account_id:
        raise not_found("mock", mock_id)
    if mock.document_id is None:  # imported from v1: a score only, no paper or questions
        raise ApiError(409, "imported_mock", "this mock was imported from v1 and has no questions")
    return mock


def _deadline(mock: MockSession) -> datetime | None:
    return mock.started_at + timedelta(seconds=mock.time_limit_s) if mock.time_limit_s else None


def _mock_out(db: Session, mock: MockSession) -> Mock:
    assert mock.document_id is not None
    document = db.get_one(Document, mock.document_id)
    source = db.get_one(SourceItem, document.source_item_id)
    blueprint = bp.thaw(mock.composition)
    answers = db.scalars(
        select(Attempt).where(Attempt.mock_session_id == mock.id).order_by(Attempt.id)
    ).all()
    return Mock(
        id=mock.id,
        document=document_ref(document, source),
        time_limit_s=mock.time_limit_s,
        started_at=mock.started_at,
        deadline=_deadline(mock),
        finished_at=mock.finished_at,
        max_marks=mock.max_marks,
        score=mock.score,
        questions=bp.question_models(blueprint),
        choices=bp.group_models(blueprint),
        answers=[AttemptOut.model_validate(a) for a in answers],
    )


@router.post("/mocks", response_model=Mock, status_code=201)
def create_mock(body: MockIn, db: Db, account: CurrentAccount) -> Mock:
    document = db.get(Document, body.document_id)
    if document is None:
        raise not_found("document", body.document_id)
    blueprint = bp.load_blueprint(db, document)
    if not bp.reconciles(blueprint, document):
        raise ApiError(
            422, "not_mockable", "this paper's questions do not add up to its maximum marks"
        )
    assert document.max_marks is not None
    limit = body.time_limit_s or int(document.max_marks * bp.SECONDS_PER_MARK)
    mock = MockSession(
        account_id=account.id,
        document_id=document.id,
        time_limit_s=limit,
        composition=bp.freeze(blueprint),
        max_marks=document.max_marks,
    )
    db.add(mock)
    db.commit()
    return _mock_out(db, mock)


@router.get("/mocks", response_model=MockList)
def list_mocks(
    db: Db,
    account: CurrentAccount,
    finished: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> MockList:
    """The account's mocks, newest first; `finished=false` lists the ones still open."""
    stmt = select(MockSession).where(MockSession.account_id == account.id)
    if finished is not None:
        done = MockSession.finished_at.is_not(None)
        stmt = stmt.where(done if finished else ~done)
    position = decode_cursor(cursor)
    if position:
        stmt = stmt.where(MockSession.id < int(position[0]))
    found = list(db.scalars(stmt.order_by(MockSession.id.desc()).limit(limit + 1)))
    more = len(found) > limit
    found = found[:limit]
    refs = {}
    doc_ids = {m.document_id for m in found if m.document_id is not None}
    if doc_ids:
        rows = db.execute(
            select(Document, SourceItem)
            .join(SourceItem, SourceItem.id == Document.source_item_id)
            .where(Document.id.in_(doc_ids))
        ).all()
        refs = {d.id: document_ref(d, s) for d, s in rows}
    return MockList(
        items=[
            MockSummary(
                id=m.id,
                document=refs.get(m.document_id) if m.document_id is not None else None,
                time_limit_s=m.time_limit_s,
                started_at=m.started_at,
                deadline=_deadline(m),
                finished_at=m.finished_at,
                max_marks=m.max_marks,
                score=m.score,
                imported=_imported(m),
            )
            for m in found
        ],
        next_cursor=encode_cursor([found[-1].id]) if more else None,
    )


def _imported(mock: MockSession) -> ImportedMock | None:
    """The v1 label and paper of an imported mock (C4); None for mocks started here.

    The v1 importer writes `{"v1": {"label", "paper", "attempt", "notes"}}`, where `paper` is a
    paper code such as "P4", or v1's raw id when it had no code.
    """
    if mock.document_id is not None or "v1" not in mock.composition:
        return None
    v1 = mock.composition["v1"]
    code = str(v1["paper"])
    return ImportedMock(
        label=v1["label"],
        paper=int(code[1:]) if code.startswith("P") and code[1:].isdigit() else None,
    )


@router.get("/mocks/{mock_id}", response_model=Mock)
def get_mock(mock_id: int, db: Db, account: CurrentAccount) -> Mock:
    return _mock_out(db, _get_mock(db, account.id, mock_id))


@router.post("/mocks/{mock_id}/answers", response_model=AttemptOut, status_code=201)
def answer_mock(mock_id: int, body: MockAnswerIn, db: Db, account: CurrentAccount) -> AttemptOut:
    """One answer per item per mock; a repeat replaces it until the mock is finished."""
    mock = _get_mock(db, account.id, mock_id)
    deadline = _deadline(mock)
    if mock.finished_at is not None:
        raise ApiError(409, "mock_finished", "this mock is finished")
    if deadline is not None and datetime.now(UTC) > deadline:
        raise ApiError(409, "mock_expired", "the time limit of this mock has passed")
    blueprint = bp.thaw(mock.composition)
    question = blueprint.by_id.get(body.item_id)
    if question is None:
        raise ApiError(422, "not_in_mock", f"item {body.item_id} is not a question of this mock")
    if question.children:
        raise ApiError(422, "not_answerable", "answer the parts of this question")
    try:
        attempt = _store_attempt(db, account.id, body, mock.id)
    except IntegrityError as exc:  # two concurrent first answers
        db.rollback()
        raise ApiError(409, "answer_conflict", "try again") from exc
    return AttemptOut.model_validate(attempt)


@router.post("/mocks/{mock_id}/finish", response_model=MockResult)
def finish_mock(mock_id: int, db: Db, account: CurrentAccount) -> MockResult:
    mock = _get_mock(db, account.id, mock_id)
    blueprint = bp.thaw(mock.composition)
    attempts = db.scalars(select(Attempt).where(Attempt.mock_session_id == mock.id)).all()
    values: dict[int, Decimal] = {
        a.item_id: awarded(blueprint.by_id[a.item_id].marks, a).quantize(CENT) for a in attempts
    }
    total, counted = bp.score(blueprint, values)
    if mock.finished_at is None:
        mock.finished_at = datetime.now(UTC)
        mock.score = total
        db.commit()
    return MockResult(
        mock=_mock_out(db, mock),
        results=[
            MockQuestionResult(
                item_id=q.item_id,
                number=q.number,
                marks=q.marks,
                awarded=values.get(q.item_id, bp.ZERO),
                counted=q.item_id in counted,
            )
            for q in blueprint.questions
            if not q.children
        ],
    )
