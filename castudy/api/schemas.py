"""Frozen B4 API contract: every request and response body (OpenAPI snapshot in docs/api).

Lanes implement against these models and never change them; a change goes through the
integrator, who regenerates `docs/api/openapi.json`.

Conventions:
- ids are database ids; dates are ISO days in the owner's calendar; times are UTC.
- lists that can grow use cursor pagination: `next_cursor` is opaque, null on the last page.
- `pass_no` 1 is the first read, 2-4 are revisions 1-3.
- progress counts leaves: a node's `done` is the number of leaf concepts under it (itself
  when it is a leaf) with that pass logged, out of `total` leaves.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PassNo = Literal[1, 2, 3, 4]
Grade = Literal["got", "partly", "missed"]
ItemKind = Literal["question", "mcq", "illustration", "case_scenario"]
TagMethod = Literal["source", "citation", "lexical", "manual"]
ConceptKind = Literal["paper", "module", "chapter", "unit", "topic"]
LinkKind = Literal["corrigendum", "statutory_update", "judicial_update"]
AttentionKind = Literal["extract", "leftover", "flag"]
PracticeMode = Literal["unattempted", "weak", "any"]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- errors


class FieldError(Schema):
    """One request validation error; `loc` is the path to the field, e.g. ["body", "papers"]."""

    loc: list[str | int]
    msg: str
    type: str


class Problem(Schema):
    """Every error response (RFC 9457 shape plus a machine-readable `code`), served as
    `application/problem+json`."""

    type: str = "about:blank"
    title: str
    status: int
    code: str  # e.g. not_found, session_expired, csrf_rejected, confirm_mismatch
    detail: str | None = None
    errors: list[FieldError] | None = None  # request validation errors (422)


# --------------------------------------------------------------------------- session


class Me(Schema):
    account_id: int
    display_name: str
    email: str | None
    exam_date: date | None
    today: date  # the owner's calendar day (Asia/Kolkata); clients never use their own clock
    csrf_token: str  # send as X-CSRF-Token on every non-GET request


class DevLoginIn(Schema):
    subject: str = "dev|owner"
    display_name: str = "Owner"


class StudySettings(Schema):
    """Planner and practice settings (owner decisions O2 and O5). Defaults are v1's."""

    exam_date: date | None = None  # first exam day; the planner needs it
    papers: list[int] = Field(default=[1, 2, 3, 4, 5, 6])
    study_weekdays: list[int] = Field(default=[0, 1, 2, 3, 4, 5, 6])  # Monday = 0
    hours_per_week: Decimal = Field(default=Decimal("20"), gt=0)
    minutes_per_topic: int = Field(default=45, gt=0)
    daily_pages: int | None = Field(default=None, gt=0)  # None: derived from hours
    revision_intervals: list[int] = Field(default=[3, 7, 21, 60], min_length=3)
    show_outdated: bool = False  # O5: outdated items hidden from practice and mocks

    @model_validator(mode="after")
    def _ranges(self) -> "StudySettings":
        if not self.papers or not set(self.papers) <= set(range(1, 7)):
            raise ValueError("papers must be a non-empty subset of 1-6")
        if not self.study_weekdays or not set(self.study_weekdays) <= set(range(7)):
            raise ValueError("study_weekdays must be a non-empty subset of 0-6")
        if any(days <= 0 for days in self.revision_intervals):
            raise ValueError("revision intervals must be positive")
        return self


# --------------------------------------------------------------------------- library


class ConceptRef(Schema):
    id: int
    path: str
    title: str
    paper: int
    kind: ConceptKind


class PassProgress(Schema):
    pass_no: PassNo
    done: int
    total: int


class Weightage(Schema):
    section: str | None  # e.g. "I"
    low: Decimal | None  # ICAI range, percent of the paper
    high: Decimal | None
    share: Decimal | None  # this chapter's share of the paper; 100 per paper


class Paper(Schema):
    paper: int
    title: str
    concept_id: int
    chapters: int
    items: int  # published items with a primary tag in this paper
    pages: int  # study-material pages under the tree


