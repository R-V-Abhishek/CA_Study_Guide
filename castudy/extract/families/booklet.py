"""Booklet-like families: case-scenario booklets, the IBS case study digests and the
model test paper compilations (lane D).

Case-scenario booklet (P1-P5): front matter, a contents page ("CASE SCENARIO 1 .....",
never an item), then per "CASE SCENARIO n": facts, "MULTIPLE CHOICE QUESTIONS" numbered
from 1 with options "(a)".."(d)", and "ANSWERS TO MULTIPLE CHOICE QUESTIONS" with rows
"1. Option (c) text" followed by "Reason" paragraphs. A shared "Reasoning for 1 & 2" block
belongs to every MCQ it names. The P2 booklets instead collect all answers at the end
under "ANSWERS TO CASE SCENARIO n" as rows "1. (c) working".

IBS digest (P6): per "CASE STUDY n": facts, "I. Multiple Choice Questions" (1-5),
"II. Descriptive Questions" (numbering continues, 6-8), then "ANSWERS TO THE CASE STUDY n"
with the same two sections answered.

Items: `CS n` (case_scenario, the facts) with children `MCQ k` and `Q k`, numbered as
printed (MCQ numbering restarts in every case). No marks are printed.

Model test paper compilations bundle a dozen exam papers whose labels repeat (Q1 in every
paper); the item contract has no paper level, so those units are segmented and left on
the attention list (see `model_test_paper`).
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from castudy.extract.models import (
    CheckResult,
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
)
from castudy.extract.pages import Line, PageText
from castudy.extract.text import blocks_of, drop_option_heading, join_lines, span_of

NAME = "booklet"
VERSION = "4"

Pages = Mapping[str, Sequence[PageText]]

X_TOLERANCE = 8.0  # a numbered entry starts at the x of the first one (± this)

# --------------------------------------------------------------------------- patterns

# Booklet headings ("CASE SCENARIOS 53" is a misprint in the P5 booklet).
CASE_SCENARIO = re.compile(r"^CASE SCENARIOS?\s+(\d{1,3})$")
# P2 2026 merges one heading with the previous case's last row ("... 47 5.   (a) ...").
ANSWERS_TO_CASE_SCENARIO = re.compile(r"^ANSWERS TO CASE SCENARIO\s+(\d{1,3})\b")
MCQ_HEADING = re.compile(r"^MULTIPLE CHOICE QUESTIONS?$")
# "ANSWERS TO MULTIPLE CHOICUESTIONS" is a misprint in the P4 booklet.
MCQ_ANSWERS_HEADING = re.compile(r"^ANSWERS?\s+TO\s+(?:THE\s+)?MULTIPLE\s+CHOI")
TABLE_HEAD = re.compile(r"^(?:Question\s+Answer|No\.)$")

# IBS digest headings.
CASE_STUDY = re.compile(r"^CASE STUDY\s+(\d{1,3})$")
ANSWERS_TO_CASE_STUDY = re.compile(r"^ANSWERS TO THE CASE STUDY\s+(\d{1,3})$")
IBS_MCQ_HEADING = re.compile(r"^I\.\s+Multiple Choice Questions$", re.I)
IBS_DESCRIPTIVE_HEADING = re.compile(r"^II\.\s+Descriptive Questions$", re.I)
IBS_MCQ_ANSWERS = re.compile(r"^I\.\s+Answers to the Multiple Choice Questions$", re.I)
IBS_DESCRIPTIVE_ANSWERS = re.compile(r"^II\.\s+Answers to the Descriptive Questions$", re.I)

# "1. text" or "1   text" (cell gap); "1 year at ..." is a wrapped line, not a label.
# A label may stand alone ("7." before a table or chart); "4..", "8.," and "1:" are misprints.
NUMBERED = re.compile(r"^(\d{1,2})(?:[.:]{1,2},?(?=\s|$)|\s{3,})\s*(.*)$", re.S)
OPTION_LINE = re.compile(r"^\(([a-dA-D])\)\s*(.*)$", re.S)
MCQ_NOTE = re.compile(r"^Note\s*:", re.I)
# "1. Option (c) text", "1. Option (d) : text", "1. (c) working", "1. (i) text" (misprint).
ANSWER_ROW = re.compile(
    r"^\(?(\d{1,2})\)?\.{0,2}\s+(?:Option\s*|The correct answer is\s*)?"
    r"\(([A-Za-z]{1,4})\)\s*:?\s*(.*)$"
)
# Two answer rows the text layer merged around a formula: "2. 3.   (b) (b)   working".
MERGED_ROWS = re.compile(r"^((?:\d{1,2}\.\s*){2,})((?:\([a-dA-D]\)\s*){2,})(.*)$")
OPTION_ROW = re.compile(r"^\d{1,2}\.?\s+Option\s*\(")
# "Reasoning for 1 & 2:", "Reason for 1 and 2:", "Reasoning for 1 to 3"
SHARED_REASON = re.compile(
    r"^Reason(?:ing)?s?\s+for\s+(?:MCQs?\s*)?(\d[\d\s,&–-]*(?:and|to)?[\d\s]*)"
)
# Running headers the page layer missed ("2   ADVANCED AUDITING, ...") and the footer.
RUNNING_HEADER = re.compile(r"^\d{1,4}(?:\.\d{1,3})?\s+[A-Z][A-Z ,&:–-]{8,}$")
FOOTER = re.compile(r"^©\s*The Institute of Chartered Accountants of India$")


def _x(line: Line) -> float:
    return line.bbox[0]


def _clean(pages: Sequence[PageText]) -> list[Line]:
    """Body lines without running headers/footers the page layer did not flag."""
    kept: list[Line] = []
    for page in pages:
        body = page.body
        for i, line in enumerate(body):
            text = line.text.strip()
            if FOOTER.match(text) or (i == 0 and RUNNING_HEADER.match(text)):
                continue
            kept.append(line)
    return kept


def _strip_label(text: str) -> str:
    match = NUMBERED.match(text)
    return match.group(2) if match else text


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().rstrip(".").lower()


# --------------------------------------------------------------------- numbered entries


@dataclass
class Entry:
    number: int
    lines: list[Line]


def split_numbered(
    lines: Sequence[Line],
    pattern: re.Pattern[str] = NUMBERED,
    start: int | None = None,
) -> tuple[list[Line], list[Entry]]:
    """Split lines into a preamble and entries numbered start, start+1, ...

    A line opens the next entry only when it carries the expected number at the x of the
    first entry, so numbered lists inside an entry do not split it.
    """
    preamble: list[Line] = []
    entries: list[Entry] = []
    base_x: float | None = None
    for line in lines:
        match = pattern.match(line.text.strip())
        if match:
            number = int(match.group(1))
            expected = entries[-1].number + 1 if entries else start
            in_column = base_x is None or abs(_x(line) - base_x) <= X_TOLERANCE
            if (expected is None or number == expected) and in_column:
                if base_x is None:
                    base_x = _x(line)
                entries.append(Entry(number, [line]))
                continue
        (entries[-1].lines if entries else preamble).append(line)
    return preamble, entries


def mcq_start(lines: Sequence[Line]) -> int | None:
    """Index of the first "1." line whose next numbered/option line is option (a)."""
    for i, line in enumerate(lines):
        match = NUMBERED.match(line.text.strip())
        if not match or match.group(1) != "1":
            continue
        for later in lines[i + 1 :]:
            text = later.text.strip()
            option = OPTION_LINE.match(text)
            if option:
                if option.group(1).lower() == "a":
                    return i
                break
            if NUMBERED.match(text) and abs(_x(later) - _x(line)) <= X_TOLERANCE:
                break
    return None


# ------------------------------------------------------------------------ item builders


@dataclass
class Mcq:
    number: int
    stem: list[Line]
    options: list[list[Line]]
    lines: list[Line]
    warnings: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def parse_mcq(entry: Entry) -> Mcq:
    """Stem and the four options "(a)".."(d)" of one numbered MCQ."""
    first = entry.lines[0]
    head = Line(
        page_no=first.page_no,
        bbox=first.bbox,
        text=_strip_label(first.text.strip()),
        size=first.size,
        bold=first.bold,
    )
    stem: list[Line] = []
    options: list[list[Line]] = []
    for line in [head, *entry.lines[1:]]:
        match = OPTION_LINE.match(line.text.strip())
        if match and match.group(1).lower() == "abcd"[len(options) : len(options) + 1]:
            options.append([line])
        elif len(options) == 4 and MCQ_NOTE.match(line.text.strip()):
            stem.append(line)  # "Note: Ignore ITC ..." under the options (B2 audit)
        elif options:
            options[-1].append(line)
        else:
            stem.append(line)
    mcq = Mcq(entry.number, stem, options, entry.lines)
    stray = [
        line.text.strip()[:20]
        for option in options
        for line in option[1:]
        if NUMBERED.match(line.text.strip()) and abs(_x(line) - _x(first)) <= X_TOLERANCE
    ]
    if stray:
        # e.g. the next MCQ printed with a wrong number: its text ends up in an option.
        mcq.problems.append(f"numbered line(s) inside the options: {stray}")
    return mcq


def _option_text(lines: Sequence[Line]) -> str:
    text = join_lines(lines)
    match = OPTION_LINE.match(text)
    return match.group(2).strip() if match else text


@dataclass
class Answer:
    lines: list[Line]
    letter: str  # as printed, e.g. "c" or "i"
    rest: str  # the row text after the option label
    warnings: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


@dataclass
class Row:
    rows: list[tuple[int, str, str]]  # (number, letter, rest); several when merged
    lines: list[Line]


def _answer_rows(lines: Sequence[Line]) -> list[Row]:
    """Rows numbered 1, 2, ... in the first row's column; merged rows count as several."""
    rows: list[Row] = []
    base_x: float | None = None
    for line in lines:
        text = line.text.strip()
        expected = rows[-1].rows[-1][0] + 1 if rows else None
        # Reasons indent to the right of the row column; a row left of it is one the text
        # layer merged into the next heading (see `sections`).
        in_column = base_x is None or _x(line) <= base_x + X_TOLERANCE
        found: list[tuple[int, str, str]] = []
        if (match := ANSWER_ROW.match(text)) and in_column:
            found = [(int(match.group(1)), match.group(2), match.group(3))]
        elif (merged := MERGED_ROWS.match(text)) and in_column:
            numbers = [int(n) for n in re.findall(r"\d+", merged.group(1))]
            letters = re.findall(r"[a-dA-D]", merged.group(2))
            if len(numbers) == len(letters):
                found = [(n, x, merged.group(3)) for n, x in zip(numbers, letters, strict=True)]
        consecutive = all(b[0] == a[0] + 1 for a, b in zip(found, found[1:], strict=False))
        if found and consecutive and (expected is None or found[0][0] == expected):
            base_x = _x(line) if base_x is None else base_x
            rows.append(Row(found, [line]))
        elif rows:
            rows[-1].lines.append(line)
    return rows


