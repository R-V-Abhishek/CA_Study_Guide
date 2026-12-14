"""`caf2 analyse` (contract 3): rebuild every derived A1 table in one transaction."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from castudy.analysis.comments import rebuild_comments
from castudy.analysis.common import report_json
from castudy.analysis.links import rebuild_links
from castudy.analysis.slots import rebuild_slots
from castudy.db.models import IngestRun

ALL_PAPERS = frozenset(range(1, 7))


@dataclass
class AnalyseOutcome:
    run_id: int | None  # None on a dry run
    report: dict[str, Any]


def run_analyse(
    session: Session, *, papers: frozenset[int] | None, dry_run: bool, trigger: str
) -> AnalyseOutcome:
    """Slots and attribution first, then links, then comments (they link to slot items)."""
    scope = papers or ALL_PAPERS
    started = datetime.now(UTC)
    try:
        slots = rebuild_slots(session, scope)
        links = rebuild_links(session, scope)
        comments = rebuild_comments(session, scope)
        report = report_json(slots, links, comments)
    except Exception:
        session.rollback()
        if not dry_run:
            session.add(_run(trigger, "failed", {}, started))
            session.commit()
        raise
    if dry_run:
        session.rollback()
        return AnalyseOutcome(None, report)
    run = _run(trigger, "succeeded", report, started)
    session.add(run)
    session.commit()  # the rebuilt tables and the run record land together
    return AnalyseOutcome(run.id, report)


def _run(trigger: str, status: str, report: dict[str, Any], started: datetime) -> IngestRun:
    return IngestRun(
        trigger=trigger[:64],
        status=status,
        report=report,
        started_at=started,
        finished_at=datetime.now(UTC),
    )
