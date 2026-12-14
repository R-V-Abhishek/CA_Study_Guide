"""Printed folios (R1 S6): one printed page number per document page, by sequence consistency.

Students know a page by its printed folio ("8.55"), not its file page. The running head (the
first line or two) of most study-material pages carries one, but some pages hold two
folio-like tokens (a leftover from an earlier edition: "5.64 2.64"). The right token is the one
that keeps counting in step with the file page: within one document, `(chapter part, number -
file page)` is constant along a run of pages. The pure rule is `derive_folios`;
`document_folios` reads the running heads from the database and caches the result per document
until its page rows change.
"""

import re
import threading
from collections.abc import Mapping

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from castudy.db.models import DocumentPage

TOKEN = re.compile(r"(?<![\w.])(\d{1,2})\.(\d{1,4})(?![\w.]|\.\d)")
MIN_SUPPORT = 2  # a sequence needs two pages that agree; a lone token proves nothing

type Key = tuple[int, int]  # (chapter part, number minus file page)


HEADER_LINES = 2  # a long running head wraps: the folio may sit on its second line


def header(text: str) -> str:
    """The running head of a page: its first lines."""
    return " ".join(text.lstrip("\n").split("\n")[:HEADER_LINES])


def tokens(line: str) -> list[tuple[int, int]]:
    """The folio-like tokens ("5.64") of one line, as (chapter part, number)."""
    return [(int(a), int(b)) for a, b in TOKEN.findall(line)]


def derive_folios(page_texts: Mapping[int, str]) -> dict[int, str | None]:
    """The printed folio of every page, or None where it cannot be derived.

    Each token of a page's first line votes for the sequence `(chapter part, number - page)`.
    A page takes the best-supported sequence among its own tokens; a tie, or a sequence backed
    by fewer than two pages, leaves the page without a folio.
    """
    found: dict[int, list[Key]] = {
        page: [(a, b - page) for a, b in tokens(header(text))] for page, text in page_texts.items()
    }
    support: dict[Key, int] = {}
    for keys in found.values():
        for key in set(keys):
            support[key] = support.get(key, 0) + 1
    out: dict[int, str | None] = {}
    for page, keys in found.items():
        ranked = sorted({k for k in keys if support[k] >= MIN_SUPPORT}, key=lambda k: -support[k])
        if not ranked or (len(ranked) > 1 and support[ranked[0]] == support[ranked[1]]):
            out[page] = None
        else:
            part, offset = ranked[0]
            out[page] = f"{part}.{page + offset}"
    return out


_cache: dict[int, tuple[tuple[int, int], dict[int, str | None]]] = {}
_lock = threading.Lock()


def document_folios(db: Session, document_ids: set[int]) -> dict[int, dict[int, str | None]]:
    """Folios per document and file page, cached until a document's page rows change.

    The cache key is the page count and total characters, which re-extraction changes.
    """
    if not document_ids:
        return {}
    fingerprints = {
        document_id: (count, chars)
        for document_id, count, chars in db.execute(
            select(
                DocumentPage.document_id,
                func.count(),
                func.coalesce(func.sum(DocumentPage.chars), 0),
            )
            .where(DocumentPage.document_id.in_(document_ids))
            .group_by(DocumentPage.document_id)
        )
    }
    out: dict[int, dict[int, str | None]] = {}
    stale: set[int] = set()
    with _lock:
        for document_id in document_ids:
            cached = _cache.get(document_id)
            if cached is not None and cached[0] == fingerprints.get(document_id):
                out[document_id] = cached[1]
            else:
                stale.add(document_id)
    if stale:
        lines: dict[int, dict[int, str]] = {d: {} for d in stale}
        for document_id, page_no, line in db.execute(
            select(
                DocumentPage.document_id,
                DocumentPage.page_no,
                func.left(func.ltrim(DocumentPage.text, "\n"), 240),
            ).where(DocumentPage.document_id.in_(stale))
        ):
            lines[document_id][page_no] = line
        with _lock:
            for document_id, pages in lines.items():
                folios = derive_folios(pages)
                out[document_id] = folios
                if document_id in fingerprints:
                    _cache[document_id] = (fingerprints[document_id], folios)
    return out


def clear_cache() -> None:
    with _lock:
        _cache.clear()
