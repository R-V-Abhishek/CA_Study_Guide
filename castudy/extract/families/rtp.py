"""Revision Test Papers (per paper): questions, then suggested answers, in one file.

Layout (all 42 per-paper RTPs, May 2024 - Nov 2026):
- an applicability note or academic update, then a "QUESTIONS" heading and, later, a
  "SUGGESTED ANSWERS" / "ANSWERS" heading; only the text between and after them holds items;
- question numbers run through the whole paper ("1." ... "20."), MCQs first, usually under
  case scenarios ("Case Scenario I", "Case scenario - II", "Integrated Case Scenarios"),
  whose facts may name their MCQs ("MCQs 7 to 12", "Q. No. 1 to 6");
- Paper 6 (IBS) numbers per case study ("1.1" ... "2.9") under "Case Study 1/2/3", with
  "Multiple Choice Questions" and "Descriptive Questions" headings;
- Paper 2 puts an MCQ set inside a numbered question ("1." facts, then "I." ... "V." each
  with options (a)-(d)); its key reads "1.   I   (b)" / "II   (d)";
- MCQ keys come as lists ("1.   (C) text", "1.   Option (d): text", "1.1 The correct answer
  is (b): ..."), or a two-column table ("1.   (d)   8.   (c)");
- no marks are printed.

Labels: MCQs `MCQ n` (children of `CS I` / `CS 1` when inside a case scenario), other
questions `Qn` with the printed number; Paper 6 children use the number after the dot
(`CS 2` / `MCQ 3`, `CS 2` / `Q7`). Corrigenda are linked by the unit builder, never applied.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from castudy.extract.checks import MIN_QUESTION_CHARS
from castudy.extract.models import (
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
    ItemKind,
)
from castudy.extract.pages import Line, PageText
from castudy.extract.text import blocks_of, drop_option_heading, join_lines, span_of, split_marks

NAME = "rtp"
VERSION = "6"

Pages = Mapping[str, Sequence[PageText]]

# ----------------------------------------------------------------------------- patterns

# Running heads the page layer leaves (their text alternates with the page side).
RUNNING_HEAD = re.compile(
    r"REVISION TEST PAPER|FINAL (EXAMINATION|COURSE)|FINANCIAL REPORTING|FINANCIAL MANAGEMENT"
    r"|AUDITING|PROFESSIONAL ETHICS|TAXATION|TAX LAWS|INTEGRATED BUSINESS"
)
RUNNING_FOOT = re.compile(
    r"^(\d{1,3}\s+)?(JANUARY|MAY|SEPTEMBER|NOVEMBER),?\s+\d{4}\s+EXAMINATION(\s+\d{1,3})?$"
)
QUESTIONS_HEAD = re.compile(r"^QUESTIONS$")
ANSWERS_HEAD = re.compile(r"^(SUGGESTED\s+)?ANSWERS(\s*/\s*HINTS)?$")
CS_HEAD = re.compile(
    r"^(?:Integrated\s+)?(?:Case\s+Scenarios?|Case\s+Study)\s*[-–]?\s*([IVX]+|\d+)?\s*\.?$", re.I
)
# "1." / "12   text" (a table-cell gap stands in for a missing dot) / Paper 6 "1.4".
PLAIN_START = re.compile(r"^(\d{1,2})(?:\.(?!\d)\s*|\s{3,}|\s(?=\()|\.?$)(.*)$")
DOTTED_START = re.compile(r"^(\d{1,2})\.(\d{1,2})\*?\.?(?:\s+|$)(.*)$")  # "1.5*" once
RANGE = re.compile(
    r"(?:MCQs?|Q\.?\s*Nos?\.?|Questions?)\s*(\d{1,2})\s*(?:to|-|–)\s*(\d{1,2})", re.I
)
OPTION = re.compile(r"^\(([A-Da-d])\)\s*(.*)$")
TABLE_OPTION = re.compile(r"^([A-D])\s{3,}(.+)$")
LABEL = re.compile(r"^\(([a-z]{1,4}|[A-Z]|\d{1,2})\)\s*(.*)$")
ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"]
UPPER_ROMAN_START = re.compile(r"^(I|II|III|IV|V|VI|VII|VIII|IX|X)\.?(?:\s+|$)(.*)$")
KEY_LETTER = re.compile(
    r"^(?:Option\s*|The\s+(?:correct\s+)?(?:answer|option)\s+is\s*(?:option\s*)?[-−–:]?\s*)?"
    r"\(([A-Da-d])\)",
    re.I,
)
KEY_CELL = re.compile(r"(?:^|\s{3})(\d{1,2})\.?\s+\(([A-Da-d])\)")
SUB_KEY = re.compile(r"^(I|II|III|IV|V|VI|VII|VIII)\s+\(([A-Da-d])\)")
ANSWER_SEPARATOR = re.compile(
    r"^(Answers?\s+to\b.*|PART\s+[A-Z]\b.*|Question\s*(No\.?)?\s*Answer|"
    r"MCQ\s*(No\.?)?\s+Most\s+Appropriate.*|Question|No\.|Answer(\s+Answer)?)$",
    re.I,
)
TRAILING_PUNCT = re.compile(r"[.:;,?][\"”’)]*\s*$")

Section = Literal["mcq", "descriptive"] | None


# --------------------------------------------------------------------------- data model


@dataclass
class Part:
    """A labelled part of a question or answer: "(a)", "(ii)", or the root."""

    label: str
    lines: list[Line] = field(default_factory=list)  # own lines (label removed)
    children: list["Part"] = field(default_factory=list)

    def all_lines(self) -> list[Line]:
        found = list(self.lines)
        for child in self.children:
            found += child.all_lines()
        return found


@dataclass
class Question:
    number: str  # printed number: "7" or "1.4"
    lines: list[Line]  # first line with the number removed
    section: Section
    topic: str | None
    head: Line | None = None  # the numbered line as printed


@dataclass
class Scenario:
    label: str  # "CS I", "CS 2"
    major: int | None  # Paper 6 case-study number
    lines: list[Line]
    printed: bool = True  # False: facts after an MCQ with no "Case Scenario" heading


@dataclass
class Heading:
    text: str


Entry = Question | Scenario | Heading


# ------------------------------------------------------------------------------- lines


def content_lines(pages: Sequence[PageText]) -> list[Line]:
    """Body lines without the running heads and folios the page layer did not flag."""
    found = []
    for page in pages:
        for line in page.body:
            text = line.text.strip()
            upper = not re.search(r"[a-z]", text)
            if line.bbox[1] < 0.17 * page.height and upper and RUNNING_HEAD.search(text):
                continue
            if RUNNING_FOOT.match(text):
                continue
            found.append(line)
    return found


def _with_text(line: Line, text: str) -> Line:
    return replace(line, text=text)


def _start(line: Line, dotted: bool) -> tuple[str, str] | None:
    """(number, rest) when the line opens with a question number."""
    text = line.text.strip()
    if dotted:
        match = DOTTED_START.match(text)
        return (f"{int(match.group(1))}.{int(match.group(2))}", match.group(3)) if match else None
    match = PLAIN_START.match(text)
    return (str(int(match.group(1))), match.group(2)) if match else None


def _next_numbers(last: str | None, dotted: bool) -> list[str]:
    if not dotted:
        n = int(last) if last else 0
        return [str(n + 1)]
    if last is None:
        return ["1.1"]
    major, minor = (int(v) for v in last.split("."))
    return [f"{major}.{minor + 1}", f"{major + 1}.1"]


def _margin(lines: Sequence[Line], dotted: bool) -> float:
    """Left edge of question numbers: the leftmost line that opens with a number."""
    xs = [line.bbox[0] for line in lines if _start(line, dotted) and "." in line.text[:6]]
    return min(xs) if xs else min((line.bbox[0] for line in lines), default=0.0)


# ------------------------------------------------------------------------ question side


def _is_heading(line: Line, margin: float) -> bool:
    text = line.text.strip()
    return (
        line.bold
        and line.bbox[0] <= margin + 6
        and len(text) < 90
        and not TRAILING_PUNCT.search(text)
        and not OPTION.match(text)
        and not LABEL.match(text)
    )


def _section_of(text: str) -> Section:
    low = text.lower()
    if "multiple choice" in low or "mcq" in low:
        return "mcq"
    if "descriptive" in low or "theoretical" in low:
        return "descriptive"
    return None


def _scenario_label(match: re.Match[str], count: int) -> tuple[str, int | None]:
    printed = match.group(1)
    if printed is None:
        return f"CS {count}", None  # one unnumbered "Integrated Case Scenarios"
    if printed.isdigit():
        return f"CS {int(printed)}", int(printed)
    return f"CS {printed.upper()}", ROMAN.index(printed.lower()) + 1


def _previous(number: str) -> str | None:
    value = int(number.split(".")[-1]) - 1
    return str(value) if value > 0 else None


def _restart(
    entries: Sequence[Entry], line: Line, dotted: bool, margin: float
) -> tuple[Scenario, list[Question]] | None:
    """The open scenario's questions, when `line` restarts their numbering without any
    of them having had MCQ options (plain numbering only)."""
    if dotted or line.bbox[0] > margin + 15:
        return None
    found = _start(line, dotted)
    if found is None:
        return None
    run: list[Question] = []
    for entry in reversed(entries):
        if isinstance(entry, Question):
            run.insert(0, entry)
        elif isinstance(entry, Scenario):
            restarts = run and run[0].number == found[0] and len(run) > 1
            if restarts and all(_options(q.lines) is None for q in run):
                return entry, run
            return None
        else:
            return None
    return None


def segment_questions(lines: Sequence[Line], dotted: bool) -> list[Entry]:
    """Split the QUESTIONS section into case scenarios, headings and numbered questions."""
    margin = _margin(lines, dotted)
    entries: list[Entry] = []
    current: list[Line] | None = None  # lines of the open scenario or question
    last: str | None = None
    section: Section = None
    topic: str | None = None
    scenarios = 0

    def opens(line: Line) -> tuple[str, str] | None:
        found = _start(line, dotted)
        if found and found[0] in _next_numbers(last, dotted) and line.bbox[0] <= margin + 15:
            return found
        return None

    for i, line in enumerate(lines):
        text = line.text.strip()
        cs = CS_HEAD.match(text) if line.bold else None
        if cs:
            scenarios += 1
            label, major = _scenario_label(cs, scenarios)
            current = []
            entries.append(Scenario(label, major, current))
            if dotted:
                section = None  # each case study has its own MCQ / descriptive headings
            continue
        restart = _restart(entries, line, dotted, margin)
        if restart is not None:
            # A numbered list inside the facts ("1. ... 7.") was taken for questions: the
            # questions restart at the same number. Put the list back into the facts.
            scenario, run = restart
            for q in run:
                scenario.lines += [q.head, *q.lines[1:]] if q.head else q.lines
                entries.remove(q)
            last = _previous(run[0].number)
            current = scenario.lines
        started = opens(line)
        if started:
            number, rest = started
            last = number
            current = [_with_text(line, rest)] if rest.strip() else []
            entries.append(Question(number, current, section, topic, head=line))
            continue
        following = lines[i + 1] if i + 1 < len(lines) else None
        # Paper 6 has no topic headings: bold lines there are case facts (letters, titles).
        if (
            _is_heading(line, margin)
            and (not dotted or _section_of(text) is not None)
            and (
                _section_of(text) is not None
                or following is None
                or opens(following)
                or (following.bold and CS_HEAD.match(following.text.strip()))
                or (_is_heading(following, margin) and _section_of(following.text) is not None)
            )
        ):
            # A two-line topic heading: its first line was taken as question text.
            while (
                current
                and _is_heading(current[-1], margin)
                and current[-1].page_no == line.page_no
                and line.bbox[1] - current[-1].bbox[3] < 6
            ):
                text = f"{current.pop().text.strip()} {text}"
            section = _section_of(text) or section
            if _section_of(text) is None and not text.upper().startswith("PART"):
                topic = text
            entries.append(Heading(text))
            current = None
            continue
        if current is not None:
            current.append(line)
    return entries if dotted else _split_unheaded(entries)


def _split_unheaded(entries: list[Entry]) -> list[Entry]:
    """An MCQ followed by facts back at the margin, then more questions: those facts
    are an unheaded case scenario (P5 Nov 2024 prints no "Case scenario - II")."""
    found: list[Entry] = []
    scenarios = [e for e in entries if isinstance(e, Scenario)]
    for k, entry in enumerate(entries):
        nxt = entries[k + 1] if k + 1 < len(entries) else None
        split = _options_and_tail(entry.lines) if isinstance(entry, Question) else None
        if (
            split is None
            or len(split[2]) < 3
            or not isinstance(nxt, Question)
            or _options_and_tail(nxt.lines) is None
            or not scenarios
        ):
            found.append(entry)
            continue
        assert isinstance(entry, Question)
        stem, groups, tail = split
        found.append(replace(entry, lines=[*stem, *(ln for g in groups for ln in g)]))
        count = sum(isinstance(e, Scenario) for e in found) + 1
        roman = not scenarios[0].label.split()[-1].isdigit()
        label = f"CS {ROMAN[count - 1].upper()}" if roman else f"CS {count}"
        found.append(Scenario(label, count, tail, printed=False))
    return found


def _options(lines: Sequence[Line]) -> tuple[list[Line], list[list[Line]]] | None:
    """(stem lines, option line groups) when the lines end with options (A)-(D)."""
    found = _options_and_tail(lines)
    if found is None or found[2]:
        return None
    return found[0], found[1]


def _options_and_tail(
    lines: Sequence[Line],
) -> tuple[list[Line], list[list[Line]], list[Line]] | None:
    """Options (A)-(D) at one indent, plus any lines after them back at a lower indent
    (facts of an unheaded case scenario that follows the MCQ)."""
    starts = [(i, m.group(1)) for i, line in enumerate(lines) if (m := OPTION.match(line.text))]
    if len(starts) < 4:
        # Options printed as table rows: "A   41,230   3,56,620" (P6 Jan 2026 2.1).
        starts = [
            (i, m.group(1)) for i, line in enumerate(lines) if (m := TABLE_OPTION.match(line.text))
        ]
    # Options are indented beyond the numbered line; labels at its indent are facts.
    starts = [(i, letter) for i, letter in starts if lines[i].bbox[0] > lines[0].bbox[0] + 5]
    if len(starts) < 4:
        return None
    x = lines[starts[-1][0]].bbox[0]
    starts = [(i, letter) for i, letter in starts if abs(lines[i].bbox[0] - x) <= 4]
    if len(starts) < 4:
        return None
    tail = starts[-4:]
    letters = "".join(letter for _, letter in tail)
    if letters not in ("ABCD", "abcd"):
        return None
    first = tail[0][0]
    # The stem must not hold other options at the same indent (a descriptive part list).
    if any(letter.lower() in "abcd" for i, letter in starts if i < first):
        return None
    after = len(lines)
    for j in range(tail[-1][0] + 1, len(lines)):
        if lines[j].bbox[0] < x - 10:
            after = j
            break
    groups = []
    for k, (i, _) in enumerate(tail):
        end = tail[k + 1][0] if k + 1 < len(tail) else after
        groups.append(list(lines[i:end]))
    return list(lines[:first]), groups, list(lines[after:])


def _option_text(group: Sequence[Line]) -> str:
    match = OPTION.match(group[0].text) or TABLE_OPTION.match(group[0].text)
    head = match.group(2) if match else group[0].text
    return " ".join([head.strip(), *(line.text.strip() for line in group[1:])]).strip()


def _roman_mcqs(lines: Sequence[Line]) -> tuple[list[Line], list[tuple[str, list[Line]]]] | None:
    """Paper 2: facts, then "I." ... each with options (a)-(d)."""
    starts: list[tuple[int, str, str]] = []
    for i, line in enumerate(lines):
        match = UPPER_ROMAN_START.match(line.text.strip())
        if match and len(starts) < len(ROMAN) and match.group(1).lower() == ROMAN[len(starts)]:
            starts.append((i, match.group(1), match.group(2)))
    if len(starts) < 2:
        return None
    parts = []
    for k, (i, roman, rest) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        body = [_with_text(lines[i], rest), *lines[i + 1 : end]]
        if _options(body) is None:
            return None
        parts.append((roman, body))
    return list(lines[: starts[0][0]]), parts


# -------------------------------------------------------------------------- parts tree


def _readings(inner: str) -> dict[str, int]:
    found: dict[str, int] = {}
    if inner.isdigit():
        found["num"] = int(inner)
    elif len(inner) == 1 and inner.isupper():
        found["upper"] = ord(inner) - ord("A") + 1
    else:
        if len(inner) == 1:
            found["alpha"] = ord(inner) - ord("a") + 1
        if inner in ROMAN:
            found["roman"] = ROMAN.index(inner) + 1
    return found


def parse_parts(lines: Sequence[Line], kinds: tuple[str, ...] = ("alpha", "roman", "num")) -> Part:
    """Nest "(a)" / "(i)" / "(1)" labels at line starts into a tree.

    A label continues a sibling list when it is that list's next value, or opens a nested
    list when it is the first value of a kind not yet open; otherwise it is text.
    """
    root = Part("")
    stack: list[tuple[str, int, Part]] = []  # (kind, last value, part)
    for line in lines:
        match = LABEL.match(line.text.strip())
        readings = _readings(match.group(1)) if match else {}
        readings = {k: v for k, v in readings.items() if k in kinds}
        placed = False
        if match and readings:
            for depth in range(len(stack) - 1, -1, -1):
                kind, value, _ = stack[depth]
                if readings.get(kind) == value + 1:
                    del stack[depth:]
                    parent = stack[-1][2] if stack else root
                    part = Part(f"({match.group(1)})", [_with_text(line, match.group(2))])
                    parent.children.append(part)
                    stack.append((kind, value + 1, part))
                    placed = True
                    break
            if not placed:
                open_kinds = {kind for kind, _, _ in stack}
                fresh = [k for k, v in readings.items() if v == 1 and k not in open_kinds]
                if fresh:
                    parent = stack[-1][2] if stack else root
                    part = Part(f"({match.group(1)})", [_with_text(line, match.group(2))])
                    parent.children.append(part)
                    stack.append((fresh[0], 1, part))
                    placed = True
        if not placed:
            (stack[-1][2] if stack else root).lines.append(line)
    return root


# -------------------------------------------------------------------------- answer side


@dataclass
class Answers:
    by_number: dict[str, list[Line]]  # answer lines (number removed)
    table_keys: dict[str, tuple[str, Line]]  # two-column key tables: number -> (letter, line)
    printed_as: dict[str, str] = field(default_factory=dict)  # misnumbered answers


def segment_answers(lines: Sequence[Line], numbers: Sequence[str], dotted: bool) -> Answers:
    """Split the answers section at the question numbers, in order (gaps allowed)."""
    table: dict[str, tuple[str, Line]] = {}
    rest: list[Line] = []
    for line in lines:
        cells = KEY_CELL.findall(line.text.strip())
        if len(cells) >= 2:
            for number, letter in cells:
                table[str(int(number))] = (letter.upper(), line)
        else:
            rest.append(line)
    margin = _margin(rest, dotted)
    pending = [n for n in numbers if n not in table]
    found: dict[str, list[Line]] = {}
    printed_as: dict[str, str] = {}
    current: list[Line] | None = None
    last: str | None = None
    offset = 0  # after a repeated printed number, later numbers are one behind
    at_margin_numbers = {
        head[0]
        for line in rest
        if line.bbox[0] <= margin + 15
        and (head := _start(line, dotted))
        and re.match(r"^\d{1,2}(\.\d{1,2})?\.", line.text.strip())
    }
    for line in rest:
        text = line.text.strip()
        started = _start(line, dotted)
        if started:
            printed, body = started
            dot = bool(re.match(r"^\d{1,2}(\.\d{1,2})?\.", text))
            at_margin = line.bbox[0] <= margin + 15
            keyed = KEY_LETTER.match(body.strip()) or SUB_KEY.match(body.strip())
            number = ""
            renumber = not dotted and dot and at_margin and bool(pending)
            if renumber and printed == last and pending[0] == str(int(printed) + 1):
                number, offset = pending[0], 1  # P4 Nov 2024 prints "16." twice
            elif renumber and offset and str(int(printed) + offset) == pending[0]:
                number = pending[0]
            elif printed in pending[:3]:
                number = printed
            near = at_margin or (
                dot
                and pending[:1] == [number]
                and line.bbox[0] <= margin + 35
                and number not in at_margin_numbers  # not a list item before the real one
            )
            if number == printed and (near or keyed):
                offset = 0
            if number and (near or keyed):
                pending = pending[pending.index(number) + 1 :]
                current = [_with_text(line, body)] if body.strip() else []
                found[number] = current
                last = printed
                if number != printed:
                    printed_as[number] = printed
                continue
        # A bare "No." ends an answer only under "Question"; otherwise it is a table
        # header's second line ("S." / "No."), part of the answer (B2 audit).
        if line.bold and ANSWER_SEPARATOR.match(text) and not (text == "No." and current):
            current = None
            continue
        if current is not None:
            current.append(line)
    return Answers(found, table, printed_as)


def _key_of(lines: Sequence[Line]) -> str | None:
    if not lines:
        return None
    match = KEY_LETTER.match(lines[0].text.strip())
    return match.group(1).upper() if match else None


def _labelled_answer_parts(lines: Sequence[Line]) -> set[str]:
    return {child.label for child in parse_parts(lines).children}


# ---------------------------------------------------------------------------- building


def _span_lines(lines: Sequence[Line]) -> list[Line]:
    return [line for line in lines if line.text.strip()]


def _answer_fields(lines: Sequence[Line] | None) -> dict[str, object]:
    if not lines:
        return {}
    kept = _span_lines(lines)
    if not kept:
        return {}
    return {
        "answer": span_of(kept, "primary"),
        "answer_text": join_lines(kept),
        "blocks_answer": blocks_of(kept, "primary"),
    }


def _item(
    kind: ItemKind,
    number: str,
    question_lines: Sequence[Line],
    answer_lines: Sequence[Line] | None = None,
    **extra: object,
) -> ExtractedItem:
    kept = _span_lines(question_lines)
    text, marks = split_marks(join_lines(kept))
    answer = _answer_fields(answer_lines)
    blocks = blocks_of(kept)
    if "blocks_answer" in answer:
        blocks += answer.pop("blocks_answer")  # type: ignore[operator]
    return ExtractedItem(
        kind=kind,
        number=number,
        question=span_of(kept),
        marks=marks,
        question_text=text,
        blocks=blocks,
        **answer,  # type: ignore[arg-type]
        **extra,  # type: ignore[arg-type]
    )


def _part_items(question: Part, answer: Part | None) -> tuple[ExtractedItem, ...]:
    """Children for the question's parts when the answer carries the same labels."""
    if answer is None:
        return ()
    by_label = {child.label: child for child in answer.children}
    if not question.children or any(c.label not in by_label for c in question.children):
        return ()
    if any(
        len(join_lines(_span_lines(c.all_lines()))) < MIN_QUESTION_CHARS for c in question.children
    ):
        return ()  # labels on short list entries ("(i) Do Nothing."), not sub-questions
    # A part label printed again inside the answer (an inner list "(a) ... (b) ..." within
    # part (a)'s answer) makes the split ambiguous: keep the question whole (B2 audit).
    labels = {child.label for child in question.children}
    if any(
        (match := LABEL.match(line.text.strip())) and f"({match.group(1)})" in labels
        for line in answer.all_lines()
    ):
        return ()
    items = []
    for child in question.children:
        reply = by_label[child.label]
        grand = _part_items(child, reply)
        items.append(
            _item(
                "question",
                child.label,
                child.all_lines(),
                None if grand else reply.all_lines(),
                children=grand,
            )
        )
    return tuple(items)


