"""Families owned by L0: documents that yield no items, and the group-file duplicate rule."""

import re
from collections.abc import Callable, Mapping, Sequence

from castudy.extract.models import ExtractionResult, ExtractionUnit
from castudy.extract.pages import PageText

VERSION = "3"
DUPLICATE_MIN_COVERAGE = 0.90  # S4: every per-paper file was 0.91-1.00 contained
NO_CONTENT_MAX_SHARED = 0.25  # share of the group file's text found in any paper

Pages = Mapping[str, Sequence[PageText]]


def _excluded(unit: ExtractionUnit, name: str, note: str) -> ExtractionResult:
    return ExtractionResult(
        unit_key=unit.key, extractor=name, version=VERSION, outcome="excluded", note=note
    )


def page_text(unit: ExtractionUnit, _pages: Pages) -> ExtractionResult:
    return _excluded(unit, "page_text", unit.reason or "page text only")


def deferred(unit: ExtractionUnit, _pages: Pages) -> ExtractionResult:
    return _excluded(unit, "deferred", unit.reason or "excluded: deferred")


def unpaired(unit: ExtractionUnit, _pages: Pages) -> ExtractionResult:
    return ExtractionResult(
        unit_key=unit.key,
        extractor="unpaired",
        version=VERSION,
        outcome="attention",
        note=unit.reason or "no pairing found",
    )


def shingles(pages: Sequence[PageText], n: int = 8) -> set[str]:
    words = re.findall(r"[a-z]+", "\n".join(page.text for page in pages).lower())
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def group_compilation(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    """S4: a group-wise file that contains every per-paper file is a duplicate.

    A group file whose own text is mostly absent from the per-paper files is front matter
    or examiner's comments (page text only; comments may quote a few case facts). Anything
    in between needs a person.
    """
    group = shingles(pages["primary"])
    coverage = {}
    union: set[str] = set()
    for i, doc in enumerate(unit.related):
        own = shingles(pages[f"related:{i}"])
        union |= own
        coverage[f"P{doc.paper}"] = round(len(own & group) / max(1, len(own)), 3)
    shared = round(len(group & union) / max(1, len(group)), 3)
    detail = ", ".join(f"{k} {v}" for k, v in sorted(coverage.items()))
    detail += f"; group text in papers {shared}"
    if len(coverage) == 3 and min(coverage.values()) >= DUPLICATE_MIN_COVERAGE:
        return _excluded(unit, "group_compilation", f"duplicate of per-paper files ({detail})")
    if shared >= DUPLICATE_MIN_COVERAGE:
        # e.g. May 2025 G-II examiner's comments, also appended to the P6 SA.
        return _excluded(
            unit, "group_compilation", f"text contained in the per-paper files ({detail})"
        )
    if shared <= NO_CONTENT_MAX_SHARED:
        return _excluded(
            unit,
            "group_compilation",
            "no per-paper content (front matter or examiner's comments): "
            f"page text only ({detail})",
        )
    return ExtractionResult(
        unit_key=unit.key,
        extractor="group_compilation",
        version=VERSION,
        outcome="attention",
        note=f"group file only partly matches per-paper files ({detail})",
    )


def missing_extractor(module: str) -> Callable[[ExtractionUnit, Pages], ExtractionResult]:
    def extract(unit: ExtractionUnit, _pages: Pages) -> ExtractionResult:
        return ExtractionResult(
            unit_key=unit.key,
            extractor=f"missing:{module}",
            version="0",
            outcome="failed",
            note=f"failed: no extractor for family {unit.family} yet",
        )

    return extract


EXTRACTORS: dict[str, tuple[str, Callable[[ExtractionUnit, Pages], ExtractionResult]]] = {
    "page_text": ("page_text", page_text),
    "deferred": ("deferred", deferred),
    "unpaired": ("unpaired", unpaired),
    "group_compilation": ("group_compilation", group_compilation),
}
