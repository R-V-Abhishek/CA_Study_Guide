"""Section-wise weightage (lane B): the committed table, page-proportional chapter shares."""

import re
from collections import Counter
from collections.abc import Mapping

from castudy.concepts.models import ConceptNode, ConceptTree, SourceFile, Weightage
from castudy.concepts.weightage_map import P5_PART_MARKS, WEIGHTAGE_MAP

_DASHES = re.compile(r"[‐-―−]")


def normalise_document(document: SourceFile) -> str:
    text = _DASHES.sub("-", " ".join(document.pages))
    return re.sub(r"\s+", " ", text)


def _range_pattern(low: float, high: float) -> re.Pattern[str]:
    return re.compile(rf"(?<![\d.]){low:g}\s*%?\s*-\s*{high:g}\s*%")


def check_document(document: SourceFile) -> list[str]:
    """Problems: table ranges (counted per range) and P5 part marks missing from the text."""
    text = normalise_document(document)
    needed: Counter[tuple[float, float]] = Counter()
    for sections in WEIGHTAGE_MAP.values():
        for section in sections.values():
            needed[section.low, section.high] += 1
    problems = []
    for (low, high), count in sorted(needed.items()):
        found = len(_range_pattern(low, high).findall(text))
        if found < count:
            problems.append(f"range {low:g}%-{high:g}% used {count}x in the table, found {found}x")
    for label, marks in P5_PART_MARKS:
        if not re.search(rf"{re.escape(label)}\s*\(\s*{marks}\s*MARKS\s*\)", text, re.I):
            problems.append(f"P5 part marks not found: {label} ({marks} MARKS)")
    return problems


def _pages(chapter: ConceptNode) -> int:
    """The chapter's span; a chapter split into unit files sums its units; otherwise 1."""

    def span(node: ConceptNode) -> int | None:
        if node.page_start is None or node.page_end is None:
            return None
        return node.page_end - node.page_start + 1

    own = span(chapter)
    if own is not None:
        return own
    units = [s for u in chapter.children if u.kind == "unit" and (s := span(u)) is not None]
    return sum(units) if units else 1


def _cents(shares: dict[str, float]) -> dict[str, float]:
    """Round to 2 decimals so the total is exactly 100.00 (largest remainder, ties by path)."""
    exact = {path: share * 100 for path, share in shares.items()}
    cents = {path: int(value) for path, value in exact.items()}
    missing = round(10000 - sum(cents.values()))
    order = sorted(exact, key=lambda p: (-(exact[p] - cents[p]), p))
    for path in order[:missing]:
        cents[path] += 1
    return {path: value / 100 for path, value in cents.items()}


def weightages(
    trees: Mapping[int, ConceptTree], document: SourceFile | None
) -> tuple[list[Weightage], list[str]]:
    """Chapter weightages from the committed section table (S5) and the problems found.

    Every chapter of P1-P5 is in exactly one section. `share` splits the paper's normalised
    section midpoints by chapter page count, so the shares of a paper sum to 100. When the
    "Final" section-weightage document is given, every range in the table must appear in its
    normalised text; a range that does not is a problem, as is a chapter in no section.
    """
    problems = check_document(document) if document is not None else []
    found: list[Weightage] = []
    for paper, sections in sorted(WEIGHTAGE_MAP.items()):
        tree = trees.get(paper)
        if tree is None:
            problems.append(f"P{paper}: no concept tree")
            continue
        chapters = {node.path: node for node in tree.chapters()}
        table = Counter(path for s in sections.values() for path in s.chapters)
        problems += [f"{p}: chapter is in {n} sections" for p, n in sorted(table.items()) if n > 1]
        problems += [
            f"{p}: chapter in no weightage section" for p in sorted(chapters.keys() - table.keys())
        ]
        problems += [
            f"{p}: weightage table chapter not in the tree"
            for p in sorted(table.keys() - chapters.keys())
        ]

        present = {sid: [p for p in s.chapters if p in chapters] for sid, s in sections.items()}
        mids = {sid: (s.low + s.high) / 2 * s.scale for sid, s in sections.items() if present[sid]}
        total = sum(mids.values())
        if total <= 0:
            problems.append(f"P{paper}: section midpoints sum to 0")
            continue
        shares: dict[str, float] = {}
        for sid, paths in present.items():
            if sid not in mids:
                continue
            pages = {p: _pages(chapters[p]) for p in paths}
            section_total = sum(pages.values())
            for p in paths:
                shares[p] = mids[sid] / total * 100 * pages[p] / section_total
        rounded = _cents(shares)
        for sid, paths in present.items():
            section = sections[sid]
            for p in paths:
                found.append(
                    Weightage(
                        path=p,
                        section=sid,
                        low=round(section.low * section.scale, 2),
                        high=round(section.high * section.scale, 2),
                        share=rounded[p],
                    )
                )
    return sorted(found, key=lambda w: w.path), problems
