"""Page layer: every document page as normalised text plus positioned lines.

Ported from v1 `caf_l2.blocks` (normalisation, header/footer detection, OCR cache) with
the B2 spike fixes: OCR text is never re-sorted (S2: sorting reverses word order on
`/Rotate 180` pages), the backtick glyph becomes ₹, and OCR quality is the vocabulary
score (share of OCR words found in the corpus's native-text vocabulary).
"""

import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, Protocol

import pymupdf

PageSource = Literal["native", "ocr"]

# Bump when page text or flags can change: every unit's signature includes it, so the
# next `caf2 extract` re-reads all pages and refreshes `document_page`.
PAGE_LAYER_VERSION = "4"

NATIVE_MIN_CHARS = 50  # below this a page counts as having no text layer
OCR_DPI = 300
OCR_MIN_SCORE = 0.80  # vocabulary score below this is a warning (S2)
VOCAB_WORD = re.compile(r"[a-z]{3,}")

LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
RUPEE_CODEPOINTS = {"": "₹", "₨": "₹"}
PAGE_NUMBER = re.compile(
    r"^\s*(?:page\s*)?[-–—]?\s*\(?\d{1,4}\)?(?:\s*(?:of|/)\s*\d{1,4})?\s*[-–—]?\s*$", re.I
)
# Lines that look like headers but are content; never treated as furniture.
PROTECTED = re.compile(r"^\s*(?:question\s*(?:no\.?)?\s*\d+|case\s+scenario\b|\([a-hA-H]\))", re.I)


@dataclass(frozen=True, slots=True)
class Line:
    page_no: int
    bbox: tuple[float, float, float, float]
    text: str
    size: float = 10.0
    bold: bool = False
    furniture: bool = False  # running header/footer or page number


@dataclass(frozen=True, slots=True)
class PageText:
    page_no: int
    source: PageSource
    lines: tuple[Line, ...]
    width: float = 595.0
    height: float = 842.0
    ocr_confidence: float | None = None  # vocabulary score, OCR pages only
    has_table: bool = False

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def chars(self) -> int:
        return len(self.text.strip())

    @property
    def body(self) -> tuple[Line, ...]:
        return tuple(line for line in self.lines if not line.furniture)


def normalise_text(text: str) -> str:
    """NFKC, ligatures, ₹ code points, collapsed spaces."""
    for old, new in RUPEE_CODEPOINTS.items():
        text = text.replace(old, new)
    text = unicodedata.normalize("NFKC", text)
    for old, new in LIGATURES.items():
        text = text.replace(old, new)
    return re.sub(r"[ \t ]+", " ", text).strip()


def span_text(span: dict[str, Any]) -> str:
    """A span's text with the ₹ glyph restored.

    ICAI files draw ₹ as a backtick, mostly in a font named `Rupee`, sometimes as a
    standalone backtick span in another font (S1).
    """
    text = str(span.get("text", ""))
    if "`" in text and ("rupee" in str(span.get("font", "")).lower() or text.strip() == "`"):
        return text.replace("`", "₹")
    return text


# ---------------------------------------------------------------------------- OCR engine


class OcrEngine(Protocol):
    """Swappable OCR engine (B2 ships Tesseract only)."""

    name: str

    def page_lines(self, page: pymupdf.Page) -> list[dict[str, Any]]:
        """Raw text lines in reading order: dicts with `bbox`, `text`, `size`."""
        ...


class TesseractEngine:
    """Tesseract through PyMuPDF's OCR text page, 300 dpi, unsorted output."""

    def __init__(self, language: str = "eng", dpi: int = OCR_DPI) -> None:
        self.language = language
        self.dpi = dpi
        self.name = f"tesseract/{language}/{dpi}/pymupdf-{pymupdf.VersionBind}"
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")

    def page_lines(self, page: pymupdf.Page) -> list[dict[str, Any]]:
        with _quiet_stderr():
            textpage = page.get_textpage_ocr(language=self.language, dpi=self.dpi, full=True)  # type: ignore[no-untyped-call]
        data = page.get_text(  # type: ignore[no-untyped-call]
            "dict", textpage=textpage, flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        )
        found = []
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                text = "".join(str(s.get("text", "")) for s in spans)
                if text.strip():
                    size = max((float(s.get("size", 10.0)) for s in spans), default=10.0)
                    found.append({"bbox": list(line["bbox"]), "text": text, "size": size})
        return found


class _quiet_stderr:
    """Silence Tesseract's C-level stderr noise ("Image too small to scale!!")."""

    def __enter__(self) -> None:
        self._saved = os.dup(2)
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 2)
        os.close(devnull)

    def __exit__(self, *_exc: object) -> None:
        os.dup2(self._saved, 2)
        os.close(self._saved)


