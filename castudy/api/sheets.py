"""Revision sheets (R1 lane A): only `published` sheets are served."""

from typing import Annotated

from fastapi import APIRouter, Query

from castudy.api.deps import CurrentAccount, Db
from castudy.api.problems import not_found
from castudy.api.schemas import FlagIn, FlagOut, SheetList, SheetOut
from castudy.db.models import Flag, SheetBlock
from castudy.library.attention import flag_out
from castudy.sheets import views

router = APIRouter(tags=["sheets"])


@router.get("/sheets", response_model=SheetList)
def list_sheets(
    db: Db,
    account: CurrentAccount,
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
) -> SheetList:
    """The published units with their status, block count, exam marks and attempts."""
    return views.list_sheets(db, paper)


@router.get("/sheets/{sheet_id}", response_model=SheetOut)
def get_sheet(sheet_id: int, db: Db, account: CurrentAccount) -> SheetOut:
    """Sections, blocks, citations, the exam strip, "Examiner said" and the weightage."""
    return views.get_sheet(db, sheet_id)


@router.post("/sheets/blocks/{block_id}/flags", response_model=FlagOut, status_code=201)
def flag_block(block_id: int, body: FlagIn, db: Db, account: CurrentAccount) -> FlagOut:
    """Report a block as wrong; a later development pass redrafts it."""
    block = db.get(SheetBlock, block_id)
    if block is None or views.published(db, block.sheet_id) is None:
        raise not_found("sheet block", block_id)
    flag = Flag(account_id=account.id, sheet_block_id=block_id, reason=body.reason)
    db.add(flag)
    db.commit()
    return flag_out(flag)
