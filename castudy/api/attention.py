"""Needs-attention queue, manual tags and flags (lane A). Signatures are frozen (L0)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from castudy.api.deps import CurrentAccount, Db
from castudy.api.library import build_item_detail
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit
from castudy.api.problems import not_found
from castudy.api.schemas import (
    AttentionKind,
    AttentionList,
    FlagIn,
    FlagOut,
    FlagPatch,
    ItemDetail,
    ManualTagIn,
)
from castudy.concepts.manual import set_manual_primary
from castudy.db.models import Concept, Flag, Item
from castudy.library.attention import KINDS, attention_counts, attention_page, flag_out

router = APIRouter(tags=["attention"])


@router.get("/attention", response_model=AttentionList)
def attention(
    db: Db,
    account: CurrentAccount,
    kind: AttentionKind | None = None,
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
    family: str | None = Query(None, description="Source category, e.g. mtp"),
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> AttentionList:
    """Extract problems, tag leftovers (reason and best guess) and open flags."""
    page = attention_page(
        db, account.id, kind=kind, paper=paper, family=family, cursor=cursor, limit=limit
    )
    counts = attention_counts(db, account.id, paper, family)
    assert set(counts) == set(KINDS)
    return AttentionList(items=page.entries, counts=counts, next_cursor=page.next_cursor)


@router.put("/items/{item_id}/tags", response_model=ItemDetail)
def set_manual_tag(item_id: int, body: ManualTagIn, db: Db, account: CurrentAccount) -> ItemDetail:
    """Make `concept_id` the item's manual primary; automatic tags stay as non-primary."""
    if db.get(Item, item_id) is None:
        raise not_found("item", item_id)
    if db.get(Concept, body.concept_id) is None:
        raise not_found("concept", body.concept_id)
    set_manual_primary(db, item_id, body.concept_id, {"manual": True, "account_id": account.id})
    db.commit()
    return build_item_detail(db, account.id, item_id)


@router.post("/items/{item_id}/flags", response_model=FlagOut, status_code=201)
def create_flag(item_id: int, body: FlagIn, db: Db, account: CurrentAccount) -> FlagOut:
    if db.get(Item, item_id) is None:
        raise not_found("item", item_id)
    flag = Flag(account_id=account.id, item_id=item_id, reason=body.reason)
    db.add(flag)
    db.commit()
    return flag_out(flag)


@router.patch("/flags/{flag_id}", response_model=FlagOut)
def update_flag(flag_id: int, body: FlagPatch, db: Db, account: CurrentAccount) -> FlagOut:
    flag = db.scalars(select(Flag).where(Flag.id == flag_id, Flag.account_id == account.id)).first()
    if flag is None:
        raise not_found("flag", flag_id)
    flag.resolved_at = datetime.now(UTC) if body.resolved else None
    db.commit()
    return flag_out(flag)