def build_question(
    label: str, question: Question, answer: list[Line] | None
) -> ExtractedItem | None:
    """A descriptive question, split into parts where question and answer agree."""
    if not _span_lines(question.lines):
        return None
    tree = parse_parts(question.lines)
    children = _part_items(tree, parse_parts(answer) if answer else None)
    meta = {"printed": question.number} | ({"topic": question.topic} if question.topic else {})
    return _item(
        "question",
        label,
        question.lines,
        None if children else answer,
        children=children,
        meta=meta,
    )


def build_mcq(
    label: str, question: Question, answer: list[Line] | None, table: tuple[str, Line] | None
) -> ExtractedItem:
    split = _options(question.lines)
    assert split is not None
    stem, groups = split
    key = table[0] if table else _key_of(answer or [])
    warnings = () if key else ("no MCQ key found in the answers",)
    meta = {"printed": question.number} | ({"topic": question.topic} if question.topic else {})
    item = _item(
        "mcq",
        label,
        question.lines,
        answer,
        mcq_options=tuple(_option_text(group) for group in groups),
        mcq_key=key,
        warnings=warnings,
        meta=meta,
    )
    # question_text is the stem without the options
    kept = _span_lines(stem)
    text, marks = split_marks(join_lines(kept)) if kept else ("", None)
    update: dict[str, object] = {
        "question_text": drop_option_heading(text),
        "marks": marks or item.marks,
    }
    if table and item.answer is None:
        # A key-table key links to the table's page (no answer text: the row holds other
        # questions' keys too) (B2 audit).
        update["answer"] = span_of([table[1]], "primary")
    return item.model_copy(update=update)