class ConceptNode(Schema):
    id: int
    parent_id: int | None
    path: str
    kind: ConceptKind
    title: str
    ordinal: int
    depth: int
    paper: int
    document_id: int | None
    page_start: int | None
    page_end: int | None
    weightage: Weightage | None  # chapters only
    items: int  # published items whose primary tag is in this subtree
    progress: list[PassProgress]  # always four entries, pass 1-4


class ConceptTree(Schema):
    paper: int
    edition: str
    nodes: list[ConceptNode]  # depth-first in printed order


class StudyMark(Schema):
    concept: ConceptRef
    pass_no: PassNo
    day: date
    via: Literal["direct", "cascade", "auto"]  # auto: a parent completed by its children
    cascade_root_id: int | None


class LinkOut(Schema):
    kind: LinkKind
    document_id: int
    document_title: str
    concept: ConceptRef
    item_id: int | None
    note: str | None


class ConceptDetail(ConceptNode):
    ancestors: list[ConceptRef]  # root first
    children: list[ConceptNode]
    marks: list[StudyMark]  # this concept's own log rows
    links: list[LinkOut]  # corrigenda and updates on this concept


class DocumentRef(Schema):
    id: int
    title: str
    category: str
    paper: int | None
    attempt: str | None


class DocumentSummary(DocumentRef):
    sha256: str
    edition: str | None
    role: str | None
    page_count: int
    items: int  # published items
    extract_status: str | None
    mockable: bool  # a timed mock can be composed from it (S6)


class DocumentList(Schema):
    items: list[DocumentSummary]
    next_cursor: str | None


class DocumentDetail(DocumentSummary):
    source_url: str | None
    max_marks: Decimal | None
    links: list[LinkOut]


class PageSpan(Schema):
    document_id: int
    start: int
    end: int


class BlockOut(Schema):
    document_id: int
    page_no: int
    bbox: tuple[float, float, float, float]


class TagOut(Schema):
    concept: ConceptRef
    method: TagMethod
    score: float | None
    primary: bool
    evidence: dict[str, Any]


class ItemSummary(Schema):
    id: int
    document: DocumentRef
    parent_item_id: int | None
    kind: ItemKind
    number: str
    marks: Decimal | None
    excerpt: str  # the first ~200 characters of the question
    primary_concept: ConceptRef | None
    tag_status: Literal["tagged", "leftover"] | None
    status: Literal["published", "attention"]
    outdated: bool


class ItemList(Schema):
    items: list[ItemSummary]
    next_cursor: str | None


class ItemDetail(ItemSummary):
    question_text: str
    answer_text: str | None
    mcq_options: list[str] | None
    mcq_key: str | None
    pages: PageSpan
    answer_pages: PageSpan | None
    blocks: list[BlockOut]
    children: list[ItemSummary]
    tags: list[TagOut]
    tag_note: str | None  # the leftover reason, with the best guess
    outdated_reason: str | None
    links: list[LinkOut]
    open_flags: int
    notes: int  # the account's notes on this item


# --------------------------------------------------------------------------- search


class ItemHit(Schema):
    item: ItemSummary
    rank: float
    matched_keys: list[str]


class SearchResult(Schema):
    query: str
    keys: list[str]  # citation keys parsed from the query (B3 `citation_keys`)
    words: list[str]
    items: list[ItemHit]
    concepts: list[ConceptRef]


# --------------------------------------------------------------------------- practice


class AttemptIn(Schema):
    item_id: int
    mcq_choice: str | None = None  # "A".."D" for MCQs
    grade: Grade | None = None  # self-grade for everything else
    seconds: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _one_result(self) -> "AttemptIn":
        if (self.mcq_choice is None) == (self.grade is None):
            raise ValueError("give exactly one of mcq_choice or grade")
        return self


class AttemptOut(Schema):
    id: int
    item_id: int
    mock_session_id: int | None
    mcq_choice: str | None
    correct: bool | None
    grade: Grade | None
    seconds: int | None
    attempted_at: datetime