def parse_answers(lines: Sequence[Line]) -> dict[int, Answer]:
    """Answer rows by MCQ number; shared "Reasoning for 1 & 2" blocks join every MCQ named."""
    answers: dict[int, Answer] = {}
    shared: dict[int, list[Line]] = {}
    for row in _answer_rows(lines):
        cut = len(row.lines)
        for i, line in enumerate(row.lines[1:], start=1):
            reason = SHARED_REASON.match(line.text.strip())
            if reason:
                cut = i
                for number in _named_numbers(reason.group(1)):
                    shared.setdefault(number, []).extend(row.lines[i:])
                break
        merged = len(row.rows) > 1
        for number, letter, rest in row.rows:
            answers[number] = Answer(
                lines=row.lines[:cut],
                letter=letter,
                rest=rest,
                # The shared text mixes both answers' workings (B2 audit), so the item must
                # not publish; the key itself is sound.
                problems=["answer rows merged in the text layer; answer text mixes answers"]
                if merged
                else [],
            )
    for number, block in shared.items():
        if number in answers:
            answers[number].lines = answers[number].lines + block
    return answers


def _named_numbers(text: str) -> list[int]:
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    if len(numbers) == 2 and re.search(r"\bto\b|[–-]", text):
        return list(range(numbers[0], numbers[1] + 1))
    return numbers


