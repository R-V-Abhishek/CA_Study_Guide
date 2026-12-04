"""Synthetic pages for extractor tests.

The repo is public, so tests never use ICAI text: lanes write made-up questions that
mimic a layout, and these helpers turn them into `PageText` exactly as `read_document`
would (one `Line` per text line, top to bottom).
"""

from castudy.extract.models import DocRef
from castudy.extract.pages import Line, PageText, mark_furniture

LINE_HEIGHT = 14.0
TOP = 60.0


def _cells(raw: str) -> str:
    """Collapse spaces inside cells; keep 3-space gaps between cells (as merged rows do)."""
    return "   ".join(" ".join(cell.split()) for cell in raw.strip().split("   ") if cell.strip())


def page(
    page_no: int,
    text: str,
    *,
    bold: frozenset[int] = frozenset(),
    source: str = "native",
    ocr_confidence: float | None = None,
) -> PageText:
    """A page from text; `bold` holds the 0-based line numbers to mark bold."""
    lines = []
    for i, raw in enumerate(text.strip("\n").split("\n")):
        if not raw.strip():
            continue
        indent = (len(raw) - len(raw.lstrip())) * 5.0
        y = TOP + i * LINE_HEIGHT
        lines.append(
            Line(
                page_no=page_no,
                bbox=(50.0 + indent, y, 545.0, y + LINE_HEIGHT - 2),
                text=_cells(raw),
                bold=i in bold,
            )
        )
    return PageText(
        page_no=page_no,
        source="ocr" if source == "ocr" else "native",
        lines=tuple(lines),
        ocr_confidence=ocr_confidence,
    )


def pages(*texts: str) -> list[PageText]:
    """Pages 1..n from texts, with running headers/footers marked as in real reads."""
    return mark_furniture([page(i, text) for i, text in enumerate(texts, start=1)])


def docref(
    document_id: int = 1,
    *,
    category: str = "rtp",
    role: str | None = "combined",
    paper: int | None = 4,
    group_no: int | None = None,
    attempt: str | None = "2026-11",
    edition: str | None = None,
    part: str | None = None,
    page_count: int = 10,
    title: str = "synthetic",
) -> DocRef:
    return DocRef(
        document_id=document_id,
        sha256=f"{document_id:064x}",
        category=category,
        role=role,
        paper=paper,
        group_no=group_no,
        attempt=attempt,
        edition=edition,
        part=part,
        title=title,
        page_count=page_count,
    )
