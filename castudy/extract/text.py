"""Small text helpers shared by the family extractors (pure)."""

import re
from collections.abc import Sequence
from decimal import Decimal

from castudy.extract.models import BlockRef, DocSlot, PageSpan
from castudy.extract.pages import Line, PageText

# "(2 Marks)", "(1 Mark)", "(14 Marks)." at the end of a line; also "2 Marks" alone.
MARKS_AT_END = re.compile(r"\(\s*(\d{1,2}(?:\.\d+)?)\s*Marks?\s*\)\s*\.?\s*$", re.I)
# MCQ option label at line start: "(A) text", "(a) text", "A. text" is not used by ICAI.
OPTION = re.compile(r"^\(([A-Da-d])\)\s+")
OPTION_LETTERS = "ABCD"
# An "Options" / "Options:" heading printed between an MCQ stem and its options (B2 audit).
OPTION_HEADING = re.compile(r"\n[ \t]*options?[ \t]*:?[ \t]*$", re.I)


def body_lines(pages: Sequence[PageText], start: int = 1, end: int | None = None) -> list[Line]:
    """Non-furniture lines of pages start..end (1-based, inclusive), in reading order."""
    return [
        line
        for page in pages
        if page.page_no >= start and (end is None or page.page_no <= end)
        for line in page.body
    ]


def split_marks(text: str) -> tuple[str, Decimal | None]:
    """Remove a trailing marks note; return (text, marks)."""
    match = MARKS_AT_END.search(text)
    if not match:
        return text, None
    return text[: match.start()].rstrip(), Decimal(match.group(1))


def join_lines(lines: Sequence[Line]) -> str:
    """Line texts joined by newlines, with table-cell gaps kept."""
    return "\n".join(line.text for line in lines).strip()


def span_of(lines: Sequence[Line], doc: DocSlot = "primary") -> PageSpan:
    if not lines:
        raise ValueError("cannot take the page span of no lines")
    return PageSpan(doc=doc, start=lines[0].page_no, end=lines[-1].page_no)


def blocks_of(lines: Sequence[Line], doc: DocSlot = "primary") -> tuple[BlockRef, ...]:
    """One bounding box per page covering the given lines (for highlighting)."""
    boxes: dict[int, list[float]] = {}
    for line in lines:
        box = boxes.setdefault(line.page_no, list(line.bbox))
        box[0], box[1] = min(box[0], line.bbox[0]), min(box[1], line.bbox[1])
        box[2], box[3] = max(box[2], line.bbox[2]), max(box[3], line.bbox[3])
    return tuple(
        BlockRef(doc=doc, page_no=page, bbox=(b[0], b[1], b[2], b[3]))
        for page, b in sorted(boxes.items())
    )


def option_letter(text: str) -> str | None:
    match = OPTION.match(text)
    return match.group(1).upper() if match else None


def drop_option_heading(stem: str) -> str:
    """An MCQ stem without a trailing "Options" heading line."""
    return OPTION_HEADING.sub("", stem).rstrip()
