import hashlib
from pathlib import Path

import httpx
import pymupdf
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.acquire.client import PoliteClient
from castudy.acquire.download import DownloadResult, download, run_fetch
from castudy.acquire.models import DiscoveredLink, ParseResult
from castudy.acquire.parsers import route
from castudy.db.models import Document, IngestRun, SourceItem
from castudy.store.blob_store import BlobStore
from castudy.testing.icai import FakeClock

CDN = "https://resource.cdn.icai.org"
PAGE = "https://www.icai.org/post/toy"


def make_pdf(text: str) -> bytes:
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), text)
    data: bytes = pdf.tobytes()
    return data


class Cdn:
    """A fake CDN: `files[url]` is bytes, or an int status. Honours If-None-Match."""

    def __init__(self, files: dict[str, bytes | int], pages: dict[str, str] | None = None):
        self.files = files
        self.pages = pages or {}
        self.requests: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in self.pages:
            return httpx.Response(200, text=self.pages[url])
        if request.url.host != "resource.cdn.icai.org":
            return httpx.Response(404)
        self.requests.append(url)
        body = self.files.get(url, 404)
        if isinstance(body, int):
            return httpx.Response(body)
        etag = '"' + hashlib.md5(body).hexdigest() + '"'
        if request.headers.get("if-none-match") == etag:
            return httpx.Response(304, headers={"etag": etag})
        headers = {"etag": etag, "last-modified": "Tue, 01 Dec 2026 10:00:00 GMT"}
        return httpx.Response(200, content=body, headers=headers)

    def client(self) -> PoliteClient:
        return PoliteClient(transport=httpx.MockTransport(self.handler), clock=FakeClock())


def add_rows(engine: Engine, *names: str, status: str = "discovered") -> None:
    with Session(engine) as session:
        for name in names:
            session.add(
                SourceItem(
                    url=f"{CDN}/{name}",
                    listing_url=PAGE,
                    category="rtp",
                    title=name,
                    paper=1,
                    attempt="2026-11",
                    status=status,
                    skip_reason="hindi" if status == "skipped" else None,
                )  # fmt: skip
            )
        session.commit()


def fetch_all(
    engine: Engine, cdn: Cdn, store: BlobStore, limit: int | None = None, recheck: bool = False
) -> DownloadResult:
    with cdn.client() as client, Session(engine) as session:
        return download(client, session, store, limit=limit, recheck=recheck)


def snapshot(engine: Engine) -> dict[str, tuple[object, ...]]:
    with Session(engine) as session:
        return {
            row.url.rsplit("/", 1)[-1]: (row.status, row.sha256, row.etag, row.last_error)
            for row in session.scalars(select(SourceItem))
        }


def test_download_then_recheck_is_all_not_modified(engine: Engine, tmp_path: Path) -> None:
    pdf = make_pdf("RTP Paper 1")
    cdn = Cdn({f"{CDN}/1a.pdf": pdf, f"{CDN}/2b.pdf": make_pdf("RTP Paper 2")})
    add_rows(engine, "1a.pdf", "2b.pdf")
    add_rows(engine, "3hi.pdf", status="skipped")
    store = BlobStore(tmp_path / "blobs")

    first = fetch_all(engine, cdn, store)
    assert (first.new, first.not_modified, first.failed) == (2, 0, [])
    assert f"{CDN}/3hi.pdf" not in cdn.requests
    with Session(engine) as session:
        row = session.scalars(select(SourceItem).where(SourceItem.url == f"{CDN}/1a.pdf")).one()
        assert row.status == "downloaded" and row.byte_size == len(pdf)
        assert row.sha256 == hashlib.sha256(pdf).hexdigest() and store.read(row.sha256) == pdf
        assert row.etag and row.last_modified and row.downloaded_at and row.checked_at
        doc = session.scalars(select(Document).where(Document.sha256 == row.sha256)).one()
        assert (doc.source_item_id, doc.page_count, doc.byte_size) == (row.id, 1, len(pdf))

    before = snapshot(engine)
    requests_before = len(cdn.requests)
    routine = fetch_all(engine, cdn, store)  # default: files already held are not re-checked
    assert (routine.new, routine.not_modified) == (0, 0)
    assert len(cdn.requests) == requests_before
    second = fetch_all(engine, cdn, store, recheck=True)
    assert (second.new, second.changed, second.not_modified) == (0, 0, 2)
    assert snapshot(engine) == before


def test_invalid_and_missing_files_fail(engine: Engine, tmp_path: Path) -> None:
    cdn = Cdn(
        {f"{CDN}/1html.pdf": b"<html>login</html>", f"{CDN}/2bad.pdf": b"%PDF-1.7 broken",
         f"{CDN}/3gone.pdf": 404, f"{CDN}/4ok.pdf": make_pdf("ok")}
    )  # fmt: skip
    add_rows(engine, "1html.pdf", "2bad.pdf", "3gone.pdf", "4ok.pdf")
    result = fetch_all(engine, cdn, BlobStore(tmp_path))
    assert result.new == 1
    state = snapshot(engine)
    assert state["4ok.pdf"][0] == "downloaded"
    for name, error in (("1html.pdf", "not a PDF"), ("2bad.pdf", "does not open"),
                        ("3gone.pdf", "HTTP 404")):  # fmt: skip
        status, sha, _, last_error = state[name]
        assert (status, sha) == ("failed", None) and error in str(last_error)

    cdn.files[f"{CDN}/3gone.pdf"] = make_pdf("back")
    retry = fetch_all(engine, cdn, BlobStore(tmp_path))
    assert retry.new == 1 and snapshot(engine)["3gone.pdf"][3] is None


