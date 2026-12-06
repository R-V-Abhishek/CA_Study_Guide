"""Notes on items and concepts (lane A). Signatures are frozen (L0)."""

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from castudy.api.deps import CurrentAccount, Db
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, encode_cursor
from castudy.api.problems import not_found
from castudy.api.schemas import NoteIn, NoteList, NoteOut, NotePatch
from castudy.db.models import Concept, ImportRecord, Item, Note

router = APIRouter(tags=["notes"])


def _out(db: Db, notes: list[Note]) -> list[NoteOut]:
    imported = set(
        db.scalars(
            select(ImportRecord.target_id).where(
                ImportRecord.target_table == "note",
                ImportRecord.target_id.in_([n.id for n in notes]),
            )
        )
    )
    return [
        NoteOut(
            id=n.id,
            item_id=n.item_id,
            concept_id=n.concept_id,
            body=n.body,
            created_at=n.created_at,
            updated_at=n.updated_at,
            imported=n.id in imported,
        )
        for n in notes
    ]


def _get(db: Db, account_id: int, note_id: int) -> Note:
    note = db.scalars(select(Note).where(Note.id == note_id, Note.account_id == account_id)).first()
    if note is None:
        raise not_found("note", note_id)
    return note


@router.get("/notes", response_model=NoteList)
def list_notes(
    db: Db,
    account: CurrentAccount,
    item: int | None = None,
    concept: int | None = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> NoteList:
    stmt = select(Note).where(Note.account_id == account.id).order_by(Note.id.desc())
    if item is not None:
        stmt = stmt.where(Note.item_id == item)
    if concept is not None:
        stmt = stmt.where(Note.concept_id == concept)
    position = decode_cursor(cursor)
    if position:
        stmt = stmt.where(Note.id < int(position[0]))
    found = list(db.scalars(stmt.limit(limit + 1)))
    more = len(found) > limit
    found = found[:limit]
    return NoteList(
        items=_out(db, found), next_cursor=encode_cursor([found[-1].id]) if more else None
    )


@router.post("/notes", response_model=NoteOut, status_code=201)
def create_note(body: NoteIn, db: Db, account: CurrentAccount) -> NoteOut:
    if body.item_id is not None and db.get(Item, body.item_id) is None:
        raise not_found("item", body.item_id)
    if body.concept_id is not None and db.get(Concept, body.concept_id) is None:
        raise not_found("concept", body.concept_id)
    note = Note(
        account_id=account.id, item_id=body.item_id, concept_id=body.concept_id, body=body.body
    )
    db.add(note)
    db.commit()
    return _out(db, [note])[0]


@router.get("/notes/{note_id}", response_model=NoteOut)
def get_note(note_id: int, db: Db, account: CurrentAccount) -> NoteOut:
    return _out(db, [_get(db, account.id, note_id)])[0]


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(note_id: int, body: NotePatch, db: Db, account: CurrentAccount) -> NoteOut:
    note = _get(db, account.id, note_id)
    note.body = body.body
    note.updated_at = func.now()
    db.commit()
    return _out(db, [note])[0]


@router.delete("/notes/{note_id}", status_code=204, response_class=Response)
def delete_note(note_id: int, db: Db, account: CurrentAccount) -> Response:
    db.delete(_get(db, account.id, note_id))
    db.commit()
    return Response(status_code=204)
