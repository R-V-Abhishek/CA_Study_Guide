"""Examiner's comments (A1 lane C). Signatures frozen (L0)."""

from fastapi import APIRouter

from castudy.api.analysis import PaperNo, not_built
from castudy.api.deps import CurrentAccount, Db
from castudy.api.schemas import ExaminerComments

router = APIRouter(tags=["analysis"])


@router.get("/items/{item_id}/examiner-comments", response_model=ExaminerComments)
def item_examiner_comments(item_id: int, db: Db, account: CurrentAccount) -> ExaminerComments:
    """Comments on this exam item, or on the exam items it was "asked in" (score >= 0.3)."""
    raise not_built()


@router.get("/analysis/papers/{paper}/comments", response_model=ExaminerComments)
def paper_examiner_comments(
    paper: PaperNo, db: Db, account: CurrentAccount, chapter: int | None = None
) -> ExaminerComments:
    """A paper's comments, optionally only those on one chapter's items ("common mistakes")."""
    raise not_built()
