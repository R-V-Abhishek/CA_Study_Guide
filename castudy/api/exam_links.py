""" "Asked in exam" links and RTP/MTP overlap (A1 lane B). Signatures frozen (L0)."""

from fastapi import APIRouter

from castudy.api.analysis import PaperNo, not_built
from castudy.api.deps import CurrentAccount, Db
from castudy.api.schemas import ExamLinks, OverlapAnalysis

router = APIRouter(tags=["analysis"])


@router.get("/analysis/papers/{paper}/overlap", response_model=OverlapAnalysis)
def paper_overlap(paper: PaperNo, db: Db, account: CurrentAccount) -> OverlapAnalysis:
    """Analysis 9: RTP/MTP chapter coverage against the exam, with base rates."""
    raise not_built()


@router.get("/items/{item_id}/exam-links", response_model=ExamLinks)
def item_exam_links(item_id: int, db: Db, account: CurrentAccount) -> ExamLinks:
    """Analysis 8: exam questions this item reproduces, or practice items reproducing it."""
    raise not_built()