ROW_LABEL = re.compile(r"^\(?\d{1,2}\)?[.:]{0,2}\s+")


def answer_text(lines: Sequence[Line]) -> str:
    """The answer without its row number ("1." or the misprinted "(1)")."""
    return ROW_LABEL.sub("", join_lines(lines), count=1)


def mcq_item(mcq: Mcq, answer: Answer | None) -> ExtractedItem:
    warnings = list(mcq.warnings) + (answer.warnings if answer else [])
    options = tuple(_option_text(option) for option in mcq.options)
    key: str | None = None
    if answer is not None:
        letter = answer.letter.lower()
        if letter in ("a", "b", "c", "d"):
            key = letter.upper()
        else:
            # A misprinted label ("(i)"): take the key from the option the row repeats.
            matches = [i for i, o in enumerate(options) if _norm(o) == _norm(answer.rest)]
            if len(matches) == 1:
                key = "ABCD"[matches[0]]
                warnings.append(
                    f"answer label ({answer.letter}) is not an option; key {key} matched "
                    "by the option text"
                )
            else:
                warnings.append(f"answer label ({answer.letter}) is not an option letter")
    return ExtractedItem(
        kind="mcq",
        number=f"MCQ {mcq.number}",
        question=span_of(mcq.lines),
        answer=span_of(answer.lines) if answer else None,
        question_text=drop_option_heading(join_lines(mcq.stem)),
        answer_text=answer_text(answer.lines) if answer else None,
        mcq_options=options,
        mcq_key=key,
        blocks=blocks_of(mcq.lines) + (blocks_of(answer.lines) if answer else ()),
        warnings=tuple(warnings),
        problems=tuple(mcq.problems) + (tuple(answer.problems) if answer else ()),
    )


