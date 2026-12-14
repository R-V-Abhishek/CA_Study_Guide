"""Revision sheets (R1 lane A). Signatures and response models are frozen (L0); lane A fills
the bodies. Only `published` sheets are served."""

from typing import Annotated

from fastapi import APIRouter, Query

from castudy.api.deps import CurrentAccount, Db
from castudy.api.problems import ApiError
from castudy.api.schemas import FlagIn, FlagOut, SheetList, SheetOut

router = APIRouter(tags=["sheets"])


def not_built() -> ApiError:
    return ApiError(501, "not_built", "revision sheets are not built yet")


@router.get("/sheets", response_model=SheetList)
def list_sheets(
    db: Db,
    account: CurrentAccount,
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
) -> SheetList:
    """The published units with their status, block count, exam marks and attempts."""
    raise not_built()


@router.get("/sheets/{sheet_id}", response_model=SheetOut)
def get_sheet(sheet_id: int, db: Db, account: CurrentAccount) -> SheetOut:
    """Sections, blocks, citations, the exam strip, "Examiner said" and the weightage."""
    raise not_built()


@router.post("/sheets/blocks/{block_id}/flags", response_model=FlagOut, status_code=201)
def flag_block(block_id: int, body: FlagIn, db: Db, account: CurrentAccount) -> FlagOut:
    """Report a block as wrong; a later development pass redrafts it."""
    raise not_built()
