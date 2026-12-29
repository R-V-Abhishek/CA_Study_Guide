"""Page renders under the API's thread pool: correct, cached, and without MuPDF's store growing."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf
import pytest

from castudy.extract.render import render_page

PAGES = 6


@pytest.fixture
def blob(tmp_path: Path) -> Path:
    doc = pymupdf.open()
    for n in range(1, PAGES + 1):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {n}", fontsize=40)
    path = tmp_path / "doc.pdf"
    doc.save(path)
    doc.close()
    return path


def test_concurrent_renders_are_whole_and_cached(blob: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    jobs = [n for n in range(1, PAGES + 1) for _ in range(4)]  # each page wanted four times at once
    with ThreadPoolExecutor(8) as pool:
        paths = list(pool.map(lambda n: render_page(blob, "f" * 64, n, cache), jobs))
    assert len(set(paths)) == PAGES
    images = {p.read_bytes() for p in paths}
    assert len(images) == PAGES  # no page got another page's image
    for data in images:
        assert pymupdf.Pixmap(data).width > 1000
    assert not list(cache.rglob("*.tmp"))


def test_the_mupdf_store_is_emptied_after_every_render(
    blob: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # This PyMuPDF does not report the store's size, so watch the call that empties it.
    shrinks: list[int] = []
    monkeypatch.setattr(pymupdf.TOOLS, "store_shrink", shrinks.append)
    render_page(blob, "a" * 64, 1, tmp_path)
    render_page(blob, "a" * 64, 1, tmp_path)  # cached: nothing opened
    with pytest.raises(ValueError):
        render_page(blob, "a" * 64, PAGES + 1, tmp_path)
    assert shrinks == [100, 100]


def test_a_page_outside_the_document_is_refused(blob: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="outside 1-6"):
        render_page(blob, "b" * 64, PAGES + 1, tmp_path)
    assert render_page(blob, "b" * 64, 1, tmp_path).exists()  # the lock was released