class NextItem(Schema):
    item: ItemDetail | None  # None when nothing is left in this scope
    remaining: int  # matching items not yet attempted (all modes)


class MockIn(Schema):
    document_id: int
    time_limit_s: int | None = Field(default=None, gt=0)  # default: the paper's duration


class ChoiceGroupOut(Schema):
    numbers: list[str]
    pick: int


class MockQuestion(Schema):
    item_id: int
    number: str
    kind: ItemKind
    marks: Decimal | None
    parent_item_id: int | None
    outdated: bool


class Mock(Schema):
    id: int
    document: DocumentRef
    time_limit_s: int | None
    started_at: datetime
    deadline: datetime | None
    finished_at: datetime | None
    max_marks: Decimal | None
    score: Decimal | None  # set by finish
    questions: list[MockQuestion]  # top-level questions and their parts, in paper order
    choices: list[ChoiceGroupOut]  # top-level and per-question choice groups
    answers: list[AttemptOut]


class ImportedMock(Schema):
    """How v1 named an imported mock (API 1.3.0)."""

    label: str
    paper: int | None


class MockSummary(Schema):
    """A mock in the history list; `document` is None for mocks imported from v1."""

    id: int
    document: DocumentRef | None
    time_limit_s: int | None
    started_at: datetime
    deadline: datetime | None
    finished_at: datetime | None
    max_marks: Decimal | None
    score: Decimal | None
    imported: ImportedMock | None  # API 1.3.0: set only for mocks imported from v1


class MockList(Schema):
    items: list[MockSummary]  # newest first
    next_cursor: str | None


class MockAnswerIn(AttemptIn):
    pass


class MockQuestionResult(Schema):
    item_id: int
    number: str
    marks: Decimal | None
    awarded: Decimal  # MCQ: marks if correct; descriptive: got 1, partly 0.5, missed 0
    counted: bool  # inside a choice group, only the best `pick` answers count


class MockResult(Schema):
    mock: Mock
    results: list[MockQuestionResult]


# --------------------------------------------------------------------------- feedback


class FlagIn(Schema):
    reason: str = Field(min_length=1)


class FlagOut(Schema):
    id: int
    item_id: int
    reason: str
    created_at: datetime
    resolved_at: datetime | None


class FlagPatch(Schema):
    resolved: bool


class NoteIn(Schema):
    item_id: int | None = None
    concept_id: int | None = None
    body: str = Field(min_length=1)

    @model_validator(mode="after")
    def _one_target(self) -> "NoteIn":
        if (self.item_id is None) == (self.concept_id is None):
            raise ValueError("give exactly one of item_id or concept_id")
        return self


class NotePatch(Schema):
    body: str = Field(min_length=1)


class NoteOut(Schema):
    id: int
    item_id: int | None
    concept_id: int | None
    body: str
    created_at: datetime
    updated_at: datetime
    imported: bool  # came from the v1 import


class NoteList(Schema):
    items: list[NoteOut]
    next_cursor: str | None


# --------------------------------------------------------------------------- attention


class AttentionEntry(Schema):
    kind: AttentionKind
    item: ItemSummary
    reason: str  # failed checks, the leftover reason, or the flag text
    best_guess: ConceptRef | None  # leftovers: the tagger's withheld guess, if any
    flag: FlagOut | None


class AttentionList(Schema):
    items: list[AttentionEntry]
    counts: dict[str, int]  # per kind, over the whole queue
    next_cursor: str | None


class ManualTagIn(Schema):
    concept_id: int


# --------------------------------------------------------------------------- study


class MarkIn(Schema):
    concept_id: int
    pass_no: PassNo
    day: date
    apply: bool = False  # False: preview only


class MarkResult(Schema):
    applied: bool
    concept: ConceptRef
    pass_no: PassNo
    day: date
    already_done: bool
    cascaded: list[ConceptRef]  # descendants newly logged with via=cascade
    auto_completed: list[ConceptRef]  # ancestors that complete because of this mark


