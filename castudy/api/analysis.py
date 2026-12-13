"""Exam pattern, provisions, marks at risk and mock analytics (A1 lane A).

Signatures and response models are frozen (L0); lane A fills the bodies.
"""

from typing import Annotated

from fastapi import APIRouter, Path

from castudy.api.deps import CurrentAccount, Db
from castudy.api.problems import ApiError
from castudy.api.schemas import (
    ChapterAnalysis,
    MarksAtRisk,
    MockAnalysis,
    ProvisionAnalysis,
    SlotMap,
)

router = APIRouter(tags=["analysis"])
PaperNo = Annotated[int, Path(ge=1, le=6)]


def not_built() -> ApiError:
    return ApiError(501, "not_built", "this analysis is not built yet")


@router.get("/analysis/papers/{paper}/slots", response_model=SlotMap)
def paper_slots(paper: PaperNo, db: Db, account: CurrentAccount) -> SlotMap:
    """Analysis 1: the slot map, question number x attempt."""
    raise not_built()


@router.get("/analysis/papers/{paper}/chapters", response_model=ChapterAnalysis)
def paper_chapters(paper: PaperNo, db: Db, account: CurrentAccount) -> ChapterAnalysis:
    """Analyses 2-4, 6, 7: heatmap, actual vs declared, ABC, type mix, skip risk."""
    raise not_built()


@router.get("/analysis/papers/{paper}/provisions", response_model=ProvisionAnalysis)
def paper_provisions(paper: PaperNo, db: Db, account: CurrentAccount) -> ProvisionAnalysis:
    """Analysis 5: the provisions, units and topics examined most."""
    raise not_built()


@router.get("/analysis/me/risk", response_model=MarksAtRisk)
def my_risk(db: Db, account: CurrentAccount) -> MarksAtRisk:
    """Analysis 11: marks at risk per chapter, from the account's attempts and study log."""
    raise not_built()


@router.get("/analysis/mocks/{mock_id}", response_model=MockAnalysis)
def mock_analysis(mock_id: int, db: Db, account: CurrentAccount) -> MockAnalysis:
    """Analysis 12: one mock's score by slot and chapter, and its pace."""
    raise not_built()
