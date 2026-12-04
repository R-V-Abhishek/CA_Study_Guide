"""Process one unit in a worker: read pages, extract, run every check, decide the outcome.

Pure apart from reading blobs and the OCR cache, so it can run in a process pool and in
the golden check without a database.
"""

import hashlib
import json
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from castudy.extract.checks import blocking_failures, item_checks, unit_checks
from castudy.extract.models import CheckResult, ExtractionResult, ExtractionUnit, Outcome
from castudy.extract.pages import (
    PAGE_LAYER_VERSION,
    OcrEngine,
    PageText,
    TesseractEngine,
    read_document,
)
from castudy.extract.registry import get_extractor, slots

# Families that extract items; the others only record page text and an outcome.
ITEM_FAMILIES = {"mtp", "qp_sa", "rtp", "booklet", "ibs", "model_test_paper", "study_material"}


@dataclass(frozen=True)
class PageRow:
    page_no: int
    text: str
    source: str
    chars: int
    ocr_confidence: float | None
    has_table: bool


@dataclass
class ProcessedUnit:
    unit: ExtractionUnit
    result: ExtractionResult
    signature: str
    outcome: Outcome
    note: str | None
    unit_checks: list[CheckResult] = field(default_factory=list)
    item_checks: dict[str, list[CheckResult]] = field(default_factory=dict)  # by "Q1/(a)"
    page_rows: dict[int, list[PageRow]] = field(default_factory=dict)  # by document_id
    ocr_pages: int = 0
    pages: int = 0


def signature(unit: ExtractionUnit, extractor: str, version: str) -> str:
    """Changes when the extractor version or any input document changes."""
    payload = json.dumps(
        {
            "family": unit.family,
            "extractor": extractor,
            "version": version,
            "pages": PAGE_LAYER_VERSION,
            "docs": slots(unit),
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def blob_path(blob_root: Path, sha256: str) -> Path:
    return blob_root / sha256[:2] / sha256[2:4] / f"{sha256}.pdf"


@dataclass(frozen=True)
class ProcessConfig:
    blob_root: Path
    ocr_cache: Path | None
    vocabulary: frozenset[str] | None
    ocr: bool = True


def read_unit_pages(unit: ExtractionUnit, config: ProcessConfig) -> dict[str, list[PageText]]:
    engine: OcrEngine | None = TesseractEngine() if config.ocr else None
    return {
        slot: read_document(
            blob_path(config.blob_root, sha),
            sha,
            ocr=engine,
            cache_dir=config.ocr_cache,
            vocabulary=config.vocabulary,
        )
        for slot, sha in slots(unit).items()
    }


def run_checks(
    unit: ExtractionUnit, result: ExtractionResult, pages: dict[str, list[PageText]]
) -> tuple[list[CheckResult], dict[str, list[CheckResult]], Outcome, str | None]:
    if result.outcome in ("excluded", "failed") or unit.family not in ITEM_FAMILIES:
        settled: Outcome = result.outcome or "ok"
        return [], {}, settled, result.note
    per_item = {
        "/".join(path): item_checks(item, result, unit, pages) for path, item in result.walk()
    }
    doc_checks = unit_checks(result, unit)
    attention_items = sum(1 for checks in per_item.values() if blocking_failures(checks))
    failed_doc = blocking_failures(doc_checks)
    notes = [f"{c.name}: {c.detail}" for c in failed_doc]
    if attention_items:
        notes.append(f"{attention_items} item(s) need attention")
    if result.note:
        notes.insert(0, result.note)
    outcome: Outcome = result.outcome or ("attention" if failed_doc or attention_items else "ok")
    return doc_checks, per_item, outcome, "; ".join(notes) or None


def process_unit(unit: ExtractionUnit, config: ProcessConfig) -> ProcessedUnit:
    extractor = get_extractor(unit.family)
    sig = signature(unit, extractor.name, extractor.version)
    try:
        pages = read_unit_pages(unit, config)
    except Exception as exc:  # unreadable blob: recorded as this document's failure
        result = ExtractionResult(
            unit_key=unit.key,
            extractor=extractor.name,
            version=extractor.version,
            outcome="failed",
            note=f"failed: reading pages: {exc!r}",
        )
        return ProcessedUnit(unit, result, sig, "failed", result.note)
    try:
        result = extractor.extract(unit, pages)
    except Exception as exc:  # an extractor bug fails this unit visibly, not the run
        tail = traceback.format_exc(limit=3).strip().splitlines()[-1]
        result = ExtractionResult(
            unit_key=unit.key,
            extractor=extractor.name,
            version=extractor.version,
            outcome="failed",
            note=f"failed: {exc!r} ({tail})",
        )
    doc_checks, per_item, outcome, note = run_checks(unit, result, pages)
    slot_doc = {"primary": unit.primary, "answer": unit.answer, "qp": unit.qp}
    slot_doc |= {f"corrigendum:{i}": d for i, d in enumerate(unit.corrigenda)}
    rows: dict[int, list[PageRow]] = {}
    for slot, doc_pages in pages.items():
        doc = slot_doc.get(slot)
        if doc is None:  # related documents belong to other units
            continue
        rows[doc.document_id] = [
            PageRow(
                page_no=p.page_no,
                text=p.text,
                source=p.source,
                chars=p.chars,
                ocr_confidence=p.ocr_confidence,
                has_table=p.has_table,
            )
            for p in doc_pages
        ]
    all_pages = [p for slot, ps in pages.items() if slot in slot_doc for p in ps]
    return ProcessedUnit(
        unit=unit,
        result=result,
        signature=sig,
        outcome=outcome,
        note=note,
        unit_checks=doc_checks,
        item_checks=per_item,
        page_rows=rows,
        ocr_pages=sum(1 for p in all_pages if p.source == "ocr"),
        pages=len(all_pages),
    )
