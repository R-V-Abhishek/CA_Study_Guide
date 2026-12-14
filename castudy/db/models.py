"""Core schema (B0). Lanes code against these tables; later stages add migrations.

Three groups:
- ingest: what ICAI published (`source_item`), the files we hold (`document`), runs.
- content: the concept tree, extracted items and their concept tags.
- study: per-account plan, study log, practice attempts, notes and flags.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from castudy.acquire.models import CATEGORIES, LANGUAGES, ROLES

SCHEMA = "castudy"

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

SHA256_CHECK = "~ '^[0-9a-f]{64}$'"
PAPERS = "BETWEEN 1 AND 6"
PASSES = "BETWEEN 1 AND 4"  # 1 = first read, 2-4 = revisions 1-3
MONTH_CHECK = "~ '^[0-9]{4}-(0[1-9]|1[0-2])$'"


def _in(values: tuple[str, ...]) -> str:
    return "IN (" + ", ".join(f"'{value}'" for value in values) + ")"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _id() -> Mapped[int]:
    return mapped_column(BigInteger, primary_key=True, autoincrement=True)


# --------------------------------------------------------------------------- ingest


class SourceItem(Base):
    """One publication ICAI lists at a URL: the acquisition manifest."""

    __tablename__ = "source_item"
    __table_args__ = (
        CheckConstraint(f"paper {PAPERS}", name="paper_range"),
        CheckConstraint(
            "status IN ('discovered', 'downloaded', 'failed', 'skipped')", name="status_known"
        ),
        CheckConstraint(f"sha256 {SHA256_CHECK}", name="sha256_format"),
        CheckConstraint(
            "(status = 'downloaded') = (sha256 IS NOT NULL)", name="downloaded_has_sha"
        ),
        # B1 (0002_acquisition)
        CheckConstraint(f"category {_in(CATEGORIES)}", name="category_known"),
        CheckConstraint(f"language {_in(LANGUAGES)}", name="language_known"),
        CheckConstraint(f"role {_in(ROLES)}", name="role_known"),
        CheckConstraint("group_no IN (1, 2)", name="group_range"),
        CheckConstraint(f"attempt {MONTH_CHECK}", name="attempt_format"),
        CheckConstraint(f"edition {MONTH_CHECK}", name="edition_format"),
        CheckConstraint("(status = 'skipped') = (skip_reason IS NOT NULL)", name="skip_has_reason"),
    )

    id: Mapped[int] = _id()
    url: Mapped[str] = mapped_column(Text, unique=True)
    listing_url: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    paper: Mapped[int | None] = mapped_column(SmallInteger)
    attempt: Mapped[str | None] = mapped_column(String(16))  # e.g. "2027-05"
    edition: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="discovered")
    sha256: Mapped[str | None] = mapped_column(String(64))
    last_error: Mapped[str | None] = mapped_column(Text)
    discovered_at: Mapped[datetime] = _created()
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # B1 (0002_acquisition): see castudy.acquire.models.DiscoveredLink
    language: Mapped[str] = mapped_column(String(2), server_default="en")
    group_no: Mapped[int | None] = mapped_column(SmallInteger)
    role: Mapped[str | None] = mapped_column(String(16))
    part: Mapped[str | None] = mapped_column(Text)
    context: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    upload_id: Mapped[int | None] = mapped_column(BigInteger)
    etag: Mapped[str | None] = mapped_column(Text)
    last_modified: Mapped[str | None] = mapped_column(Text)  # HTTP-date, sent back verbatim
    byte_size: Mapped[int | None] = mapped_column(BigInteger)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    skip_reason: Mapped[str | None] = mapped_column(Text)
    last_seen_at: Mapped[datetime] = _created()


class ListingPage(Base):
    """A listing page the crawler read: unchanged pages are skipped, changes are diffed."""

    __tablename__ = "listing_page"
    __table_args__ = (
        CheckConstraint(f"content_sha256 {SHA256_CHECK}", name="sha256_format"),
        CheckConstraint("link_count >= 0", name="link_count_nonnegative"),
    )

    id: Mapped[int] = _id()
    url: Mapped[str] = mapped_column(Text, unique=True)
    parser: Mapped[str] = mapped_column(String(64))
    content_sha256: Mapped[str] = mapped_column(String(64))
    link_count: Mapped[int] = mapped_column(Integer)  # files + listing pages to follow
    previous_link_count: Mapped[int | None] = mapped_column(Integer)
    fetched_at: Mapped[datetime] = _created()
    changed_at: Mapped[datetime] = _created()


class Document(Base):
    """An immutable source file in the blob store."""

    __tablename__ = "document"
    __table_args__ = (
        CheckConstraint(f"sha256 {SHA256_CHECK}", name="sha256_format"),
        CheckConstraint("page_count > 0", name="has_pages"),
        CheckConstraint(
            "extract_status IS NULL OR extract_status IN ('ok', 'attention', 'excluded', 'failed')",
            name="extract_status_known",
        ),
        CheckConstraint(
            "extract_status NOT IN ('excluded', 'failed') OR extract_note IS NOT NULL",
            name="extract_note_required",
        ),
    )

    id: Mapped[int] = _id()
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    source_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_item.id", ondelete="RESTRICT"), index=True
    )
    profile: Mapped[str | None] = mapped_column(String(128))
    page_count: Mapped[int] = mapped_column(Integer)
    byte_size: Mapped[int] = mapped_column(BigInteger)
    imported_at: Mapped[datetime] = _created()
    # B2 extraction outcome (migration 0003).
    extractor: Mapped[str | None] = mapped_column(String(64))
    extractor_version: Mapped[str | None] = mapped_column(String(32))
    extract_signature: Mapped[str | None] = mapped_column(String(64))
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extract_status: Mapped[str | None] = mapped_column(String(16))
    extract_note: Mapped[str | None] = mapped_column(Text)
    # B4 (0005_study_api): the paper blueprint for timed mocks (declared maximum and
    # top-level choice groups such as "any four of Q2-Q6"; B2 `ExtractionResult`).
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    choices: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))


_FALSE = text("false")  # DocumentPage has a column named `text`


class DocumentPage(Base):
    """Text of one document page (native or OCR), for extraction, search and B3."""

    __tablename__ = "document_page"
    __table_args__ = (
        CheckConstraint("page_no >= 1", name="page_positive"),
        CheckConstraint("source IN ('native', 'ocr')", name="source_known"),
        CheckConstraint(
            "ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 1)",
            name="confidence_range",
        ),
    )

    document_id: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    page_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(8))
    chars: Mapped[int] = mapped_column(Integer)
    ocr_confidence: Mapped[float | None] = mapped_column(REAL)
    has_table: Mapped[bool] = mapped_column(server_default=_FALSE)


class IngestRun(Base):
    __tablename__ = "ingest_run"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'succeeded', 'failed')", name="status_known"),
    )

    id: Mapped[int] = _id()
    trigger: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default="running")
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    started_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- content


CONCEPT_KINDS = ("paper", "module", "chapter", "unit", "topic")
CONCEPT_SOURCES = ("part", "contents", "heading", "syllabus", "manual")
TAG_METHODS = ("source", "citation", "lexical", "manual")
RULE_KINDS = ("defining", "dominant", "ambiguous")
LINK_KINDS = ("corrigendum", "statutory_update", "judicial_update")
ITEM_SEARCH = (
    "setweight(to_tsvector('english'::regconfig, question_text), 'A')"
    " || setweight(to_tsvector('english'::regconfig, coalesce(answer_text, '')), 'B')"
)


class Concept(Base):
    """A node of the study-material heading tree (paper > module > chapter > unit > topic).

    `path` is built from printed numbering ("P1/M1/C3/U1/T2", B3 contract 1), so a subtree is
    a prefix match. `edition` is the exam edition the tree serves ("2027-05"), even where a
    paper's material is older (P2, decision D3): ids then survive a rebuild from a new edition.
    """

    __tablename__ = "concept"
    __table_args__ = (
        UniqueConstraint("edition", "path"),
        UniqueConstraint("edition", "parent_id", "ordinal", postgresql_nulls_not_distinct=True),
        CheckConstraint(f"paper {PAPERS}", name="paper_range"),
        CheckConstraint("depth >= 0", name="depth_nonnegative"),
        CheckConstraint("page_start IS NULL OR page_end >= page_start", name="page_span"),
        CheckConstraint(f"kind {_in(CONCEPT_KINDS)}", name="kind_known"),
        CheckConstraint(f"source {_in(CONCEPT_SOURCES)}", name="source_known"),
        CheckConstraint(
            "weightage_low IS NULL OR weightage_high >= weightage_low", name="weightage_range"
        ),
        Index(
            "ix_concept_path_prefix", "edition", "path", postgresql_ops={"path": "text_pattern_ops"}
        ),
    )

    id: Mapped[int] = _id()
    edition: Mapped[str] = mapped_column(String(64))  # e.g. "2027-05" (May & Nov 2027)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("concept.id", ondelete="RESTRICT"), index=True
    )
    path: Mapped[str] = mapped_column(Text)
    depth: Mapped[int] = mapped_column(SmallInteger)
    ordinal: Mapped[int] = mapped_column(Integer)
    paper: Mapped[int] = mapped_column(SmallInteger)
    title: Mapped[str] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id", ondelete="RESTRICT"))
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    weightage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    # B3 (0004_concepts)
    kind: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    weightage_section: Mapped[str | None] = mapped_column(String(16))
    weightage_low: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    weightage_high: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    updated_at: Mapped[datetime] = _created()


class Item(Base):
    """An extracted question, MCQ, illustration or case scenario (parts nest via parent)."""

    __tablename__ = "item"
    __table_args__ = (
        UniqueConstraint(
            "document_id", "parent_item_id", "number", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint(
            "kind IN ('question', 'mcq', 'illustration', 'case_scenario')", name="kind_known"
        ),
        CheckConstraint("status IN ('published', 'attention')", name="status_known"),
        CheckConstraint("page_end >= page_start AND page_start >= 1", name="page_span"),
        CheckConstraint("marks IS NULL OR marks >= 0", name="marks_nonnegative"),
        CheckConstraint(
            "kind <> 'mcq' OR (mcq_options IS NOT NULL AND mcq_key IS NOT NULL)"
            " OR status = 'attention'",
            name="published_mcq_complete",
        ),
        CheckConstraint("NOT outdated OR outdated_reason IS NOT NULL", name="outdated_reason"),
        CheckConstraint(
            "tag_status IS NULL OR tag_status IN ('tagged', 'leftover')", name="tag_status_known"
        ),
        CheckConstraint(
            "tag_status IS DISTINCT FROM 'leftover' OR tag_note IS NOT NULL", name="leftover_note"
        ),
        Index("ix_item_search", "search", postgresql_using="gin"),
    )

    id: Mapped[int] = _id()
    document_id: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="RESTRICT"), index=True
    )
    answer_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("document.id", ondelete="RESTRICT")
    )
    parent_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("item.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    number: Mapped[str] = mapped_column(String(32))
    ordinal: Mapped[int] = mapped_column(Integer)
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    answer_page_start: Mapped[int | None] = mapped_column(Integer)
    answer_page_end: Mapped[int | None] = mapped_column(Integer)
    marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    question_text: Mapped[str] = mapped_column(Text)
    answer_text: Mapped[str | None] = mapped_column(Text)
    blocks: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    mcq_options: Mapped[list[Any] | None] = mapped_column(JSONB)
    mcq_key: Mapped[str | None] = mapped_column(String(8))
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(16))
    outdated: Mapped[bool] = mapped_column(server_default=text("false"))
    outdated_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    # B3 (0004_concepts): tagging outcome; leftovers stay published (needs-attention queue)
    tag_signature: Mapped[str | None] = mapped_column(String(64))
    tag_status: Mapped[str | None] = mapped_column(String(16))
    tag_note: Mapped[str | None] = mapped_column(Text)
    # B4 (0005_study_api): full-text search; question words rank above answer words.
    search: Mapped[Any] = mapped_column(
        TSVECTOR, Computed(ITEM_SEARCH, persisted=True), deferred=True
    )


class ItemCitation(Base):
    """A citation key found in an item's text (B3 `citation_keys`), filled at tag time."""

    __tablename__ = "item_citation"

    item_id: Mapped[int] = mapped_column(
        ForeignKey("item.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(Text, primary_key=True, index=True)


class ItemConcept(Base):
    """A concept tag on an item. `manual` rows are never overwritten by `caf2 tag`."""

    __tablename__ = "item_concept"
    __table_args__ = (
        CheckConstraint(
            "method IN ('source', 'citation', 'lexical', 'manual')", name="method_known"
        ),
        Index(
            "uq_item_concept_one_primary",
            "item_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
    )

    item_id: Mapped[int] = mapped_column(
        ForeignKey("item.id", ondelete="CASCADE"), primary_key=True
    )
    concept_id: Mapped[int] = mapped_column(
        ForeignKey("concept.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    method: Mapped[str] = mapped_column(String(16))
    score: Mapped[float | None] = mapped_column(REAL)
    # B3 (0004_concepts)
    is_primary: Mapped[bool] = mapped_column(server_default=text("false"))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    tagger_version: Mapped[str | None] = mapped_column(String(32))


class CitationRule(Base):
    """A typed citation key (`IT2025:393`, `INDAS:115`; B3 contract 3) and where it resolves.

    `defining` and `dominant` rules name one concept; `ambiguous` ones only list candidate
    paths and break ties.
    """

    __tablename__ = "citation_rule"
    __table_args__ = (
        UniqueConstraint("edition", "pattern"),
        CheckConstraint("kind IN ('defining', 'dominant', 'ambiguous')", name="kind_known"),
        CheckConstraint("(kind = 'ambiguous') = (concept_id IS NULL)", name="ambiguous_open"),
    )

    id: Mapped[int] = _id()
    edition: Mapped[str] = mapped_column(String(64))
    pattern: Mapped[str] = mapped_column(Text)
    concept_id: Mapped[int | None] = mapped_column(ForeignKey("concept.id", ondelete="CASCADE"))
    # B3 (0004_concepts)
    kind: Mapped[str] = mapped_column(String(16))
    paper: Mapped[int | None] = mapped_column(SmallInteger)
    candidates: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    mentions: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class Corrigendum(Base):
    """A document that changes or updates content, linked to a concept: corrigenda and
    statutory/judicial updates (B3). `item_id` is set when it touches exactly one item."""

    __tablename__ = "corrigendum"
    __table_args__ = (
        UniqueConstraint("document_id", "concept_id"),
        CheckConstraint(
            "kind IN ('corrigendum', 'statutory_update', 'judicial_update')", name="kind_known"
        ),
    )

    id: Mapped[int] = _id()
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id", ondelete="RESTRICT"))
    concept_id: Mapped[int] = mapped_column(
        ForeignKey("concept.id", ondelete="RESTRICT"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text)
    # B3 (0004_concepts)
    kind: Mapped[str] = mapped_column(String(32), server_default="corrigendum")
    item_id: Mapped[int | None] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"))


# --------------------------------------------------------------------------- study


class Account(Base):
    """A signed-in student (only the owner for now; invitees later)."""

    __tablename__ = "account"

    id: Mapped[int] = _id()
    auth_subject: Mapped[str] = mapped_column(Text, unique=True)
    display_name: Mapped[str] = mapped_column(Text)
    exam_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = _created()
    # B4 (0005_study_api): `castudy.api.schemas.StudySettings` minus the exam date.
    email: Mapped[str | None] = mapped_column(Text)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))


class AuthSession(Base):
    """An opaque, revocable sign-in session (ported from v1). Only the token's hash is kept."""

    __tablename__ = "auth_session"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    csrf_token: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginTransaction(Base):
    """One OIDC authorization-code + PKCE round trip (ported from v1, no invitations)."""

    __tablename__ = "login_transaction"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser_hash: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(Text)
    code_verifier: Mapped[str] = mapped_column(Text)
    return_to: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanEntry(Base):
    """A concept pass scheduled on a day (auto-drafted or placed by hand)."""

    __tablename__ = "plan_entry"
    __table_args__ = (
        UniqueConstraint("account_id", "concept_id", "pass_no"),
        CheckConstraint(f"pass_no {PASSES}", name="pass_range"),
        CheckConstraint("origin IN ('auto', 'manual')", name="origin_known"),
        Index("ix_plan_entry_account_day", "account_id", "day"),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    concept_id: Mapped[int] = mapped_column(ForeignKey("concept.id", ondelete="RESTRICT"))
    pass_no: Mapped[int] = mapped_column(SmallInteger)
    day: Mapped[date] = mapped_column(Date)
    origin: Mapped[str] = mapped_column(String(8))
    # B4 (0005_study_api): the day first planned; `day <> planned_day` means rolled over.
    planned_day: Mapped[date] = mapped_column(Date)
    rolled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudyLog(Base):
    """A concept pass completed on a day. Cascade rows come from marking an ancestor."""

    __tablename__ = "study_log"
    __table_args__ = (
        UniqueConstraint("account_id", "concept_id", "pass_no"),
        CheckConstraint(f"pass_no {PASSES}", name="pass_range"),
        CheckConstraint("via IN ('direct', 'cascade')", name="via_known"),
        CheckConstraint("(via = 'cascade') = (cascade_root_id IS NOT NULL)", name="cascade_root"),
        Index("ix_study_log_account_day", "account_id", "day"),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    concept_id: Mapped[int] = mapped_column(ForeignKey("concept.id", ondelete="RESTRICT"))
    pass_no: Mapped[int] = mapped_column(SmallInteger)
    day: Mapped[date] = mapped_column(Date)
    via: Mapped[str] = mapped_column(String(8))
    cascade_root_id: Mapped[int | None] = mapped_column(
        ForeignKey("concept.id", ondelete="RESTRICT")
    )
    logged_at: Mapped[datetime] = _created()


class MockSession(Base):
    __tablename__ = "mock_session"
    __table_args__ = (
        CheckConstraint("time_limit_s IS NULL OR time_limit_s > 0", name="time_limit_positive"),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id", ondelete="RESTRICT"))
    time_limit_s: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # B4 (0005_study_api): the frozen composition (`castudy.practice` blueprint) and result.
    composition: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))


class Attempt(Base):
    """One practice attempt: an MCQ choice (auto-scored) or a self-grade."""

    __tablename__ = "attempt"
    __table_args__ = (
        CheckConstraint(
            "grade IS NULL OR grade IN ('got', 'partly', 'missed')", name="grade_known"
        ),
        CheckConstraint("(grade IS NULL) <> (mcq_choice IS NULL)", name="one_result_kind"),
        CheckConstraint("(mcq_choice IS NULL) = (correct IS NULL)", name="mcq_scored"),
        CheckConstraint("seconds IS NULL OR seconds >= 0", name="seconds_nonnegative"),
        Index("ix_attempt_account_item", "account_id", "item_id"),
        Index(
            "uq_attempt_mock_item",
            "mock_session_id",
            "item_id",
            unique=True,
            postgresql_where=text("mock_session_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="RESTRICT"))
    mock_session_id: Mapped[int | None] = mapped_column(
        ForeignKey("mock_session.id", ondelete="CASCADE")
    )
    grade: Mapped[str | None] = mapped_column(String(8))
    mcq_choice: Mapped[str | None] = mapped_column(String(8))
    correct: Mapped[bool | None]
    seconds: Mapped[int | None] = mapped_column(Integer)
    attempted_at: Mapped[datetime] = _created()


class Note(Base):
    __tablename__ = "note"
    __table_args__ = (
        CheckConstraint("(item_id IS NULL) <> (concept_id IS NULL)", name="one_target"),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[int | None] = mapped_column(ForeignKey("item.id", ondelete="RESTRICT"))
    concept_id: Mapped[int | None] = mapped_column(ForeignKey("concept.id", ondelete="RESTRICT"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class Flag(Base):
    """A student report that an item or sheet block is wrong; resolved flags keep their history."""

    __tablename__ = "flag"
    __table_args__ = (
        CheckConstraint("(item_id IS NULL) <> (sheet_block_id IS NULL)", name="exactly_one_target"),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("item.id", ondelete="RESTRICT"), index=True
    )
    sheet_block_id: Mapped[int | None] = mapped_column(  # R1: 0007
        ForeignKey("sheet_block.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


IMPORT_MAPPINGS = ("path", "title", "parent", "unmapped")


class ImportRecord(Base):
    """One v1 row the importer handled: where it went and how its node was mapped (B4).

    Re-runs skip rows already recorded, so a second import adds nothing.
    """

    __tablename__ = "import_record"
    __table_args__ = (
        UniqueConstraint("account_id", "v1_kind", "v1_key"),
        CheckConstraint(f"mapping {_in(IMPORT_MAPPINGS)}", name="mapping_known"),
    )

    id: Mapped[int] = _id()
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    v1_kind: Mapped[str] = mapped_column(String(32))  # progress, note, revision_event, ...
    v1_key: Mapped[str] = mapped_column(Text)
    v1_node_id: Mapped[str | None] = mapped_column(Text)
    mapping: Mapped[str] = mapped_column(String(16))
    concept_id: Mapped[int | None] = mapped_column(ForeignKey("concept.id", ondelete="RESTRICT"))
    target_table: Mapped[str | None] = mapped_column(String(32))
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(Text)
    imported_at: Mapped[datetime] = _created()


# --------------------------------------------------------------------------- analysis (A1)

SLOT_KINDS = ("mcq", "case_scenario", "descriptive")
ITEM_LINK_KINDS = ("asked_in_exam", "repeat_of", "similar")


class ExamSlot(Base):
    """One top-level question of an exam paper (A1 contract 1). Derived: `caf2 analyse`
    rebuilds it. `choice_group` is a label such as "4 of Q2-Q6" (null when compulsory)."""

    __tablename__ = "exam_slot"
    __table_args__ = (
        UniqueConstraint("item_id"),
        CheckConstraint(f"paper {PAPERS}", name="paper_range"),
        CheckConstraint(f"attempt {MONTH_CHECK}", name="attempt_format"),
        CheckConstraint(f"kind {_in(SLOT_KINDS)}", name="kind_known"),
        CheckConstraint("marks IS NULL OR marks >= 0", name="marks_nonnegative"),
        Index("ix_exam_slot_paper_attempt", "paper", "attempt"),
    )

    id: Mapped[int] = _id()
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    paper: Mapped[int] = mapped_column(SmallInteger)
    attempt: Mapped[str] = mapped_column(String(16))
    number: Mapped[str] = mapped_column(String(32))
    ordinal: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"))
    marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # as printed
    choice_group: Mapped[str | None] = mapped_column(Text)
    or_group: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))


class ExamMark(Base):
    """The marks of one exam leaf, attributed to a chapter (A1 contract 2). `alt_set` groups
    OR alternatives; `concept_id`/`chapter_id` are null when the leaf is unattributed."""

    __tablename__ = "exam_mark"
    __table_args__ = (
        UniqueConstraint("item_id"),
        CheckConstraint("marks IS NULL OR marks >= 0", name="marks_nonnegative"),
        CheckConstraint("rule_version >= 1", name="rule_version_positive"),
    )

    id: Mapped[int] = _id()
    slot_id: Mapped[int] = mapped_column(ForeignKey("exam_slot.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"))
    concept_id: Mapped[int | None] = mapped_column(ForeignKey("concept.id", ondelete="CASCADE"))
    chapter_id: Mapped[int | None] = mapped_column(
        ForeignKey("concept.id", ondelete="CASCADE"), index=True
    )
    marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    alt_set: Mapped[str | None] = mapped_column(Text)
    rule_version: Mapped[int] = mapped_column(SmallInteger)


class ItemLink(Base):
    """`item_id` reproduces (or resembles) the earlier exam question `other_item_id`."""

    __tablename__ = "item_link"
    __table_args__ = (
        CheckConstraint(f"kind {_in(ITEM_LINK_KINDS)}", name="kind_known"),
        CheckConstraint("item_id <> other_item_id", name="not_self"),
        CheckConstraint("score >= 0 AND score <= 1", name="score_range"),
    )

    item_id: Mapped[int] = mapped_column(
        ForeignKey("item.id", ondelete="CASCADE"), primary_key=True
    )
    other_item_id: Mapped[int] = mapped_column(
        ForeignKey("item.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(REAL)
    method: Mapped[str] = mapped_column(String(32))


class ExaminerComment(Base):
    """One examiner's comment, keyed by attempt, paper and question (ICAI text; DB only)."""

    __tablename__ = "examiner_comment"
    __table_args__ = (
        CheckConstraint(f"paper {PAPERS}", name="paper_range"),
        CheckConstraint(f"attempt {MONTH_CHECK}", name="attempt_format"),
        CheckConstraint("page_end >= page_start AND page_start >= 1", name="page_span"),
        Index("ix_examiner_comment_paper_attempt", "paper", "attempt"),
    )

    id: Mapped[int] = _id()
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    paper: Mapped[int] = mapped_column(SmallInteger)
    attempt: Mapped[str] = mapped_column(String(16))
    number: Mapped[str | None] = mapped_column(String(32))  # "Q1", "Q1(a)"; null: paper level
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("item.id", ondelete="SET NULL"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    topic_phrase: Mapped[str | None] = mapped_column(Text)


# --------------------------------------------------------------------------- revision sheets (R1)

SHEET_STATUSES = ("draft", "checked", "verified", "published", "withdrawn")
SHEET_BLOCK_KINDS = (
    "terms",
    "table",
    "flow",
    "formula",
    "example",
    "entries",
    "key_idea",
    "pitfall",
    "hook",
    "memory_aid",
    "printed",
)


class Sheet(Base):
    """One drafted revision sheet for a unit (R1 contract 1). Not derived: `caf2 analyse` never
    touches it; only `caf2 sheets load` and `caf2 content import` write it."""

    __tablename__ = "sheet"
    __table_args__ = (
        CheckConstraint(f"paper {PAPERS}", name="paper_range"),
        CheckConstraint(f"status {_in(SHEET_STATUSES)}", name="status_known"),
        CheckConstraint(f"edition {MONTH_CHECK}", name="edition_format"),
        CheckConstraint(f"source_signature {SHA256_CHECK}", name="signature_format"),
        CheckConstraint("format_version >= 1", name="format_version_positive"),
        CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL", name="published_has_time"
        ),
    )

    id: Mapped[int] = _id()
    concept_id: Mapped[int] = mapped_column(
        ForeignKey("concept.id", ondelete="RESTRICT"), unique=True
    )
    paper: Mapped[int] = mapped_column(SmallInteger)
    edition: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    format_version: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(16), server_default="draft")
    drafted_by: Mapped[str | None] = mapped_column(String(64))  # model id
    verified_by: Mapped[str | None] = mapped_column(String(64))
    source_signature: Mapped[str] = mapped_column(String(64))  # SHA-256 over the cited pages' text
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    omitted: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # [{number, title, subtitle, cites: [{document_id, page}]}], one per section, in order
    sections: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    drafted_at: Mapped[datetime] = _created()
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SheetBlock(Base):
    __tablename__ = "sheet_block"
    __table_args__ = (
        UniqueConstraint("sheet_id", "ordinal"),
        CheckConstraint(f"kind {_in(SHEET_BLOCK_KINDS)}", name="kind_known"),
        CheckConstraint("section_no >= 1 AND ordinal >= 1", name="positions_positive"),
    )

    id: Mapped[int] = _id()
    sheet_id: Mapped[int] = mapped_column(ForeignKey("sheet.id", ondelete="CASCADE"))
    ordinal: Mapped[int] = mapped_column(Integer)  # 1-based, across the whole sheet
    section_no: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    body: Mapped[dict[str, Any]] = mapped_column(JSONB)  # validated per kind by castudy.sheets
    verify: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # verdict, note, model


class SheetCite(Base):
    """A block's citation. It points at `document`, not `document_page`: re-extraction replaces
    page rows, and K2 confirms the page exists."""

    __tablename__ = "sheet_cite"

    block_id: Mapped[int] = mapped_column(
        ForeignKey("sheet_block.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
    page_no: Mapped[int] = mapped_column(Integer, primary_key=True)
