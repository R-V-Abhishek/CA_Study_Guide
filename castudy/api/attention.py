"""Needs-attention queue, manual tags and flags (lane A). Signatures are frozen (L0)."""

from typing import Annotated

from fastapi import APIRouter, Query

from castudy.api.deps import CurrentAccount, Db
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit
from castudy.api.problems import not_implemented
from castudy.api.schemas import (
    AttentionKind,
    AttentionList,
    FlagIn,
    FlagOut,
    FlagPatch,
    ItemDetail,
    ManualTagIn,
)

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
    raise not_implemented()


@router.put("/items/{item_id}/tags", response_model=ItemDetail)
def set_manual_tag(item_id: int, body: ManualTagIn, db: Db, account: CurrentAccount) -> ItemDetail:
    """Make `concept_id` the item's manual primary; automatic tags stay as non-primary."""
    raise not_implemented()


@router.post("/items/{item_id}/flags", response_model=FlagOut, status_code=201)
def create_flag(item_id: int, body: FlagIn, db: Db, account: CurrentAccount) -> FlagOut:
    raise not_implemented()


@router.patch("/flags/{flag_id}", response_model=FlagOut)
def update_flag(flag_id: int, body: FlagPatch, db: Db, account: CurrentAccount) -> FlagOut:
    raise not_implemented()
