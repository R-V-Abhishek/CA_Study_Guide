"""B3 contracts: concept tree, inputs, citation rules and tags (frozen in L0).

Everything here is plain data. Builders, miners and the tagger are pure functions over these
types (no database, network or clock); `castudy.concepts.store` moves them in and out of
PostgreSQL.

Paths (contract 1) come from the paper and printed numbering, never from database ids:

    P1                    paper
    P1/M1                 module (papers that have modules)
    P1/M1/C3              chapter
    P1/M1/C3/U1           unit
    P1/M1/C3/U1/T2        topic (the shallowest numbered contents level in its parent)
    P2/C5/T3              P2 has no modules
    P5/M4/C1              Customs restarts chapter numbers in module 4
    P6/C1                 thin P6 tree from the syllabus (decision D1)
"""

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

ConceptKind = Literal["paper", "module", "chapter", "unit", "topic"]
ConceptSource = Literal["part", "contents", "heading", "syllabus", "manual"]
TagMethod = Literal["source", "citation", "lexical", "manual"]
RuleKind = Literal["defining", "dominant", "ambiguous"]

EDITION = "2027-05"  # the exam edition every tree serves (P2's material is 2026-05, D3)

PATH_RE = re.compile(r"^P[1-6](/M\d+)?(/C\d+(/U\d+)?(/T\d+[a-z]?)?)?$")
_LEVEL = {"P": "paper", "M": "module", "C": "chapter", "U": "unit", "T": "topic"}


_PART = re.compile(r"^(?:(M\d+)/)?Ch(\d+)(?:/U(\d+))?")


def path_from_part(paper: int, part: str | None) -> str | None:
    """The chapter (or unit) path a study-material file's `part` names, or None.

    `M1/Ch3/U1` -> `P1/M1/C3/U1`, `Ch5` (P2) -> `P2/C5`, `M4/Ch11/illustrations` ->
    `P1/M4/C11`. Lane A's tree must contain every path this returns for a content file.
    """
    m = _PART.match(part or "")
    if not m:
        return None
    module, chapter, unit = m.groups()
    path = f"P{paper}" + (f"/{module}" if module else "") + f"/C{int(chapter)}"
    return path + (f"/U{int(unit)}" if unit else "")


def path_kind(path: str) -> ConceptKind:
    kind: ConceptKind = _LEVEL[path.rsplit("/", 1)[-1][0]]  # type: ignore[assignment]
    return kind


def chapter_of(path: str) -> str | None:
    """The chapter ancestor of a path (itself if it is a chapter), or None above chapters."""
    parts = path.split("/")
    for i, part in enumerate(parts):
        if part.startswith("C"):
            return "/".join(parts[: i + 1])
    return None


def unit_of(path: str) -> str | None:
    parts = path.split("/")
    for i, part in enumerate(parts):
        if part.startswith("U"):
            return "/".join(parts[: i + 1])
    return None


def paper_of(path: str) -> int:
    return int(path[1])


_MOJIBAKE = {"â€“": "–", "â€”": "—", "â€˜": "‘", "â€™": "’", "â€œ": "“", "â€\x9d": "”"}


def normalise_title(text: str) -> str:
    """NFKC, mojibake repaired, whitespace collapsed (numbering is stripped by the builder)."""
    for bad, good in _MOJIBAKE.items():
        text = text.replace(bad, good)
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


class ConceptNode(BaseModel):
    """One node of a paper's tree. `ordinal` is the 1-based position among its siblings."""

    model_config = ConfigDict(frozen=True)

    paper: int
    kind: ConceptKind
    path: str
    title: str
    ordinal: int
    source: ConceptSource
    document_sha256: str | None = None  # the file whose pages hold this node
    page_start: int | None = None  # PDF page numbers in that file, 1-based
    page_end: int | None = None
    children: tuple["ConceptNode", ...] = ()

    def walk(self) -> Iterator["ConceptNode"]:
        yield self
        for child in self.children:
            yield from child.walk()


class ConceptTree(BaseModel):
    model_config = ConfigDict(frozen=True)

    edition: str
    paper: int
    root: ConceptNode
    warnings: tuple[str, ...] = ()  # e.g. topics whose title was not found near their page

    def nodes(self) -> Iterator[ConceptNode]:
        return self.root.walk()

    def by_path(self) -> dict[str, ConceptNode]:
        return {node.path: node for node in self.nodes()}

    def chapters(self) -> list[ConceptNode]:
        return [node for node in self.nodes() if node.kind == "chapter"]

    def fingerprint(self) -> str:
        """Changes when any path, title, order or page span changes (tag signatures)."""
        return _sha(self.model_dump(mode="json", exclude={"warnings"}))


class SourceFile(BaseModel):
    """A held document with its manifest facts and page text (from `document_page`)."""

    model_config = ConfigDict(frozen=True)

    document_id: int
    sha256: str
    category: str
    paper: int | None
    part: str | None
    title: str
    edition: str | None
    attempt: str | None
    role: str | None
    extract_status: str | None
    pages: tuple[str, ...]  # page_no - 1 -> text


class CitationRule(BaseModel):
    """A citation key and the concept it resolves to (contract 3).

    `defining`: the key is named in a contents/unit title of exactly one concept.
    `dominant`: body mentions concentrate in one chapter (>= 60% and twice the runner-up).
    `ambiguous`: several chapters; `candidates` break ties only, `path` is None.
    """

    model_config = ConfigDict(frozen=True)

    key: str
    kind: RuleKind
    paper: int | None
    path: str | None
    candidates: tuple[str, ...] = ()
    mentions: int = 0


class Weightage(BaseModel):
    """A chapter's section-wise weightage (S5): its section's range and its planning share."""

    model_config = ConfigDict(frozen=True)

    path: str
    section: str  # e.g. "P1-III", "P5-GST-I"
    low: float  # percent of the paper
    high: float
    share: float  # page-proportional share of the normalised section midpoints; sums to 100


class UpdateBlock(BaseModel):
    """One amendment or update block of a statutory/judicial update, resolved to a chapter."""

    model_config = ConfigDict(frozen=True)

    document_sha256: str
    kind: Literal["statutory_update", "judicial_update"]
    paper: int
    attempt: str  # the exam attempt the update is for
    path: str | None  # chapter (or deeper) path in the current tree; None if unresolved
    chapter_label: str  # as printed, e.g. "CHAPTER 2" / "Part II CHAPTER 4"
    title: str
    keys: tuple[str, ...]  # citation keys the block amends
    page_start: int
    page_end: int


@dataclass(frozen=True)
class TagItem:
    """A published item as the tagger sees it."""

    item_id: int
    document_sha256: str
    number: str  # chain from the root item, e.g. "CS 2/MCQ 3"
    parent_item_id: int | None
    paper: int | None
    category: str
    kind: str
    attempt: str | None
    edition: str | None
    part: str | None
    meta: Mapping[str, Any]
    question_text: str
    answer_text: str

    def text_sha(self) -> str:
        return _sha([self.question_text, self.answer_text, dict(self.meta), self.part])


class Tag(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    method: TagMethod
    score: float | None = None
    primary: bool = False
    evidence: dict[str, Any] = {}


@dataclass(frozen=True)
class TagResult:
    """The cascade's answer for one item: tags (exactly one primary), or a leftover reason."""

    item_id: int
    tags: tuple[Tag, ...] = ()
    leftover: str | None = None
    notes: tuple[str, ...] = field(default=())

    def primary(self) -> Tag | None:
        return next((tag for tag in self.tags if tag.primary), None)


def _sha(value: object) -> str:
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


def fingerprint(*parts: object) -> str:
    return _sha(list(parts))
