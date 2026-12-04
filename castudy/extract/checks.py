"""Shared checks (contract 4).

A check returns `CheckResult(name, severity, ok, detail)`. An item publishes when none of
its blocking checks fail; warnings are stored and shown, never block (D3). Document-level
blocking failures make the document `attention`; its items still publish on their own
checks.
"""

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal

from castudy.extract.models import (
    CHILD_LABEL,
    MCQ_LETTERS,
    TOP_LEVEL_LABEL,
    CheckResult,
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
)
from castudy.extract.pages import OCR_MIN_SCORE, PageText

MIN_QUESTION_CHARS = 15
MIN_ANSWER_CHARS = 2  # an answer may legitimately be "Nil" or "₹ 5"
HYPHEN_BREAK = re.compile(r"[a-z]-\n[a-z]")
OPTION_LABEL_LINE = re.compile(r"^\s*\([a-dA-D]\)\s", re.M)
OPTIONS_HEADING_LINE = re.compile(r"^\s*Options?\s*:?\s*$", re.M | re.I)
ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv"]
ROMAN_UPPER = [r.upper() for r in ROMAN]

PagesBySlot = Mapping[str, Sequence[PageText]]


def _fail(name: str, detail: str, severity: str = "blocking") -> CheckResult:
    return CheckResult(name=name, severity=severity, ok=False, detail=detail)  # type: ignore[arg-type]


def _ok(name: str, severity: str = "blocking") -> CheckResult:
    return CheckResult(name=name, severity=severity, ok=True)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- item level


def item_checks(
    item: ExtractedItem, result: ExtractionResult, unit: ExtractionUnit, pages: PagesBySlot
) -> list[CheckResult]:
    """Checks for one item (not its children; each child is checked on its own)."""
    found: list[CheckResult] = []
    leaf = not item.children

    if len(item.question_text.strip()) < MIN_QUESTION_CHARS:
        found.append(_fail("text", f"question text shorter than {MIN_QUESTION_CHARS} chars"))
    else:
        found.append(_ok("text"))

    found += page_checks(item, unit)

    if item.kind == "mcq":
        options = item.mcq_options or ()
        if len(options) != 4 or any(not option.strip() for option in options):
            found.append(_fail("mcq", f"expected 4 non-empty options, got {len(options)}"))
        elif any(_holds_options(option) for option in options):
            found.append(_fail("mcq", "an option holds another option list"))
        elif item.mcq_key is None and result.expects_answers:
            found.append(_fail("mcq", "no key although the unit has an answer source"))
        elif item.mcq_key is not None and item.mcq_key not in MCQ_LETTERS[: len(options)]:
            found.append(_fail("mcq", f"key {item.mcq_key} is not an option"))
        else:
            found.append(_ok("mcq"))

    if result.expects_answers and leaf and item.kind in ("question", "illustration"):
        answer = (item.answer_text or "").strip()
        if len(answer) < MIN_ANSWER_CHARS:
            found.append(_fail("pairing", "no answer although the unit has an answer source"))
        else:
            found.append(_ok("pairing"))

    if result.marks_required and leaf and item.kind in ("question", "mcq") and item.marks is None:
        found.append(_fail("marks", "marks not found"))

    found += text_warnings(item, pages)
    found += [_fail("extractor", warning, "warning") for warning in item.warnings]
    found += [_fail("extractor", problem) for problem in item.problems]
    return found


def _holds_options(option: str) -> bool:
    """An option whose own lines start a further (a)-(d) list ("Options:" / "(a) ..." x2).

    One wrapped line such as "(a) and (b) above" is ordinary text."""
    rest = option.split("\n", 1)[1] if "\n" in option else ""
    return bool(OPTIONS_HEADING_LINE.search(rest)) or len(OPTION_LABEL_LINE.findall(rest)) >= 2


