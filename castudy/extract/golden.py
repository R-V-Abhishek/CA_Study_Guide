"""Golden set (contract 7, decision D1).

The repo is public, so extracted ICAI text is never committed:
- committed `tests/golden/<family>/<sha12>.json`: structure only — numbers, kinds, page
  spans, marks, MCQ keys and option counts, SHA-256 of whitespace-normalised question and
  answer text, and at most the first 60 characters of each;
- local `data/golden/<family>/<sha12>.json` (ignored): the full verified text.

`check` re-extracts each golden unit from the blobs (no database) and compares structure
and hashes exactly. Golden files are regression tests: never weaken one to pass a change.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from castudy.extract.models import ExtractedItem, ExtractionUnit, PageSpan, text_sha
from castudy.extract.process import ProcessConfig, ProcessedUnit, blob_path, process_unit

SNIPPET = 60
COMMITTED_ROOT = Path("tests/golden")
LOCAL_ROOT = Path("data/golden")


class GoldenItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    kind: str
    question: str  # "primary:3-4"
    answer: str | None
    qp: str | None
    marks: str | None
    mcq_key: str | None
    mcq_options: int | None
    or_group: str | None
    status: str
    question_sha: str
    answer_sha: str | None
    question_head: str
    answer_head: str | None


class GoldenFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: ExtractionUnit
    extractor: str
    outcome: str
    items: tuple[GoldenItem, ...]
    verified: str  # how the items were verified, e.g. "renders, item by item, 2026-12-05"


def _span(span: PageSpan | None) -> str | None:
    return None if span is None else f"{span.doc}:{span.start}-{span.end}"


def golden_items(processed: ProcessedUnit) -> tuple[GoldenItem, ...]:
    def status(path: str) -> str:
        checks = processed.item_checks.get(path, [])
        return (
            "attention"
            if any(not c.ok and c.severity == "blocking" for c in checks)
            else "published"
        )

    def one(path: str, item: ExtractedItem) -> GoldenItem:
        return GoldenItem(
            path=path,
            kind=item.kind,
            question=_span(item.question) or "",
            answer=_span(item.answer),
            qp=_span(item.qp),
            marks=None if item.marks is None else str(item.marks.normalize()),
            mcq_key=item.mcq_key,
            mcq_options=None if item.mcq_options is None else len(item.mcq_options),
            or_group=item.or_group,
            status=status(path),
            question_sha=text_sha(item.question_text) or "",
            answer_sha=text_sha(item.answer_text),
            question_head=" ".join(item.question_text.split())[:SNIPPET],
            answer_head=None
            if item.answer_text is None
            else " ".join(item.answer_text.split())[:SNIPPET],
        )

    return tuple(one("/".join(path), item) for path, item in processed.result.walk())


def file_name(unit: ExtractionUnit) -> str:
    return f"{unit.family}/{unit.primary.sha256[:12]}.json"


def record(
    processed: ProcessedUnit,
    verified: str,
    committed_root: Path = COMMITTED_ROOT,
    local_root: Path = LOCAL_ROOT,
) -> Path:
    """Write the committed structure file and the local full-text file for a unit."""
    golden = GoldenFile(
        unit=processed.unit,
        extractor=f"{processed.result.extractor}@{processed.result.version}",
        outcome=processed.outcome,
        items=golden_items(processed),
        verified=verified,
    )
    target = committed_root / file_name(processed.unit)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(golden.model_dump_json(indent=1) + "\n")
    full = {
        "/".join(path): {
            "question": item.question_text,
            "answer": item.answer_text,
            "options": item.mcq_options,
        }
        for path, item in processed.result.walk()
    }
    local = local_root / file_name(processed.unit)
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_text(json.dumps(full, indent=1, ensure_ascii=False) + "\n")
    return target


@dataclass
class GoldenReport:
    path: Path
    skipped: str | None  # why it could not run (blobs missing)
    differences: list[str]

    @property
    def ok(self) -> bool:
        return self.skipped is None and not self.differences


def compare(golden: GoldenFile, processed: ProcessedUnit) -> list[str]:
    diffs: list[str] = []
    if golden.outcome != processed.outcome:
        diffs.append(f"outcome {golden.outcome} -> {processed.outcome}")
    want = {item.path: item for item in golden.items}
    got = {item.path: item for item in golden_items(processed)}
    for path in want.keys() - got.keys():
        diffs.append(f"missing item {path}")
    for path in got.keys() - want.keys():
        diffs.append(f"unexpected item {path}")
    for path in want.keys() & got.keys():
        a, b = want[path].model_dump(), got[path].model_dump()
        for key in a:
            if a[key] != b[key]:
                diffs.append(f"{path}.{key}: {a[key]!r} -> {b[key]!r}")
    return sorted(diffs)


def check_file(path: Path, config: ProcessConfig) -> GoldenReport:
    golden = GoldenFile.model_validate_json(path.read_text())
    missing = [
        d.sha256[:12]
        for d in (*golden.unit.documents, *golden.unit.related)
        if not blob_path(config.blob_root, d.sha256).exists()
    ]
    if missing:
        return GoldenReport(path, f"blobs not present: {missing}", [])
    return GoldenReport(path, None, compare(golden, process_unit(golden.unit, config)))


def check_all(config: ProcessConfig, root: Path = COMMITTED_ROOT) -> list[GoldenReport]:
    return [check_file(path, config) for path in sorted(root.rglob("*.json"))]