def build_roman_set(
    label: str, question: Question, answer: list[Line] | None
) -> ExtractedItem | None:
    """Paper 2: a numbered question holding facts and MCQs "I." ... "V."."""
    split = _roman_mcqs(question.lines)
    if split is None:
        return None
    facts, parts = split
    keys: dict[str, tuple[str, Line]] = {}
    for line in answer or []:
        match = SUB_KEY.match(line.text.strip())
        if match:
            keys[match.group(1)] = (match.group(2).upper(), line)
    children = []
    for roman, lines in parts:
        stem, groups = _options(lines) or ([], [])
        found = keys.get(roman)
        child = _item(
            "mcq",
            f"({roman.lower()})",
            lines,
            [_with_text(found[1], found[1].text.strip())] if found else None,
            mcq_options=tuple(_option_text(group) for group in groups),
            mcq_key=found[0] if found else None,
            meta={"printed": roman},
        )
        stem_text = drop_option_heading(join_lines(_span_lines(stem)))
        children.append(child.model_copy(update={"question_text": stem_text}))
    meta = {"printed": question.number} | ({"topic": question.topic} if question.topic else {})
    item = _item("case_scenario", label, question.lines, None, children=tuple(children), meta=meta)
    return item.model_copy(update={"question_text": join_lines(_span_lines(facts))})