def page_checks(item: ExtractedItem, unit: ExtractionUnit) -> list[CheckResult]:
    spans = [item.question] + ([item.answer] if item.answer else [])
    for span in spans:
        try:
            doc = unit.doc(span.doc)
        except KeyError:
            return [_fail("pages", f"span points at missing {span.doc} document")]
        if span.end > doc.page_count:
            return [_fail("pages", f"{span.doc} pages {span.start}-{span.end} > {doc.page_count}")]
    for block in item.blocks:
        try:
            doc = unit.doc(block.doc)
        except KeyError:
            return [_fail("pages", f"block points at missing {block.doc} document")]
        if block.page_no > doc.page_count:
            return [_fail("pages", f"block page {block.page_no} > {doc.page_count}")]
    return [_ok("pages")]


def text_warnings(item: ExtractedItem, pages: PagesBySlot) -> list[CheckResult]:
    found: list[CheckResult] = []
    spans = [item.question] + ([item.answer] if item.answer else [])
    span_pages = [
        page
        for span in spans
        for page in pages.get(span.doc, ())
        if span.start <= page.page_no <= span.end
    ]
    low = [
        f"{page.page_no}:{page.ocr_confidence}"
        for page in span_pages
        if page.source == "ocr" and (page.ocr_confidence or 0.0) < OCR_MIN_SCORE
    ]
    if low:
        found.append(_fail("ocr_quality", f"OCR score < {OCR_MIN_SCORE} on {low}", "warning"))
    if any(page.has_table for page in span_pages):
        found.append(_fail("has_table", "a table on the item's pages; see the page", "warning"))
    for name, text in (("question", item.question_text), ("answer", item.answer_text or "")):
        if HYPHEN_BREAK.search(text):
            found.append(_fail("hyphenation", f"line-break hyphen in {name} text", "warning"))
    return found


# ---------------------------------------------------------------------- document level


def unit_checks(result: ExtractionResult, unit: ExtractionUnit) -> list[CheckResult]:
    found = [numbering_check(result)]
    if result.max_marks is not None:
        found.append(marks_total_check(result))
    if result.orphan_answers:
        found.append(_fail("pairing", f"answers with no question: {list(result.orphan_answers)}"))
    if not result.items:
        found.append(_fail("empty", "no items found in a question-bearing document"))
    return found + list(result.checks)


def _readings(label: str) -> dict[str, int]:
    """Possible ordinal readings of a label, by reading ("n", "letter", "roman")."""
    inner = label.strip("()").split()[-1]
    if label.startswith(("Q", "MCQ ", "ILL ", "EX ", "TYK ")) and inner.lstrip("Q").isdigit():
        return {"n": int(inner.lstrip("Q"))}
    if label.startswith("CS "):
        if inner.isdigit():
            return {"n": int(inner)}
        return {"roman": ROMAN_UPPER.index(inner) + 1} if inner in ROMAN_UPPER else {}
    found: dict[str, int] = {}
    if inner.isdigit():
        found["n"] = int(inner)
    if len(inner) == 1 and inner.isalpha():
        found["letter"] = ord(inner.lower()) - ord("a") + 1
    if inner.lower() in ROMAN:
        found["roman"] = ROMAN.index(inner.lower()) + 1
    return found


def _group_key(label: str) -> str:
    return "paren" if label.startswith("(") else label.split()[0].rstrip("0123456789")


def _sequence_gap(labels: Sequence[str]) -> str | None:
    """None when some single reading of all labels runs without gaps or repeats."""
    readings = [_readings(label) for label in labels]
    if len(labels) < 2 or any(not r for r in readings):
        return None  # suffixed labels (ILL 3A) are not sequence-checked
    for kind in ("n", "letter", "roman"):
        if not all(kind in r for r in readings):
            continue
        values = [r[kind] for r in readings]
        if all(b == a + 1 for a, b in zip(values, values[1:], strict=False)):
            return None
    return " ".join(labels[:12])