def _ocr_cached(
    page: pymupdf.Page, sha256: str, engine: OcrEngine, cache_dir: Path | None
) -> list[dict[str, Any]]:
    path = cache_dir / sha256 / f"{page.number + 1}.json" if cache_dir else None
    if path and path.exists():
        cached = json.loads(path.read_text())
        if cached.get("engine") == engine.name:
            return list(cached["lines"])
    lines = engine.page_lines(page)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"engine": engine.name, "lines": lines}))
        tmp.replace(path)
    return lines


# --------------------------------------------------------------------------- native text


def _native_lines(page: pymupdf.Page) -> list[Line]:
    """Sorted native lines, with lines sharing a baseline merged into one row.

    Merging keeps table rows and two-column key tables ("1. (B)   13. (C)") on one line,
    as PyMuPDF's sorted plain text does (S3).
    """
    page_no = page.number + 1
    raw: list[Line] = []
    for block in page.get_text("dict", sort=True).get("blocks", []):  # type: ignore[no-untyped-call]
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(span_text(s) for s in spans)
            if not text.strip():
                continue
            raw.append(
                Line(
                    page_no=page_no,
                    bbox=tuple(float(v) for v in line["bbox"]),  # type: ignore[arg-type]
                    text=text,
                    size=max(float(s.get("size", 10.0)) for s in spans),
                    bold=any(
                        int(s.get("flags", 0)) & 16 or "bold" in str(s.get("font", "")).lower()
                        for s in spans
                    ),
                )
            )
    return merge_rows(raw)


def merge_rows(lines: Sequence[Line]) -> list[Line]:
    """Merge lines whose vertical extents mostly overlap into rows ordered left to right."""
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda ln: ((ln.bbox[1] + ln.bbox[3]) / 2, ln.bbox[0])):
        if rows:
            last = rows[-1]
            top = min(ln.bbox[1] for ln in last)
            bottom = max(ln.bbox[3] for ln in last)
            overlap = min(bottom, line.bbox[3]) - max(top, line.bbox[1])
            height = min(bottom - top, line.bbox[3] - line.bbox[1]) or 1.0
            if overlap / height > 0.6:
                last.append(line)
                continue
        rows.append([line])
    merged = []
    for row in rows:
        row.sort(key=lambda ln: ln.bbox[0])
        parts = [row[0].text.strip()]
        for prev, cur in zip(row, row[1:], strict=False):
            gap = cur.bbox[0] - prev.bbox[2]
            parts.append(("   " if gap > 12 else " ") + cur.text.strip())
        merged.append(
            Line(
                page_no=row[0].page_no,
                bbox=(
                    min(ln.bbox[0] for ln in row),
                    min(ln.bbox[1] for ln in row),
                    max(ln.bbox[2] for ln in row),
                    max(ln.bbox[3] for ln in row),
                ),
                text=normalise_text("".join(parts)) if len(row) == 1 else _norm_keep_gaps(parts),
                size=max(ln.size for ln in row),
                bold=all(ln.bold for ln in row),
            )
        )
    return [line for line in merged if line.text]


def _norm_keep_gaps(parts: list[str]) -> str:
    # Keep the wide gaps between table cells as three spaces; collapse everything else.
    cells = [normalise_text(part) for part in "".join(parts).split("   ")]
    return "   ".join(cell for cell in cells if cell)


def _table_rows(lines: Sequence[Line]) -> int:
    """Rows with at least three cells; bullets and list numerals give only two."""
    return sum(1 for line in lines if line.text.count("   ") >= 2)


# ---------------------------------------------------------------------------- documents


def read_document(
    path: Path,
    sha256: str,
    *,
    ocr: OcrEngine | None = None,
    cache_dir: Path | None = None,
    vocabulary: frozenset[str] | None = None,
) -> list[PageText]:
    """Read every page: native text, or OCR when the page has no text layer but images."""
    pages: list[PageText] = []
    with pymupdf.open(path) as doc:  # type: ignore[no-untyped-call]
        for page in doc:
            lines = _native_lines(page)
            source: PageSource = "native"
            native_chars = sum(len(line.text) for line in lines)
            if native_chars < NATIVE_MIN_CHARS and ocr is not None and page.get_images():
                raw = _ocr_cached(page, sha256, ocr, cache_dir)
                ocr_lines = [
                    Line(
                        page_no=page.number + 1,
                        bbox=tuple(float(v) for v in r["bbox"]),  # type: ignore[arg-type]
                        text=normalise_text(str(r["text"])),
                        size=float(r.get("size", 10.0)),
                    )
                    for r in raw
                ]
                ocr_lines = [line for line in ocr_lines if line.text]
                if sum(len(line.text) for line in ocr_lines) > native_chars:
                    lines, source = ocr_lines, "ocr"
            pages.append(
                PageText(
                    page_no=page.number + 1,
                    source=source,
                    lines=tuple(lines),
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                )
            )
    pages = [
        replace(page, has_table=page.source == "native" and _table_rows(page.body) >= 3)
        for page in mark_furniture(pages)
    ]
    if vocabulary is not None:
        pages = score_pages(pages, vocabulary)
    return pages