def question_item(entry: Entry, answer: Entry | None) -> ExtractedItem:
    return ExtractedItem(
        kind="question",
        number=f"Q{entry.number}",
        question=span_of(entry.lines),
        answer=span_of(answer.lines) if answer else None,
        question_text=_strip_label(join_lines(entry.lines)),
        answer_text=_strip_label(join_lines(answer.lines)) if answer else None,
        blocks=blocks_of(entry.lines) + (blocks_of(answer.lines) if answer else ()),
    )


def case_item(
    label: str, heading: Line, facts: Sequence[Line], children: Sequence[ExtractedItem]
) -> ExtractedItem:
    where = list(facts) or [heading]
    return ExtractedItem(
        kind="case_scenario",
        number=label,
        question=span_of(where),
        question_text=join_lines(facts),
        children=tuple(children),
        blocks=blocks_of(where),
    )


# ----------------------------------------------------------------------- segmentation


@dataclass
class Section:
    kind: str  # "case" or "answers"
    number: int
    heading: Line
    lines: list[Line]


def sections(
    lines: Sequence[Line], case: re.Pattern[str], answers: re.Pattern[str]
) -> tuple[list[Line], list[Section]]:
    """Split at case headings and per-case answer headings; returns (front matter, sections)."""
    front: list[Line] = []
    found: list[Section] = []
    for line in lines:
        text = line.text.strip()
        for kind, pattern in (("case", case), ("answers", answers)):
            match = pattern.match(text)
            if match:
                rest = text[match.end() :].strip()
                if rest and found:  # a row the text layer merged into the next heading
                    found[-1].lines.append(replace(line, text=rest))
                found.append(Section(kind, int(match.group(1)), line, []))
                break
        else:
            (found[-1].lines if found else front).append(line)
    return front, found


def _without(lines: Sequence[Line], *patterns: re.Pattern[str]) -> list[Line]:
    return [line for line in lines if not any(p.match(line.text.strip()) for p in patterns)]


def _index(lines: Sequence[Line], test: Callable[[str], bool]) -> int | None:
    return next((i for i, line in enumerate(lines) if test(line.text.strip())), None)


