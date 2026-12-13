"""Examiner's comments: parse, key and link to exam items (lane C; analysis 10)."""

from sqlalchemy.orm import Session

from castudy.analysis.common import CommentSummary


def rebuild_comments(session: Session, papers: frozenset[int]) -> dict[int, CommentSummary]:
    """Replace `examiner_comment` rows for `papers`; never commits."""
    return {}
