"""Download in-scope files into the blob store, incrementally, and orchestrate `caf2 fetch`.

Each file is a conditional GET with the stored ETag / Last-Modified, so an unchanged file
costs one 304. New content must be a real PDF (starts with `%PDF`, opens in PyMuPDF with
at least one page) before it is stored. Documents are immutable: changed content for a
URL becomes a new `document`, and the old one is kept.

Items are processed one at a time (the client already spaces requests) and committed one
by one, so an interrupted run keeps its progress.
"""

import time
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pymupdf
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from castudy.acquire.client import FetchError, PoliteClient
from castudy.acquire.crawl import DiscoveryResult, discover
from castudy.acquire.parsers import SEEDS, Route
from castudy.db.models import Document, IngestRun, SourceItem
from castudy.store.blob_store import BlobStore


class InvalidPdf(Exception):
    """Bytes that are not a readable PDF with at least one page."""


def open_pdf(data: bytes) -> pymupdf.Document:
    """Open PDF bytes with PyMuPDF (raises pymupdf.FileDataError on unreadable data)."""
    return pymupdf.open(stream=data, filetype="pdf")  # type: ignore[no-untyped-call]


def pdf_page_count(data: bytes) -> int:
    """Validate `data` as a PDF and return its page count (> 0), else raise InvalidPdf."""
    if not data.startswith(b"%PDF"):
        raise InvalidPdf(f"not a PDF (starts with {data[:8]!r})")
    try:
        with open_pdf(data) as pdf:
            pages: int = pdf.page_count
    except pymupdf.FileDataError as exc:
        raise InvalidPdf(f"PDF does not open: {exc}") from exc
    if pages < 1:
        raise InvalidPdf("PDF has no pages")
    return pages


def store_document(
    session: Session, store: BlobStore, row: SourceItem, data: bytes, pages: int
) -> tuple[str, bool]:
    """Put `data` in the blob store and make sure a `document` exists for it.

    Returns (sha256, created). An existing document for the same bytes is reused as is.
    """
    sha = store.put(data)
    existing = session.scalars(select(Document).where(Document.sha256 == sha)).one_or_none()
    if existing is not None:
        return sha, False
    session.add(Document(sha256=sha, source_item_id=row.id, page_count=pages, byte_size=len(data)))
    return sha, True


@dataclass(frozen=True)
class DownloadFailure:
    url: str
    error: str


@dataclass
class DownloadResult:
    new: int = 0  # first successful download of a URL
    changed: int = 0  # a downloaded URL now serves different bytes (new document)
    unchanged: int = 0  # 200 with the bytes we already had
    not_modified: int = 0  # 304
    failed: list[DownloadFailure] = field(default_factory=list)

    @property
    def requests(self) -> int:
        return self.new + self.changed + self.unchanged + self.not_modified + len(self.failed)

    def summary(self) -> dict[str, Any]:
        return {
            "new": self.new,
            "changed": self.changed,
            "unchanged": self.unchanged,
            "not_modified": self.not_modified,
            "failed": [asdict(failure) for failure in self.failed],
        }


def download(
    client: PoliteClient,
    session: Session,
    store: BlobStore,
    *,
    categories: Iterable[str] | None = None,
    limit: int | None = None,
    recheck: bool = False,
) -> DownloadResult:
    """Fetch every in-scope file that is new or failed before.

    With `recheck`, files already held are also re-checked with a conditional GET (304 when
    unchanged). That costs one spaced request per file (~20 min for the full manifest), so
    routine runs leave it off: ICAI publishes changed files under new URLs (upload ids).

    `limit` caps network requests (new downloads and re-checks together); not-yet
    downloaded items go first. A failed re-check of a downloaded file keeps the row
    `downloaded` (its document stays valid) and only records `last_error`.
    """
    query = (
        select(SourceItem.id)
        .where(
            SourceItem.status.in_(
                ("discovered", "failed", "downloaded") if recheck else ("discovered", "failed")
            ),
            SourceItem.url.like("http%"),
        )
        .order_by(case((SourceItem.status == "downloaded", 1), else_=0), SourceItem.id)
    )
    if categories is not None:
        query = query.where(SourceItem.category.in_(list(categories)))
    ids = list(session.scalars(query))
    if limit is not None:
        ids = ids[:limit]

    result = DownloadResult()
    for item_id in ids:
        row = session.get_one(SourceItem, item_id)
        _download_one(client, session, store, row, result)
        session.commit()
    return result


