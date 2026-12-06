"""Notes on items and concepts (lane A). Signatures are frozen (L0)."""

from fastapi import APIRouter, Response

from castudy.api.deps import CurrentAccount, Db
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit
from castudy.api.problems import not_implemented
from castudy.api.schemas import NoteIn, NoteList, NoteOut, NotePatch

router = APIRouter(tags=["notes"])


@router.get("/notes", response_model=NoteList)
def list_notes(
    db: Db,
    account: CurrentAccount,
    item: int | None = None,
    concept: int | None = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> NoteList:
    raise not_implemented()


@router.post("/notes", response_model=NoteOut, status_code=201)
def create_note(body: NoteIn, db: Db, account: CurrentAccount) -> NoteOut:
    raise not_implemented()


@router.get("/notes/{note_id}", response_model=NoteOut)
def get_note(note_id: int, db: Db, account: CurrentAccount) -> NoteOut:
    raise not_implemented()


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(note_id: int, body: NotePatch, db: Db, account: CurrentAccount) -> NoteOut:
    raise not_implemented()


@router.delete("/notes/{note_id}", status_code=204, response_class=Response)
def delete_note(note_id: int, db: Db, account: CurrentAccount) -> Response:
    raise not_implemented()
