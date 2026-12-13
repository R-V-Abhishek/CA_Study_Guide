"""Frozen A1 L0 contract shared by the lanes: which files are exam papers, the rule
versions, and the per-paper report each `caf2 analyse` step returns."""

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.db.models import Document, IngestRun, SourceItem

RULE_VERSION = 1  # contract 2; bump when attribution changes
LINK_METHOD = "shingle5-v1"
ANALYSE_TRIGGER = "caf2 analyse"
# May 2024: only the 70-mark descriptive part is held (S1); MCQ stats use n - 1 (contract 4).
DESCRIPTIVE_ONLY_ATTEMPTS = frozenset({"2024-05"})
SECONDS_PER_MARK = 108  # 3 h for 100 marks = 1.8 min per mark
HISTORY_NOTE = "History, not a forecast: ICAI may change the pattern."


@dataclass(frozen=True)
class ExamPaper:
    """One held exam attempt of one paper: the suggested-answer file that holds its items."""

    document_id: int
    paper: int
    attempt: str
    max_marks: Decimal | None
    choices: list[Any]  # `document.choices`: [{"pick": 4, "numbers": ["Q2", ...]}]


def exam_papers(session: Session, papers: frozenset[int] | None = None) -> list[ExamPaper]:
    """Held current-scheme exam papers (O3), by paper then attempt."""
    query = (
        select(Document, SourceItem)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .where(
            SourceItem.category == "suggested_answer",
            SourceItem.role == "answer",
            SourceItem.paper.is_not(None),
            SourceItem.attempt.is_not(None),
            Document.extract_status.in_(("ok", "attention")),
        )
        .order_by(SourceItem.paper, SourceItem.attempt)
    )
    out = []
    for document, source in session.execute(query).tuples():
        assert source.paper is not None and source.attempt is not None
        if papers is not None and source.paper not in papers:
            continue
        out.append(
            ExamPaper(
                document.id, source.paper, source.attempt, document.max_marks, document.choices
            )
        )
    return out


def last_generated_at(session: Session) -> datetime | None:
    """When `caf2 analyse` last succeeded (the API's `generated_at`)."""
    return session.scalar(
        select(IngestRun.finished_at)
        .where(IngestRun.trigger.startswith(ANALYSE_TRIGGER), IngestRun.status == "succeeded")
        .order_by(IngestRun.finished_at.desc())
        .limit(1)
    )


@dataclass
class SlotSummary:
    """Lane A's report for one paper (contract 3)."""

    attempts: int = 0
    slots: int = 0
    leaves: int = 0
    marks: Decimal = Decimal(0)  # leaf marks, OR alternatives counted once
    attributed_marks: Decimal = Decimal(0)
    not_counted: int = 0  # attention leaves

    @property
    def attributed_pct(self) -> float | None:
        return round(float(100 * self.attributed_marks / self.marks), 1) if self.marks else None


@dataclass
class LinkSummary:
    """Lane B's report for one paper."""

    asked_in_exam: int = 0
    repeat_of: int = 0
    similar: int = 0


@dataclass
class CommentSummary:
    """Lane C's report for one paper."""

    files: int = 0
    comments: int = 0
    question_level: int = 0  # linked to an item
    paper_level: int = 0  # no question key, or the key matched no item
    fallbacks: list[str] | None = None  # per-file notes where only paper level was possible


def report_json(
    slots: dict[int, SlotSummary],
    links: dict[int, LinkSummary],
    comments: dict[int, CommentSummary],
) -> dict[str, Any]:
    papers = sorted(set(slots) | set(links) | set(comments))
    out: dict[str, Any] = {"rule_version": RULE_VERSION, "papers": {}}
    for paper in papers:
        slot = slots.get(paper, SlotSummary())
        out["papers"][str(paper)] = {
            **{k: (str(v) if isinstance(v, Decimal) else v) for k, v in asdict(slot).items()},
            "attributed_pct": slot.attributed_pct,
            "links": asdict(links.get(paper, LinkSummary())),
            "comments": asdict(comments.get(paper, CommentSummary())),
        }
    return out
