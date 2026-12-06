"""Practice, attempts and timed mocks (lane A). Signatures are frozen (L0)."""

from fastapi import APIRouter

from castudy.api.deps import CurrentAccount, Db
from castudy.api.problems import not_implemented
from castudy.api.schemas import (
    AttemptIn,
    AttemptOut,
    ItemKind,
    Mock,
    MockAnswerIn,
    MockIn,
    MockResult,
    NextItem,
    PracticeMode,
)

router = APIRouter(tags=["practice"])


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
    raise not_implemented()


@router.post("/attempts", response_model=AttemptOut, status_code=201)
def create_attempt(body: AttemptIn, db: Db, account: CurrentAccount) -> AttemptOut:
    """MCQs are scored against the key; other kinds store the self-grade."""
    raise not_implemented()


@router.post("/mocks", response_model=Mock, status_code=201)
def create_mock(body: MockIn, db: Db, account: CurrentAccount) -> Mock:
    raise not_implemented()


@router.get("/mocks/{mock_id}", response_model=Mock)
def get_mock(mock_id: int, db: Db, account: CurrentAccount) -> Mock:
    raise not_implemented()


@router.post("/mocks/{mock_id}/answers", response_model=AttemptOut, status_code=201)
def answer_mock(mock_id: int, body: MockAnswerIn, db: Db, account: CurrentAccount) -> AttemptOut:
    """One answer per item per mock; a repeat replaces it until the mock is finished."""
    raise not_implemented()


@router.post("/mocks/{mock_id}/finish", response_model=MockResult)
def finish_mock(mock_id: int, db: Db, account: CurrentAccount) -> MockResult:
    raise not_implemented()