def _result(
    unit: ExtractionUnit,
    items: list[ExtractedItem],
    orphans: list[str],
    problems: list[str],
) -> ExtractionResult:
    checks = (
        (
            CheckResult(
                name="source_structure", severity="blocking", ok=False, detail="; ".join(problems)
            ),
        )
        if problems
        else ()
    )
    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        items=tuple(items),
        expects_answers=True,
        marks_required=False,
        max_marks=None,
        orphan_answers=tuple(orphans),
        checks=checks,
    )


def _unique(found: list[Section], kind: str, problems: list[str]) -> dict[int, Section]:
    """First section per number; a heading seen twice is a source-structure error."""
    by_number: dict[int, Section] = {}
    for section in found:
        if section.kind != kind:
            continue
        if section.number in by_number:
            problems.append(f"{kind} heading {section.number} seen twice")
            continue
        by_number[section.number] = section
    return by_number


def _pair_mcqs(
    label: str,
    mcqs: list[Mcq],
    answers: dict[int, Answer],
    orphans: list[str],
    problems: list[str],
) -> list[ExtractedItem]:
    problems += [f"{label}/MCQ {m.number}: {w}" for m in mcqs for w in m.warnings]
    numbers = {mcq.number for mcq in mcqs}
    orphans += [f"{label}/MCQ {n}" for n in sorted(answers) if n not in numbers]
    return [mcq_item(mcq, answers.get(mcq.number)) for mcq in mcqs]


# ---------------------------------------------------------------------------- booklet


