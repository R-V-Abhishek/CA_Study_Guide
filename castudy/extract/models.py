"""Frozen B2 contracts: what the unit builder hands an extractor and what it returns.

Extractors are pure functions `(unit, pages) -> ExtractionResult`: no database, no network,
no clock (the same rule as the B1 parsers). Page text comes from `castudy.extract.pages`.
"""

import hashlib
import re
from decimal import Decimal
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ItemKind = Literal["question", "mcq", "illustration", "case_scenario"]
ITEM_KINDS: tuple[str, ...] = get_args(ItemKind)

Outcome = Literal["ok", "attention", "excluded", "failed"]
OUTCOMES: tuple[str, ...] = get_args(Outcome)

Severity = Literal["blocking", "warning"]

# Which document of the unit a page reference points into.
DocSlot = Literal["primary", "answer", "qp"]

MCQ_LETTERS = ("A", "B", "C", "D")

# Top-level number labels carry a prefix because numbering restarts between divisions.
# Children use the source's own label relative to their parent: "MCQ 3", "(b)", "(ii)".
TOP_LEVEL_LABEL = re.compile(
    r"^(MCQ \d+|Q\d+|CS [IVXL]+|CS \d+|ILL \d+[A-Z]?|EX \d+[A-Z]?|TYK \d+)( alt\d?)?$"
)
CHILD_LABEL = re.compile(r"^(MCQ \d+|Q\d+|\([a-z]\)|\([ivxl]+\)|\([A-Z]\)|\(\d+\))( alt\d?)?$")
# An "OR" alternative that reuses its sibling's label gets " alt" ("(c) alt", "Q6 alt");
# both carry the same `or_group`. Numbering checks skip alt labels.


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DocRef(Frozen):
    """One downloaded document with the manifest metadata extraction needs."""

    document_id: int
    sha256: str
    category: str
    role: str | None
    paper: int | None
    group_no: int | None
    attempt: str | None
    edition: str | None
    part: str | None
    title: str
    page_count: int = Field(gt=0)


Family = Literal[
    "mtp",
    "qp_sa",
    "rtp",
    "booklet",
    "ibs",
    "model_test_paper",
    "study_material",
    "group_compilation",
    "page_text",
    "deferred",
    "unpaired",
]
FAMILIES: tuple[str, ...] = get_args(Family)


class ExtractionUnit(Frozen):
    """The documents extracted together.

    `primary` holds the items. `answer` is a separate answer file (MTP), `qp` the scanned
    question paper cross-checked against an SA. `corrigenda` are linked as notes, never
    applied to the text. Every document belongs to exactly one unit's `documents`;
    `related` documents are read-only context (e.g. per-paper files for a group file).
    """

    key: str
    family: Family
    primary: DocRef
    answer: DocRef | None = None
    qp: DocRef | None = None
    corrigenda: tuple[DocRef, ...] = ()
    related: tuple[DocRef, ...] = ()
    reason: str | None = None  # why a non-extracting family was chosen

    @property
    def documents(self) -> tuple[DocRef, ...]:
        """Documents whose extraction outcome this unit sets."""
        extra = [d for d in (self.answer, self.qp) if d is not None]
        return (self.primary, *extra, *self.corrigenda)

    def doc(self, slot: DocSlot) -> DocRef:
        found = {"primary": self.primary, "answer": self.answer, "qp": self.qp}[slot]
        if found is None:
            raise KeyError(f"unit {self.key} has no {slot} document")
        return found


class PageSpan(Frozen):
    doc: DocSlot = "primary"
    start: int = Field(ge=1)
    end: int = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self) -> "PageSpan":
        if self.end < self.start:
            raise ValueError(f"page span {self.start}-{self.end} is reversed")
        return self


class BlockRef(Frozen):
    """A highlighted region on a source page (for the reader and audits)."""

    doc: DocSlot = "primary"
    page_no: int = Field(ge=1)
    bbox: tuple[float, float, float, float]


class ChoiceGroup(Frozen):
    """Pick `pick` of `numbers`: top-level items on the result (any four of Q2-Q6), or an
    item's own children on that item (any two of sub-parts (i)-(iii))."""

    numbers: tuple[str, ...]
    pick: int = Field(ge=1)