def numbering_check(result: ExtractionResult) -> CheckResult:
    """Labels have the agreed format and run without gaps per sibling list and family.

    MCQ numbers run across the whole document (they continue through case scenarios).
    """
    problems: list[str] = []
    for item in result.items:
        if not TOP_LEVEL_LABEL.match(item.number):
            problems.append(f"bad top-level label {item.number!r}")
    for path, item in result.walk():
        for child in item.children:
            if not CHILD_LABEL.match(child.number):
                problems.append(f"bad child label {'/'.join(path)}/{child.number}")

    def check_siblings(where: str, siblings: Sequence[ExtractedItem]) -> None:
        groups: dict[str, list[str]] = {}
        for sibling in siblings:
            if sibling.kind != "mcq" and " alt" not in sibling.number:
                groups.setdefault(_group_key(sibling.number), []).append(sibling.number)
        for labels in groups.values():
            gap = _sequence_gap(labels)
            if gap:
                problems.append(f"gap in {where}: {gap}")

    check_siblings("top level", result.items)
    for path, item in result.walk():
        check_siblings("/".join(path), item.children)

    # MCQ numbers either run through the whole document (MTP, RTP, SA: they continue across
    # case scenarios) or restart within each parent (booklets, IBS digests).
    def mcq_labels(items: Sequence[ExtractedItem]) -> list[str]:
        return [i.number for i in items if i.kind == "mcq" and " alt" not in i.number]

    if _sequence_gap(mcq_labels([item for _, item in result.walk()])):
        per_parent = [mcq_labels(result.items)] + [
            mcq_labels(item.children) for _, item in result.walk()
        ]
        gaps = [gap for labels in per_parent if (gap := _sequence_gap(labels))]
        if gaps:
            problems.append(f"gap in MCQ numbering: {gaps[0]}")
    if problems:
        return _fail("numbering", "; ".join(problems[:10]))
    return _ok("numbering")


def item_marks(item: ExtractedItem) -> Decimal:
    """Attemptable marks: leaves count once, OR alternatives count their best option."""
    if not item.children:
        return item.marks or Decimal(0)
    in_choice = {number for group in item.choices for number in group.numbers}
    groups: dict[str, list[Decimal]] = {}
    for child in item.children:
        if child.number not in in_choice:
            groups.setdefault(child.or_group or f"#{child.number}", []).append(item_marks(child))
    total = sum((max(values) for values in groups.values()), Decimal(0))
    marks = {child.number: item_marks(child) for child in item.children}
    for group in item.choices:
        best = sorted((marks[number] for number in group.numbers), reverse=True)
        total += sum(best[: group.pick], Decimal(0))
    # A parent may declare its own total (e.g. "(14 Marks)" after all parts).
    return total if total else item.marks or Decimal(0)


def attemptable_total(result: ExtractionResult) -> Decimal:
    marks = {item.number: item_marks(item) for item in result.items}
    in_choice = {number for group in result.choices for number in group.numbers}
    alternatives: dict[str, list[Decimal]] = {}
    total = Decimal(0)
    for item in result.items:
        if item.number in in_choice:
            continue
        if item.or_group:
            alternatives.setdefault(item.or_group, []).append(marks[item.number])
        else:
            total += marks[item.number]
    total += sum((max(values) for values in alternatives.values()), Decimal(0))
    for group in result.choices:
        best = sorted((marks.get(number, Decimal(0)) for number in group.numbers), reverse=True)
        total += sum(best[: group.pick], Decimal(0))
    return total


def marks_total_check(result: ExtractionResult) -> CheckResult:
    total = attemptable_total(result)
    if total != result.max_marks:
        return _fail("marks_total", f"attemptable marks {total} != declared {result.max_marks}")
    return _ok("marks_total")


# ------------------------------------------------------------------------------ verdict


def blocking_failures(results: Sequence[CheckResult]) -> list[CheckResult]:
    return [r for r in results if not r.ok and r.severity == "blocking"]


def checks_json(results: Sequence[CheckResult]) -> dict[str, list[dict[str, str]]]:
    """What `item.checks` stores: failed blocking checks and warnings."""
    return {
        "failed": [
            {"name": r.name, "detail": r.detail}
            for r in results
            if not r.ok and r.severity == "blocking"
        ],
        "warnings": [
            {"name": r.name, "detail": r.detail}
            for r in results
            if not r.ok and r.severity == "warning"
        ],
    }