def test_changed_content_makes_a_new_document(engine: Engine, tmp_path: Path) -> None:
    url = f"{CDN}/1a.pdf"
    cdn = Cdn({url: make_pdf("version 1")})
    add_rows(engine, "1a.pdf")
    store = BlobStore(tmp_path)
    fetch_all(engine, cdn, store)
    old_sha = snapshot(engine)["1a.pdf"][1]
    cdn.files[url] = make_pdf("version 2")
    result = fetch_all(engine, cdn, store, recheck=True)
    assert (result.new, result.changed) == (0, 1)
    new_sha = snapshot(engine)["1a.pdf"][1]
    assert new_sha != old_sha
    with Session(engine) as session:
        assert set(session.scalars(select(Document.sha256))) == {old_sha, new_sha}

    cdn.files[url] = 404  # a failed re-check keeps the downloaded file
    fetch_all(engine, cdn, store, recheck=True)
    status, sha, _, error = snapshot(engine)["1a.pdf"]
    assert (status, sha) == ("downloaded", new_sha) and "HTTP 404" in str(error)


def test_same_bytes_share_one_document(engine: Engine, tmp_path: Path) -> None:
    pdf = make_pdf("shared")
    add_rows(engine, "1a.pdf", "2b.pdf")
    fetch_all(engine, Cdn({f"{CDN}/1a.pdf": pdf, f"{CDN}/2b.pdf": pdf}), BlobStore(tmp_path))
    with Session(engine) as session:
        assert len(session.scalars(select(Document)).all()) == 1
    assert {state[0] for state in snapshot(engine).values()} == {"downloaded"}


def test_limit_caps_requests_and_new_items_go_first(engine: Engine, tmp_path: Path) -> None:
    files: dict[str, bytes | int] = {f"{CDN}/{n}.pdf": make_pdf(str(n)) for n in range(1, 5)}
    cdn = Cdn(files)
    add_rows(engine, "1.pdf")
    fetch_all(engine, cdn, BlobStore(tmp_path))
    add_rows(engine, "2.pdf", "3.pdf", "4.pdf")
    cdn.requests.clear()
    result = fetch_all(engine, cdn, BlobStore(tmp_path), limit=2)
    assert result.new == 2 and cdn.requests == [f"{CDN}/2.pdf", f"{CDN}/3.pdf"]
    assert snapshot(engine)["4.pdf"][0] == "discovered"


def toy(url: str, html: str) -> ParseResult:
    links = [
        DiscoveredLink(url=href, category="rtp", title=href, paper=1, attempt="2026-11",
                       role="question")
        for href in html.split()
    ]  # fmt: skip
    return ParseResult(links=links)


def test_run_fetch_records_an_ingest_run(engine: Engine, tmp_path: Path) -> None:
    files: dict[str, bytes | int] = {f"{CDN}/1.pdf": make_pdf("1"), f"{CDN}/2.pdf": 404}
    cdn = Cdn(files, pages={PAGE: " ".join(files)})
    routes = [route(r"https://www\.icai\.org/post/toy", toy)]
    store = BlobStore(tmp_path)
    with cdn.client() as client, Session(engine) as session:
        outcome = run_fetch(client, session, store, seeds=(PAGE,), routes=routes)
    assert outcome.status == "succeeded"
    report = outcome.report
    assert report["discovery"]["links_discovered"] == 2
    assert report["discovery"]["rows_inserted"] == 2
    assert report["downloads"]["new"] == 1 and len(report["downloads"]["failed"]) == 1
    assert report["requests"]["cdn"] == 1 and report["requests"]["by_status"]["404"] == 2
    assert {"discover_s", "download_s", "total_s"} <= set(report)

    with cdn.client() as client, Session(engine) as session:
        again = run_fetch(client, session, store, seeds=(PAGE,), routes=routes, recheck=True)
        runs = session.scalars(select(IngestRun).order_by(IngestRun.id)).all()
        assert [run.status for run in runs] == ["succeeded", "succeeded"]
        assert runs[0].finished_at is not None and runs[0].report["downloads"]["new"] == 1
    assert again.report["discovery"]["rows_changed"] == 0
    assert again.report["downloads"]["new"] == 0 and again.report["downloads"]["not_modified"] == 1
    assert again.report["recheck"] is True

    with cdn.client() as client, Session(engine) as session:
        only = run_fetch(client, session, store, seeds=(PAGE,), routes=routes, discover_only=True)
    assert "downloads" not in only.report and only.downloads is None


def test_run_fetch_marks_failure(engine: Engine, tmp_path: Path) -> None:
    saved = tmp_path / "saved.html"
    saved.write_text("<html></html>")
    with Cdn({}).client() as client, Session(engine) as session:
        with pytest.raises(NotImplementedError):
            run_fetch(client, session, BlobStore(tmp_path / "b"), saved_pages=[saved])
        run = session.scalars(select(IngestRun)).one()
        assert run.status == "failed" and "NotImplementedError" in run.report["error"]