class ExtractedItem(Frozen):
    kind: ItemKind
    number: str
    question: PageSpan  # always in the primary document
    answer: PageSpan | None = None  # in "primary" or "answer"
    qp: PageSpan | None = None  # the scanned question paper's pages (QP+SA units)
    marks: Decimal | None = None
    question_text: str
    answer_text: str | None = None
    mcq_options: tuple[str, ...] | None = None  # option texts in A-D order, labels removed
    mcq_key: str | None = None  # "A".."D"
    or_group: str | None = None  # siblings sharing an or_group are alternatives ("OR")
    children: tuple["ExtractedItem", ...] = ()
    choices: tuple[ChoiceGroup, ...] = ()  # choices among this item's children
    blocks: tuple[BlockRef, ...] = ()
    warnings: tuple[str, ...] = ()
    # Known defects the extractor can see (e.g. two answers merged by the text layer): each
    # is a blocking check, so the item goes to the attention list instead of publishing.
    problems: tuple[str, ...] = ()
    meta: dict[str, Any] = Field(default_factory=dict)  # family extras, stored in item.blocks

    @field_validator("mcq_key")
    @classmethod
    def _key_letter(cls, value: str | None) -> str | None:
        if value is not None and value not in MCQ_LETTERS:
            raise ValueError(f"mcq_key must be one of {MCQ_LETTERS}, got {value!r}")
        return value

    @model_validator(mode="after")
    def _children_unique(self) -> "ExtractedItem":
        if self.question.doc != "primary":
            raise ValueError(f"{self.number}: question pages must be in the primary document")
        if self.answer is not None and self.answer.doc == "qp":
            raise ValueError(f"{self.number}: answers cannot come from the question paper")
        if self.qp is not None and self.qp.doc != "qp":
            raise ValueError(f"{self.number}: qp span must point at the qp document")
        labels = [child.number for child in self.children]
        if len(labels) != len(set(labels)):
            raise ValueError(f"{self.number}: duplicate child numbers {labels}")
        for group in self.choices:
            if not set(group.numbers) <= set(labels) or group.pick > len(group.numbers):
                raise ValueError(f"{self.number}: choice {group} does not fit children {labels}")
        return self

    def walk(self, path: tuple[str, ...] = ()) -> "list[tuple[tuple[str, ...], ExtractedItem]]":
        """This item and its descendants with their number paths, depth first."""
        here = (*path, self.number)
        found: list[tuple[tuple[str, ...], ExtractedItem]] = [(here, self)]
        for child in self.children:
            found += child.walk(here)
        return found


class CheckResult(Frozen):
    name: str
    severity: Severity
    ok: bool
    detail: str = ""


class ExtractionResult(Frozen):
    unit_key: str
    extractor: str
    version: str
    items: tuple[ExtractedItem, ...] = ()
    expects_answers: bool = True
    marks_required: bool = False
    max_marks: Decimal | None = None  # declared paper maximum, e.g. 100
    choices: tuple[ChoiceGroup, ...] = ()
    orphan_answers: tuple[str, ...] = ()  # answer numbers with no question
    checks: tuple[CheckResult, ...] = ()  # document-level checks the extractor ran itself
    outcome: Outcome | None = None  # None: decided by the shared checks
    note: str | None = None  # required for excluded and failed outcomes

    @model_validator(mode="after")
    def _top_level_unique(self) -> "ExtractionResult":
        labels = [item.number for item in self.items]
        if len(labels) != len(set(labels)):
            raise ValueError(f"duplicate top-level numbers {labels}")
        if self.outcome in ("excluded", "failed") and not self.note:
            raise ValueError(f"outcome {self.outcome} needs a note")
        return self

    def walk(self) -> list[tuple[tuple[str, ...], ExtractedItem]]:
        return [entry for item in self.items for entry in item.walk()]


def normalise_for_hash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def text_sha(text: str | None) -> str | None:
    if text is None:
        return None
    return hashlib.sha256(normalise_for_hash(text).encode()).hexdigest()
