"""A1 L0: `caf2 analyse` records one run per real rebuild and nothing on a dry run."""

import logging

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from castudy.analysis.common import ANALYSE_TRIGGER, last_generated_at
from castudy.analysis.run import run_analyse
from castudy.api.logs import RedactCallbackQuery
from castudy.db.models import IngestRun


def test_dry_run_records_nothing(engine: Engine) -> None:
    with Session(engine) as session:
        outcome = run_analyse(session, papers=None, dry_run=True, trigger=ANALYSE_TRIGGER)
        assert outcome.run_id is None
        assert session.scalar(select(func.count()).select_from(IngestRun)) == 0
        assert last_generated_at(session) is None


def test_run_records_report_and_generated_at(engine: Engine) -> None:
    with Session(engine) as session:
        outcome = run_analyse(
            session, papers=frozenset({2}), dry_run=False, trigger=ANALYSE_TRIGGER
        )
        run = session.get_one(IngestRun, outcome.run_id)
        assert run.status == "succeeded"
        assert run.report["rule_version"] == 1
        assert last_generated_at(session) == run.finished_at


def _access(path: str) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", path, "1.1", 302),
        None,
    )


def test_callback_query_is_redacted() -> None:
    record = _access("/api/auth/callback?code=secret&state=abc")
    assert RedactCallbackQuery().filter(record)
    assert "secret" not in record.getMessage()
    assert "/api/auth/callback?[redacted]" in record.getMessage()


def test_other_queries_are_kept() -> None:
    record = _access("/api/items?q=ind+as")
    RedactCallbackQuery().filter(record)
    assert "/api/items?q=ind+as" in record.getMessage()
