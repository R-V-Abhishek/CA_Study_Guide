"""Sheet file format, `format_version` 1 (R1 contract 2).

Drafts are JSON files in `data/sheets/P<paper>/<slug>.json` (git-ignored). The models validate
structure only (check K1); K2-K7 are in `castudy.sheets.checks`. Text fields are plain text with
`**bold**` and `*italic*` only, so the format carries no raw HTML. This module and the JSON Schema
exported from it hold no ICAI text.
"""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

FORMAT_VERSION = 1
MAX_BLOCK_CHARS = 600  # K6, per block

# a tag-like "<b>" or "</p>"; a bare "<" in "EPS < 5" is fine
_HTML = re.compile(r"</?[A-Za-z!]")

Text = Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]


def _plain(value: str) -> str:
    if _HTML.search(value):
        raise ValueError("raw HTML is not allowed; use plain text with **bold** or *italic*")
    return value


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PlainText(_Strict):
    @model_validator(mode="after")
    def _no_html(self) -> "PlainText":
        for name, value in self:
            _check_plain(name, value)
        return self


def _check_plain(name: str, value: object) -> None:
    """Reject raw HTML in any string reachable from a field (not the tex source)."""
    if name == "tex":
        return
    if isinstance(value, str):
        _plain(value)
    elif isinstance(value, BaseModel):
        for inner_name, inner in value:
            _check_plain(inner_name, inner)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            _check_plain(name, inner)


class Cite(_Strict):
    document_id: int = Field(ge=1)
    page: int = Field(ge=1)  # file page, 1-based; the app shows the printed folio (S6)


Cites = Annotated[tuple[Cite, ...], Field(min_length=1)]


class Term(PlainText):
    term: Text
    definition: Text
    cites: Cites


class Terms(PlainText):
    kind: Literal["terms"]
    label: Text
    terms: Annotated[tuple[Term, ...], Field(min_length=1)]


class Row(PlainText):
    label: Text
    cells: tuple[Text, ...]


class Table(PlainText):
    kind: Literal["table"]
    caption: Text
    row_header: Text
    columns: Annotated[tuple[Text, ...], Field(min_length=2, max_length=4)]  # not the row label
    rows: Annotated[tuple[Row, ...], Field(min_length=1)]
    cites: Cites

    @model_validator(mode="after")
    def _rectangular(self) -> "Table":
        for row in self.rows:
            if len(row.cells) != len(self.columns):
                raise ValueError(
                    f"row {row.label!r} has {len(row.cells)} cells, not {len(self.columns)}"
                )
        return self


class FlowStep(PlainText):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,16}$")]
    text: Text
    edge: Text | None = None  # the label on the arrow into this step
    children: tuple["FlowStep", ...] = ()


def _step_ids(steps: tuple[FlowStep, ...]) -> list[str]:
    return [i for s in steps for i in [s.id, *_step_ids(s.children)]]


class Flow(PlainText):
    kind: Literal["flow"]
    label: Text
    layout: Literal["row", "tree", "decision"]
    steps: Annotated[tuple[FlowStep, ...], Field(min_length=1)]
    cites: Cites

    @model_validator(mode="after")
    def _shape(self) -> "Flow":
        ids = _step_ids(self.steps)
        if len(ids) != len(set(ids)):
            raise ValueError("step ids must be unique within a flow")
        if self.layout == "row" and any(s.children for s in self.steps):
            raise ValueError("a row flow has no children")
        return self


class Where(PlainText):
    symbol: Text  # TeX
    meaning: Text


class Formula(PlainText):
    kind: Literal["formula"]
    label: Text
    tex: Text  # rendered with Temml; check K4
    where: tuple[Where, ...] = ()
    cites: Cites


class Grid(PlainText):
    columns: Annotated[tuple[Text, ...], Field(min_length=1, max_length=6)]
    rows: Annotated[tuple[tuple[Text, ...], ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _rectangular(self) -> "Grid":
        if any(len(r) != len(self.columns) for r in self.rows):
            raise ValueError("every grid row needs one cell per column")
        return self


class Example(PlainText):
    kind: Literal["example"]
    title: Text
    given: Text
    grid: Grid | None = None
    steps: Annotated[tuple[Text, ...], Field(min_length=1)]
    answer: Text
    cites: Cites


class Line(PlainText):
    side: Literal["dr", "cr"]
    account: Text
    amount: Text | None = None


class Entries(PlainText):
    kind: Literal["entries"]
    caption: Text
    lines: Annotated[tuple[Line, ...], Field(min_length=2)]
    narration: Text | None = None
    cites: Cites


class KeyIdea(PlainText):
    kind: Literal["key_idea"]
    text: Text
    cites: Cites


class Pitfall(PlainText):
    kind: Literal["pitfall"]
    text: Text
    cites: Cites
    comment_ids: tuple[int, ...] = ()  # examiner_comment ids


class Hook(PlainText):
    kind: Literal["hook"]
    text: Text
    cites: Cites
    exam_item_ids: tuple[int, ...] = ()


class MemoryAid(PlainText):
    """A mnemonic or analogy (O1). No page cite of its own: it encodes a cited block."""

    kind: Literal["memory_aid"]
    form: Literal["mnemonic", "analogy"]
    text: Text
    encodes: Annotated[
        str, StringConstraints(pattern=r"^[1-9][0-9]*\.[1-9][0-9]*$")
    ]  # section.block


class Printed(PlainText):
    """A source error: what the study material prints against the standard form."""

    kind: Literal["printed"]
    printed: Text
    standard: Text
    cites: Cites


Block = Annotated[
    Terms
    | Table
    | Flow
    | Formula
    | Example
    | Entries
    | KeyIdea
    | Pitfall
    | Hook
    | MemoryAid
    | Printed,
    Field(discriminator="kind"),
]
BLOCK_KINDS = (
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
block_adapter: TypeAdapter[Block] = TypeAdapter(Block)


class Section(PlainText):
    number: Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]*$")]
    title: Text
    subtitle: Text
    cites: Cites
    blocks: Annotated[tuple[Block, ...], Field(min_length=1)]


class Omitted(PlainText):
    topic_id: int
    reason: Text


class Sheet(PlainText):
    concept_id: int
    title: Text
    format_version: Literal[1]
    sections: Annotated[tuple[Section, ...], Field(min_length=1)]
    omitted: tuple[Omitted, ...] = ()

    @model_validator(mode="after")
    def _structure(self) -> "Sheet":
        numbers = [s.number for s in self.sections]
        if numbers != [str(n) for n in range(1, len(numbers) + 1)]:
            raise ValueError("section numbers must run 1, 2, 3 ... in order")
        for section in self.sections:
            for position, block in enumerate(section.blocks, 1):
                if isinstance(block, MemoryAid):
                    self._check_encodes(section.number, position, block)
        return self

    def _check_encodes(self, number: str, position: int, aid: MemoryAid) -> None:
        sec, blk = (int(part) for part in aid.encodes.split("."))
        if sec > len(self.sections) or blk > len(self.sections[sec - 1].blocks):
            raise ValueError(
                f"memory_aid {number}.{position} encodes {aid.encodes}, which is absent"
            )
        target = self.sections[sec - 1].blocks[blk - 1]
        if isinstance(target, MemoryAid):
            raise ValueError(f"memory_aid {number}.{position} must encode a cited block")


def export_json_schema() -> dict[str, object]:
    schema = Sheet.model_json_schema()
    schema["title"] = "Sheet"
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return schema