def booklet(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    lines = _clean(pages["primary"])
    _, found = sections(lines, CASE_SCENARIO, ANSWERS_TO_CASE_SCENARIO)
    problems: list[str] = []
    cases = _unique(found, "case", problems)
    end_answers = _unique(found, "answers", problems)  # P2: all answers at the end
    items: list[ExtractedItem] = []
    orphans: list[str] = []
    for number, case in cases.items():
        label = f"CS {number}"
        body = case.lines
        split = _index(body, lambda t: bool(MCQ_ANSWERS_HEADING.match(t) or OPTION_ROW.match(t)))
        questions = body if split is None else body[:split]
        answer_lines = [] if split is None else body[split:]
        if number in end_answers:
            answer_lines += end_answers[number].lines
        heading = _index(questions, lambda t: bool(MCQ_HEADING.match(t)))
        region = questions if heading is None else questions[heading:]
        start = mcq_start(region)
        if start is None:
            problems.append(f"{label}: no MCQs found")
            facts, mcq_lines = _without(questions, MCQ_HEADING), []
        else:
            cut = (heading or 0) + start
            facts = _without(questions[:cut], MCQ_HEADING)
            mcq_lines = _without(questions[cut:], MCQ_HEADING)
        _, entries = split_numbered(mcq_lines, start=1)
        mcqs = [parse_mcq(entry) for entry in entries]
        answers = parse_answers(
            _without(answer_lines, MCQ_ANSWERS_HEADING, MCQ_HEADING, TABLE_HEAD)
        )
        children = _pair_mcqs(label, mcqs, answers, orphans, problems)
        items.append(case_item(label, case.heading, facts, children))
    orphans += [f"CS {n} (answers only)" for n in end_answers if n not in cases]
    return _result(unit, items, orphans, problems)


# -------------------------------------------------------------------------------- IBS


def _parts(
    lines: Sequence[Line], first: re.Pattern[str], second: re.Pattern[str]
) -> tuple[list[Line], list[Line], list[Line]]:
    """(before the first heading, between the headings, after the second heading)."""
    a = _index(lines, lambda t: bool(first.match(t)))
    b = _index(lines, lambda t: bool(second.match(t)))
    if a is None:
        return list(lines), [], []
    if b is None or b < a:
        return list(lines[:a]), list(lines[a + 1 :]), []
    return list(lines[:a]), list(lines[a + 1 : b]), list(lines[b + 1 :])


def ibs(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    lines = _clean(pages["primary"])
    _, found = sections(lines, CASE_STUDY, ANSWERS_TO_CASE_STUDY)
    problems: list[str] = []
    cases = _unique(found, "case", problems)
    answer_sections = _unique(found, "answers", problems)
    items: list[ExtractedItem] = []
    orphans: list[str] = []
    for number, case in cases.items():
        label = f"CS {number}"
        facts, mcq_lines, descriptive_lines = _parts(
            case.lines, IBS_MCQ_HEADING, IBS_DESCRIPTIVE_HEADING
        )
        _, mcq_entries = split_numbered(mcq_lines, start=1)
        mcqs = [parse_mcq(entry) for entry in mcq_entries]
        _, questions = split_numbered(descriptive_lines)
        if not mcqs and not questions:
            problems.append(f"{label}: no questions found")
        answer_section = answer_sections.get(number)
        mcq_answers: dict[int, Answer] = {}
        written: dict[int, Entry] = {}
        if answer_section is None:
            problems.append(f"{label}: no answers section")
        else:
            _, mcq_answer_lines, written_lines = _parts(
                answer_section.lines, IBS_MCQ_ANSWERS, IBS_DESCRIPTIVE_ANSWERS
            )
            mcq_answers = parse_answers(mcq_answer_lines)
            written = {e.number: e for e in split_numbered(written_lines)[1]}
        children = _pair_mcqs(label, mcqs, mcq_answers, orphans, problems)
        numbers = {q.number for q in questions}
        if written and set(written) != numbers:
            # Misnumbered in the source (questions 7-8 answered as 6-7): pairing by number
            # would attach the wrong answers, so none are paired.
            orphans += [f"{label}/Q{n}" for n in sorted(written)]
            written = {}
        children += [question_item(q, written.get(q.number)) for q in questions]
        items.append(case_item(label, case.heading, facts, children))
    orphans += [f"CS {n} (answers only)" for n in answer_sections if n not in cases]
    return _result(unit, items, orphans, problems)


# ------------------------------------------------------------------ model test papers

PAPER_HEADING = re.compile(r"^PAPER\s*[–-]?\s*(\d)\s*:")
MTP_HEADING = re.compile(r"^(?:ANSWERS?\s+(?:OF\s+)?)?MODEL TEST PAPER\s+(\d{1,2})$")
ANSWERS_DIVIDER = re.compile(r"^ANSWERS$")
HEAD_LINES = 6  # a paper heading sits in the first lines of its page


def mtp_sections(pages: Sequence[PageText]) -> list[tuple[str, int, int | None, int]]:
    """(questions|answers, paper, set as printed or None, first page) per paper section."""
    found: list[tuple[str, int, int | None, int]] = []
    part = "questions"
    for page in pages:
        # page.lines: a heading repeated on many pages may be flagged as furniture
        head = [line.text.strip() for line in page.lines[:HEAD_LINES]]
        if any(ANSWERS_DIVIDER.match(text) for text in head):
            part = "answers"
            continue
        paper = next((m for t in head if (m := PAPER_HEADING.match(t))), None)
        if paper is None:
            continue
        number = next((m for t in head if (m := MTP_HEADING.match(t))), None)
        found.append(
            (part, int(paper.group(1)), int(number.group(1)) if number else None, page.page_no)
        )
    return found


def model_test_paper(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    """A compilation of complete model test papers with an answers half.

    Every paper restarts its labels (CS 1, MCQ 1, Q1 ...), and the item contract allows one
    flat, unique set of top-level labels per document, so the papers cannot be stored as
    items here. The papers are listed in the note; the unit needs a contract change (one
    extraction unit per paper section, handled by the MTP extractor).
    """
    found = mtp_sections(pages["primary"])
    questions = [s for s in found if s[0] == "questions"]
    answers = [s for s in found if s[0] == "answers"]
    listing = ", ".join(
        f"P{paper} MTP{number if number is not None else '?'} p{first}"
        for _, paper, number, first in questions
    )
    note = (
        f"compilation of {len(questions)} model test papers with {len(answers)} answer "
        f"sections; labels restart in every paper and the item contract has no paper "
        f"level (contract change requested): {listing}"
    )
    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        expects_answers=True,
        outcome="attention",
        note=note,
    )


EXTRACTORS: dict[str, Callable[[ExtractionUnit, Pages], ExtractionResult]] = {
    "booklet": booklet,
    "ibs": ibs,
    "model_test_paper": model_test_paper,
}
