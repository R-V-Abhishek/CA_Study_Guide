"""Lazy page renders (150 dpi PNG), cached by blob and page (S6: ~5 GiB if made eagerly)."""

import os
import threading
from pathlib import Path

import pymupdf

RENDER_DPI = 150

# MuPDF is not thread-safe, and the API renders from a thread pool. Its store also keeps decoded
# fonts and images (up to 256 MB) after a document is closed, so it is emptied after each render.
_MUPDF_LOCK = threading.Lock()


def render_page(
    blob: Path, sha256: str, page_no: int, cache_root: Path, dpi: int = RENDER_DPI
) -> Path:
    """Path to the page's PNG, rendering it on first use."""
    target = cache_root / "renders" / sha256 / f"{page_no}.png"
    if target.exists():
        return target
    with _MUPDF_LOCK:
        if target.exists():  # rendered while this thread waited
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with pymupdf.open(blob) as doc:  # type: ignore[no-untyped-call]
                if not 1 <= page_no <= len(doc):
                    raise ValueError(f"page {page_no} outside 1-{len(doc)} of {sha256}")
                pixmap = doc[page_no - 1].get_pixmap(dpi=dpi)
            png = pixmap.tobytes("png")
        finally:
            pymupdf.TOOLS.store_shrink(100)  # type: ignore[no-untyped-call]
        tmp = target.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(png)
        tmp.replace(target)
    return target