def _is_mcq(question: Question, answers: Answers) -> bool:
    if question.section == "descriptive" or _options(question.lines) is None:
        return False
    if question.section == "mcq" or question.number in answers.table_keys:
        return True
    answer = answers.by_number.get(question.number)
    if not answer:
        return True  # options and no answer to say otherwise
    if _key_of(answer) is None:
        return False
    # A descriptive answer to parts (a)-(d) labels several of them.
    return len(_labelled_answer_parts(answer) & {"(a)", "(b)", "(c)", "(d)"}) < 2


def _or_split(question: Question) -> list[list[Line]]:
    """Whole-question alternatives separated by a centred "OR" line."""
    groups: list[list[Line]] = [[]]
    for line in question.lines:
        if line.text.strip() == "OR":
            groups.append([])
        else:
            groups[-1].append(line)
    return groups


def _or_split_lines(lines: Sequence[Line] | None) -> list[list[Line]]:
    groups: list[list[Line]] = [[]]
    for line in lines or []:
        if line.text.strip() == "OR":
            groups.append([])
        else:
            groups[-1].append(line)
    return groups


def extract_rtp(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    lines = content_lines(pages["primary"])
    q_at = next(
        (
            i
            for i, ln in enumerate(lines)
            if QUESTIONS_HEAD.match(ln.text.strip()) and (ln.size >= 12 or ln.bold)
        ),
        None,
    )
    a_at = next(
        (
            i
            for i, ln in enumerate(lines)
            if q_at is not None
            and i > q_at
            and ANSWERS_HEAD.match(ln.text.strip())
            and (ln.size >= 12 or ln.bold)
        ),
        None,
    )
    if q_at is None or a_at is None:
        return ExtractionResult(
            unit_key=unit.key,
            extractor=NAME,
            version=VERSION,
            outcome="failed",
            note="failed: no QUESTIONS / SUGGESTED ANSWERS headings found",
        )
    q_lines, a_lines = lines[q_at + 1 : a_at], lines[a_at + 1 :]
    dotted = any(re.match(r"^1\.1\s+[A-Za-z]", ln.text.strip()) for ln in q_lines)

    entries = segment_questions(q_lines, dotted)
    questions = [e for e in entries if isinstance(e, Question)]
    answers = segment_answers(a_lines, [q.number for q in questions], dotted)

    items: list[ExtractedItem] = []
    open_cs: Scenario | None = None
    cs_children: dict[str, list[ExtractedItem]] = {}
    cs_range: dict[str, tuple[int, int]] = {}
    cs_closed: set[str] = set()
    order: list[str | ExtractedItem] = []  # top level in order: CS labels or items

    for entry in entries:
        if isinstance(entry, Scenario):
            open_cs = entry
            cs_children[entry.label] = []
            order.append(entry.label)
            found = RANGE.search(" ".join(ln.text for ln in entry.lines))
            if found:
                cs_range[entry.label] = (int(found.group(1)), int(found.group(2)))
            continue
        if isinstance(entry, Heading):
            if not dotted:
                open_cs = None
            continue
        q = entry
        answer = answers.by_number.get(q.number)
        mcq = _is_mcq(q, answers)
        table = answers.table_keys.get(q.number)
        member: Scenario | None = None
        if open_cs is not None:
            if dotted:
                member = open_cs if open_cs.major == int(q.number.split(".")[0]) else None
            elif open_cs.label in cs_range:
                low, high = cs_range[open_cs.label]
                member = open_cs if low <= int(q.number) <= high else None
            elif mcq and open_cs.label not in cs_closed:
                member = open_cs
            if member is None and not dotted:
                cs_closed.add(open_cs.label)
        if dotted:
            local = q.number.split(".")[1]
            label = f"MCQ {local}" if mcq else f"Q{local}"
        else:
            label = f"MCQ {q.number}" if mcq else f"Q{q.number}"
        built: list[ExtractedItem] = []
        if mcq:
            built.append(build_mcq(label, q, answer, table))
        else:
            roman = build_roman_set(label, q, answer)
            if roman is not None:
                built.append(roman)
            else:
                q_groups = _or_split(q)
                a_groups = _or_split_lines(answer)
                if len(q_groups) > 1:
                    for k, lines_k in enumerate(q_groups):
                        alt = replace(q, lines=lines_k)
                        a_k = a_groups[k] if len(a_groups) == len(q_groups) else answer
                        one = build_question(label + (" alt" if k else ""), alt, a_k)
                        if one is not None:
                            built.append(one.model_copy(update={"or_group": label}))
                else:
                    one = build_question(label, q, answer)
                    if one is not None:
                        built.append(one)
        if q.number in answers.printed_as:
            note = f"answer printed under number {answers.printed_as[q.number]}"
            built = [b.model_copy(update={"warnings": (*b.warnings, note)}) for b in built]
        if member is not None:
            cs_children[member.label] += built
        else:
            order += built

    scenarios = {e.label: e for e in entries if isinstance(e, Scenario)}
    for entry_or_label in order:
        if isinstance(entry_or_label, ExtractedItem):
            items.append(entry_or_label)
            continue
        cs = scenarios[entry_or_label]
        children = tuple(cs_children[cs.label])
        facts = _span_lines(cs.lines)
        if not facts:
            items += children
            continue
        warnings = () if cs.printed else ("case scenario heading not printed; label inferred",)
        items.append(
            _item("case_scenario", cs.label, facts, None, children=children, warnings=warnings)
        )

    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        items=tuple(items),
        expects_answers=True,
        marks_required=False,
        max_marks=None,
    )


EXTRACTORS = {"rtp": extract_rtp}
