"""Exam slots and mark attribution (lane A; contracts 1 and 2)."""

from sqlalchemy.orm import Session

from castudy.analysis.common import SlotSummary


def rebuild_slots(session: Session, papers: frozenset[int]) -> dict[int, SlotSummary]:
    """Replace `exam_slot`/`exam_mark` rows for `papers`; never commits."""
    return {}
