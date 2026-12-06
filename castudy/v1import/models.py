"""The v1 export file (docs/api/v1-export.md, format "castudy-v1-export/1")."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

FORMAT = "castudy-v1-export/1"
TABLES = (
    "progress",
    "progress_events",
    "notes",
    "revision_events",
    "mock_tests",
    "study_sessions",
    "nodes",
    "papers",
)


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid")


class User(_Row):
    id: int
    name: str
    email: str | None = None
    issuer: str | None = None
    subject: str | None = None


class V1Settings(_Row):
    target_attempt_id: str | None = None
    selected_paper_ids: list[str] | None = None
    exam_start_date: date | None = None
    hours_per_week: Decimal
    minutes_per_subtopic: int
    revision_intervals: list[int]


class Progress(_Row):
    node_id: str
    status: Literal["not_started", "in_progress", "done"]
    status_changed_at: datetime
    first_done_at: datetime | None = None
    last_revised_at: datetime | None = None
    verify_flag: bool = False


class ProgressEvent(_Row):
    id: int
    node_id: str
    from_status: str | None = None
    to_status: str
    at: datetime


class Note(_Row):
    node_id: str
    body: str
    updated_at: datetime


class RevisionEvent(_Row):
    id: int
    node_id: str
    outcome: str
    at: datetime


class MockTest(_Row):
    id: int
    paper_id: str
    attempt_id: str | None = None
    label: str | None = None
    score: Decimal
    max_score: Decimal
    taken_on: date
    notes: str | None = None


class StudySession(_Row):
    id: int
    node_id: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    minutes: int | None = None


class Paper(_Row):
    id: str
    code: str
    name: str


class V1Node(_Row):
    id: str
    paper_id: str
    parent_id: str | None = None
    level: Literal["module", "chapter", "unit", "topic", "subtopic"]
    name: str
    seq: int
    status: str


class Source(_Row):
    alembic_revision: str | None = None
    host: str | None = None


class V1Export(_Row):
    format: Literal["castudy-v1-export/1"]
    exported_at: datetime
    source: Source
    user: User
    settings: V1Settings | None
    progress: list[Progress]
    progress_events: list[ProgressEvent]
    notes: list[Note]
    revision_events: list[RevisionEvent]
    mock_tests: list[MockTest]
    study_sessions: list[StudySession]
    papers: list[Paper]
    nodes: list[V1Node]
    counts: dict[str, int]

    @model_validator(mode="after")
    def _counts(self) -> "V1Export":
        for table in TABLES:
            if self.counts.get(table) != len(getattr(self, table)):
                raise ValueError(f"counts.{table} does not match the {table} list")
        return self


def load_export(path: Path) -> V1Export:
    return V1Export.model_validate_json(path.read_text(encoding="utf-8"))
