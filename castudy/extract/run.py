"""`caf2 extract`: offline extraction of every document in the blob store (contract 6)."""

import os
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.db.models import Document, IngestRun, SourceItem
from castudy.extract.models import DocRef, ExtractionUnit
from castudy.extract.pages import (
    build_vocabulary,
    load_vocabulary,
    read_document,
    save_vocabulary,
    vocabulary_words,
)
from castudy.extract.persist import save_unit
from castudy.extract.process import ProcessConfig, ProcessedUnit, blob_path, process_unit, signature
from castudy.extract.registry import get_extractor
from castudy.extract.units import build_units

VOCABULARY_FILE = "vocabulary.txt"


@dataclass
class ExtractOutcome:
    run_id: int
    units: int
    skipped: int
    seconds: float
    pages: int = 0
    ocr_pages: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: list[str] = field(default_factory=list)
    published: int = 0
    attention: int = 0
    failed: list[str] = field(default_factory=list)

    def as_json(self) -> dict[str, object]:
        return {
            "units": self.units,
            "skipped": self.skipped,
            "seconds": round(self.seconds, 1),
            "pages": self.pages,
            "ocr_pages": self.ocr_pages,
            "outcomes": dict(self.outcomes),
            "items": {
                "inserted": self.inserted,
                "updated": self.updated,
                "unchanged": self.unchanged,
                "deleted": self.deleted,
                "published": self.published,
                "attention": self.attention,
            },
            "failed": self.failed,
        }


def load_docrefs(session: Session) -> list[DocRef]:
    rows = session.execute(
        select(Document, SourceItem).join(SourceItem, Document.source_item_id == SourceItem.id)
    ).all()
    return [
        DocRef(
            document_id=doc.id,
            sha256=doc.sha256,
            category=src.category,
            role=src.role,
            paper=src.paper,
            group_no=src.group_no,
            attempt=src.attempt,
            edition=src.edition,
            part=src.part,
            title=src.title,
            page_count=doc.page_count,
        )
        for doc, src in rows
    ]


def _native_words(path: Path) -> Counter[str]:
    counts: Counter[str] = Counter()
    for page in read_document(path, "-"):
        if page.source == "native":
            counts.update(vocabulary_words(page.text))
    return counts


def ensure_vocabulary(
    docs: Sequence[DocRef], blob_root: Path, cache_root: Path, jobs: int
) -> frozenset[str]:
    """The frozen OCR-scoring vocabulary: built once from all native text, then reused."""
    path = cache_root / VOCABULARY_FILE
    if path.exists():
        return load_vocabulary(path)
    counts: Counter[str] = Counter()
    paths = [blob_path(blob_root, d.sha256) for d in docs]
    with ProcessPoolExecutor(jobs) as pool:
        for found in pool.map(_native_words, paths, chunksize=4):
            counts.update(found)
    vocabulary = build_vocabulary(counts)
    save_vocabulary(path, vocabulary)
    return vocabulary


def select_units(
    units: Sequence[ExtractionUnit],
    stored: dict[int, str | None],
    *,
    categories: Sequence[str] | None,
    document: str | None,
    force: bool,
) -> list[ExtractionUnit]:
    chosen = []
    for unit in units:
        if categories and not {d.category for d in unit.documents} & set(categories):
            continue
        if document and document not in {d.sha256 for d in unit.documents}:
            continue
        if not force:
            extractor = get_extractor(unit.family)
            sig = signature(unit, extractor.name, extractor.version)
            if all(stored.get(d.document_id) == sig for d in unit.documents):
                continue
        chosen.append(unit)
    return chosen


def default_jobs() -> int:
    return max(1, (os.cpu_count() or 2) - 1)


def run_extract(
    session: Session,
    *,
    blob_root: Path,
    cache_root: Path,
    trigger: str,
    categories: Sequence[str] | None = None,
    document: str | None = None,
    force: bool = False,
    jobs: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> ExtractOutcome:
    started = time.perf_counter()
    jobs = jobs or default_jobs()
    run = IngestRun(trigger=trigger[:64])
    session.add(run)
    session.commit()

    docs = load_docrefs(session)
    units = build_units(docs)
    stored = dict(session.execute(select(Document.id, Document.extract_signature)).all())
    todo = select_units(units, stored, categories=categories, document=document, force=force)
    outcome = ExtractOutcome(
        run_id=run.id, units=len(todo), skipped=len(units) - len(todo), seconds=0.0
    )
    try:
        vocabulary = ensure_vocabulary(docs, blob_root, cache_root, jobs) if todo else None
        config = ProcessConfig(
            blob_root=blob_root, ocr_cache=cache_root / "ocr", vocabulary=vocabulary
        )
        # Big units first so the pool stays busy to the end.
        todo.sort(key=lambda u: -sum(d.page_count for d in u.documents))
        work = partial(process_unit, config=config)
        with ProcessPoolExecutor(jobs) if jobs > 1 else nullcontext() as pool:
            # --jobs 1 runs in this process (debugging, tests).
            results = pool.map(work, todo) if pool else map(work, todo)
            for done, processed in enumerate(results, start=1):
                _save(session, processed, outcome)
                if progress and (done % 25 == 0 or done == len(todo)):
                    progress(f"{done}/{len(todo)} units")
        run.status = "succeeded"
    except BaseException:
        session.rollback()
        run.status = "failed"
        raise
    finally:
        outcome.seconds = time.perf_counter() - started
        run.report = outcome.as_json()
        run.finished_at = datetime.now(UTC)
        session.commit()
    return outcome


def _save(session: Session, processed: ProcessedUnit, outcome: ExtractOutcome) -> None:
    stats = save_unit(session, processed, datetime.now(UTC))
    session.commit()
    outcome.pages += processed.pages
    outcome.ocr_pages += processed.ocr_pages
    for doc in processed.unit.documents:
        outcome.outcomes[processed.outcome] += 1
        if processed.outcome == "failed":
            outcome.failed.append(f"{doc.document_id} {doc.category}: {processed.note}")
    outcome.inserted += stats.inserted
    outcome.updated += stats.updated
    outcome.unchanged += stats.unchanged
    outcome.deleted += stats.deleted
    outcome.published += stats.published
    outcome.attention += stats.attention