class UnmarkResult(Schema):
    applied: bool
    concept: ConceptRef
    pass_no: PassNo
    removed: int  # rows removed (the concept's own and its cascade rows)
    reopened: list[ConceptRef]  # ancestors that lose their auto-completion
    confirm: int  # send back as `confirm` to apply


class PlanEntryOut(Schema):
    id: int | None  # None in a draft preview
    concept: ConceptRef
    pass_no: PassNo
    day: date
    planned_day: date
    origin: Literal["auto", "manual"]
    rolled_over: bool  # day <> planned_day
    done: bool  # the pass is logged for this concept
    pages: int  # planned pages: a revision pass counts a share of a first read
    # API 1.3.0: the nearest chapter at or above the concept (a module where the paper has no
    # chapters above it); None for a paper-level entry. Today groups entries by it.
    chapter: ConceptRef | None


class PlanEntryPatch(Schema):
    day: date  # moving an entry makes it manual


class PlanList(Schema):
    entries: list[PlanEntryOut]


class OverloadWeek(Schema):
    week_start: date
    planned_pages: int
    capacity_pages: int


class PlanDraftIn(Schema):
    apply: bool = False
    start: date | None = None  # default: today


class UnplacedPass(Schema):
    pass_no: PassNo
    count: int


class PlanDraft(Schema):
    applied: bool
    fits: bool  # every pass fits before the exam within capacity
    pages_per_day: int  # capacity used
    study_days: int
    pages: int  # total pages scheduled
    entries: list[PlanEntryOut]
    overload: list[OverloadWeek]
    unplaced: list[ConceptRef]  # passes that could not be placed before the exam
    unplaced_by_pass: list[UnplacedPass]  # API 1.2.0: unplaced (concept, pass) rows per pass


class CalendarDay(Schema):
    day: date
    planned: list[PlanEntryOut]
    learnt: list[StudyMark]
    planned_pages: int
    learnt_pages: int


class Calendar(Schema):
    days: list[CalendarDay]


class RevisionDue(Schema):
    concept: ConceptRef
    pass_no: PassNo
    due: date
    previous_done: date
    overdue_days: int  # 0 when due today or later
    compressed: bool  # the interval was shortened to fit before the exam


class RevisionQueue(Schema):
    entries: list[RevisionDue]


class WeakArea(Schema):
    concept: ConceptRef
    attempts: int
    score: float  # 0-1: MCQ correct 1, got 1, partly 0.5 (O5), missed 0
    got: int
    partly: int
    missed: int
    last_attempted: datetime


class WeakAreas(Schema):
    entries: list[WeakArea]  # weakest first


class PaperProgress(Schema):
    paper: int
    passes: list[PassProgress]
    pages_done: int  # pass 1
    pages_total: int


class VanishedProgress(Schema):
    concept_id: int
    path: str
    title: str
    rows: int  # study, plan and note rows still on a concept no longer in the tree


class Progress(Schema):
    papers: list[PaperProgress]
    vanished: list[VanishedProgress]


# --------------------------------------------------------------------------- ingest


class RunOut(Schema):
    id: int
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None


CompletenessState = Literal["ok", "partial", "missing", "not_published"]


class CompletenessCell(Schema):
    """One cell of the completeness matrix: a category's row (paper, group or "—") and column
    (attempt, else edition, else "—"). `have`/`discovered` are None for expected-but-absent cells.
    """

    category: str
    row: str
    column: str
    have: int | None
    discovered: int | None
    state: CompletenessState


class IngestStatus(Schema):
    documents: dict[str, int]  # per category
    items: dict[str, int]  # published, attention, tagged, leftover, outdated
    concepts: dict[str, int]  # per paper ("P1")
    attention: dict[str, int]  # per attention kind
    runs: list[RunOut]  # latest first
    completeness: list[CompletenessCell]  # API 1.2.0: the `caf2 status` have/missing matrix


class Ready(BaseModel):
    """`GET /api/ready` (D1): the service can answer, and its database matches this code."""

    status: Literal["ready"]
    api_version: str
    migration: str
