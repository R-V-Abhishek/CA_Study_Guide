"""Exam <-> practice links by 5-word shingles (lane B; analyses 8 and 9)."""

from sqlalchemy.orm import Session

from castudy.analysis.common import LinkSummary


def rebuild_links(session: Session, papers: frozenset[int]) -> dict[int, LinkSummary]:
    """Replace `item_link` rows whose exam item belongs to `papers`; never commits."""
    return {}