def _download_one(
    client: PoliteClient,
    session: Session,
    store: BlobStore,
    row: SourceItem,
    result: DownloadResult,
) -> None:
    had = row.sha256 if row.status == "downloaded" else None
    now = datetime.now(UTC)
    try:
        response = client.get_file(
            row.url,
            etag=row.etag if had else None,
            last_modified=row.last_modified if had else None,
        )
    except FetchError as exc:
        _fail(row, str(exc), now, result)
        return
    row.checked_at = now
    if response.status == "not_modified":
        result.not_modified += 1
        return
    data = response.content or b""
    try:
        pages = pdf_page_count(data)
    except InvalidPdf as exc:
        _fail(row, f"{row.url}: {exc}", now, result)
        return
    sha, _ = store_document(session, store, row, data, pages)
    if had == sha:
        result.unchanged += 1
    elif had is None:
        result.new += 1
    else:
        result.changed += 1
    row.status, row.sha256, row.last_error = "downloaded", sha, None
    row.etag, row.last_modified, row.byte_size = (
        response.etag,
        response.last_modified,
        len(data),
    )
    if had != sha:
        row.downloaded_at = now


def _fail(row: SourceItem, error: str, now: datetime, result: DownloadResult) -> None:
    row.checked_at = now
    row.last_error = error
    if row.status != "downloaded":
        row.status = "failed"
    result.failed.append(DownloadFailure(row.url, error))


# --------------------------------------------------------------------------- caf2 fetch


@dataclass
class FetchOutcome:
    run_id: int
    status: str
    report: dict[str, Any]
    discovery: DiscoveryResult
    downloads: DownloadResult | None


def run_fetch(
    client: PoliteClient,
    session: Session,
    store: BlobStore,
    *,
    trigger: str = "caf2 fetch",
    discover_only: bool = False,
    categories: Sequence[str] | None = None,
    limit: int | None = None,
    recheck: bool = False,
    saved_pages: Sequence[Path] = (),
    seeds: Sequence[str] = SEEDS,
    routes: list[Route] | None = None,
) -> FetchOutcome:
    """Discover, then download (unless `discover_only`), recorded as one `ingest_run`.

    An exception marks the run failed (with the error in its report) and is re-raised.
    """
    run = IngestRun(trigger=trigger[:64], status="running")
    session.add(run)
    session.commit()
    report: dict[str, Any] = {
        "discover_only": discover_only,
        "categories": None if categories is None else list(categories),
        "recheck": recheck,
    }
    started = time.monotonic()
    try:
        discovery = discover(
            client, session, seeds=seeds, routes=routes, saved_pages=saved_pages,
            categories=categories,
        )  # fmt: skip
        report["discover_s"] = round(time.monotonic() - started, 3)
        report["discovery"] = discovery.summary()
        downloads = None
        if not discover_only:
            begun = time.monotonic()
            downloads = download(
                client, session, store, categories=categories, limit=limit, recheck=recheck
            )
            report["download_s"] = round(time.monotonic() - begun, 3)
            report["downloads"] = downloads.summary()
    except BaseException as exc:
        session.rollback()
        report["error"] = f"{type(exc).__name__}: {exc}"
        _finish(session, run, "failed", report, client, started)
        raise
    _finish(session, run, "succeeded", report, client, started)
    return FetchOutcome(run.id, run.status, report, discovery, downloads)


def _finish(
    session: Session,
    run: IngestRun,
    status: str,
    report: dict[str, Any],
    client: PoliteClient,
    started: float,
) -> None:
    stats = asdict(client.stats)
    stats["by_status"] = {str(code): count for code, count in stats["by_status"].items()}
    report["requests"] = stats
    report["total_s"] = round(time.monotonic() - started, 3)
    run.status, run.report, run.finished_at = status, report, datetime.now(UTC)
    session.commit()