def mark_furniture(pages: Sequence[PageText]) -> list[PageText]:
    """Flag running headers/footers (top/bottom 15%, repeated on ≥ a third of the pages,
    digits ignored; odd/even pages alternate), bare page numbers in the top/bottom 10%, and
    bare numbers on a page's first or last line that follow the page numbering."""
    if len(pages) <= 1:
        return list(pages)

    def key(line: Line) -> str:
        return re.sub(r"\d+", "#", line.text.lower())

    def zone(line: Line, page: PageText, share: float) -> bool:
        middle = (line.bbox[1] + line.bbox[3]) / 2
        return middle <= share * page.height or middle >= (1 - share) * page.height

    def repeated_in(share: float) -> set[str]:
        seen: dict[str, set[int]] = {}
        for page in pages:
            for line in page.lines:
                if not PROTECTED.search(line.text) and zone(line, page, share):
                    seen.setdefault(key(line), set()).add(page.page_no)
        return {k for k, nums in seen.items() if len(nums) >= max(2, len(pages) // 3)}

    repeated = repeated_in(0.15)
    # A header wrapped onto a second line can sit just past 15% (B2 audit: "PROFESSIONAL
    # ETHICS" at 15.2%); it is furniture when it continues a flagged header/footer block.
    repeated_wide = repeated_in(0.20)

    # Page numbers printed inside the body area (e.g. MTP footers at ~84% of the height):
    # a bare number on a page's lowest or highest line that equals the page number plus
    # the document's usual offset (B2 audit).
    def edge_number(page: PageText, line: Line) -> int | None:
        if not page.lines or line not in (page.lines[0], page.lines[-1]):
            return None
        text = line.text.strip()
        return int(text) - page.page_no if text.isdigit() and len(text) <= 4 else None

    offsets = Counter(
        offset
        for page in pages
        for line in page.lines[:1] + page.lines[-1:]
        if (offset := edge_number(page, line)) is not None
    )
    usual = offsets.most_common(1)[0] if offsets else None
    page_offset = usual[0] if usual and usual[1] >= max(3, len(pages) // 3) else None
    marked = []
    for page in pages:
        lines = []
        for line in page.lines:
            furniture = not PROTECTED.search(line.text) and (
                (zone(line, page, 0.15) and key(line) in repeated)
                or (zone(line, page, 0.10) and bool(PAGE_NUMBER.match(line.text)))
                or (page_offset is not None and edge_number(page, line) == page_offset)
            )
            lines.append(replace(line, furniture=furniture) if furniture else line)
        for order in (range(len(lines)), range(len(lines) - 1, -1, -1)):
            previous_furniture = False
            for i in order:
                line = lines[i]
                if line.furniture:
                    previous_furniture = True
                    continue
                if (
                    previous_furniture
                    and zone(line, page, 0.20)
                    and key(line) in repeated_wide
                    and not PROTECTED.search(line.text)
                ):
                    lines[i] = replace(line, furniture=True)
                    continue
                break
        marked.append(replace(page, lines=tuple(lines)))
    return marked


# --------------------------------------------------------------------------- vocabulary


def vocabulary_words(text: str) -> Iterable[str]:
    return VOCAB_WORD.findall(text.lower())


def build_vocabulary(counts: Counter[str], min_count: int = 2) -> frozenset[str]:
    return frozenset(word for word, count in counts.items() if count >= min_count)


def vocabulary_score(text: str, vocabulary: frozenset[str]) -> float | None:
    """Share of words (≥ 3 letters) found in the vocabulary; None when too few words."""
    words = re.findall(r"[A-Za-z]{3,}", text)
    if len(words) < 10:
        return None
    return round(sum(word.lower() in vocabulary for word in words) / len(words), 3)


def score_pages(pages: Sequence[PageText], vocabulary: frozenset[str]) -> list[PageText]:
    return [
        replace(page, ocr_confidence=vocabulary_score(page.text, vocabulary))
        if page.source == "ocr"
        else page
        for page in pages
    ]


def load_vocabulary(path: Path) -> frozenset[str]:
    return frozenset(path.read_text().split())


def save_vocabulary(path: Path, vocabulary: frozenset[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sorted(vocabulary)) + "\n")
