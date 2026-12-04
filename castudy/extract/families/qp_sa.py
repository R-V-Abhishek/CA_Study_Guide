"""QP + SA family: items from the per-paper Suggested Answers, cross-checked with the scanned QP.

The SA reprints every question with its answer (S2), so items live on the SA ("primary").
Layouts (May 2024 - May 2026):
- Papers 1-5: optional "PART - I" with case scenarios ("Integrated Case Study - I", ...)
  holding MCQs "1." with options "(A)".."(D)" (or "A."), then a key table ("1.   (A)",
  "1. Option C", "1. Option (D): text") at the end of Part I; then "PART - II" with
  "Question N" headings, each question (parts (a), sub-parts (i), marks) followed by one
  "Answer". Numbering restarts in Part II, hence the `MCQ n` / `Qn` labels. May 2024 SAs
  hold Part II only, like their QPs (70 marks).
- Paper 6: "CASE STUDY - n" (facts, then questions n.1..n.8: MCQs, then descriptive) and
  "ANSWER TO CASE STUDY n"; any four of the five case studies.
- Some SAs end with examiner's comments: nothing after that heading becomes an item.

The OCR'd question paper ("qp") is only a cross-check: each item gets the QP pages its text
matches (word shingles) as `item.qp`, with `meta["qp_similarity"]`.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal

from castudy.extract.models import (
    ChoiceGroup,
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
    ItemKind,
    PageSpan,
)
from castudy.extract.pages import Line, PageText
from castudy.extract.text import blocks_of, drop_option_heading, span_of

NAME = "qp_sa"
VERSION = "3"

Pages = Mapping[str, Sequence[PageText]]

# ------------------------------------------------------------------------- patterns

PAGE_NO = re.compile(r"^\d{1,3}$")
COPYRIGHT = re.compile(r"^©\s*The Institute of Chartered Accountants", re.I)
SECTION_HEAD = re.compile(r"^(?:Descriptive|Multiple[- ]Choice)\s+Questions?\s*:?$", re.I)
EXAMINERS = re.compile(r"^EXAMINERS?['’]?\s+COMMENTS\b", re.I)
PART_TWO = re.compile(r"^PART\s*[-–:]?\s*(?:II|2)\b\W*(?:descriptive.*)?$", re.I)
CASE_HEAD = re.compile(
    r"^(?:Integrated\s+)?(?:Case\s*)?(?:Study|Scenario)\s*[-–:]*\s*([IVX]+|\d+)\s*:?\s*$", re.I
)
P6_CASE = re.compile(r"^CASE\s*STUDY\s*[-–]?\s*(\d+)\s*$")
P6_ANSWER = re.compile(r"^ANSWER\s+TO\s+CASE\s+STUDY\s*[-–]?\s*(\d+)\s*$")
KEY_HEAD = re.compile(
    r"^(?:answers?\s+keys?|answer\s+to\s+part\s*[-–]?\s*i\b.*|mcq\s+no\.?\s+correct\s+option)\s*$",
    re.I,
)
QUESTION_HEAD = re.compile(r"^Questions?\s+(\d{1,2})\s*$")
ANSWER_HEAD = re.compile(r"^Answers?\s*:?\s*$")
# "(14 Marks)", "(5 x 2 = 10 Marks)", "(3 + 3 = 6 Marks)", "(2Marks)", "(5 Mark)".
MARKS = re.compile(
    r"\(\s*(?:(\d+)\s*[x×]\s*(\d+(?:\.\d+)?)\s*=\s*|[\d.\s+]+=\s*)?(\d+(?:\.\d+)?)\s*Marks?\s*\)"
    r"\s*\.?\s*$",
    re.I,
)
RANGE = re.compile(r"(\d{1,2})\s*(?:to|–|-)\s*(\d{1,2})\b")
OPTION_LABEL = re.compile(r"^(?:\([A-D]\)|[A-D][.)]?)\s+")
KEY_IN_ROW = re.compile(r"\(([A-D])\)|\bOption\s*\(?([A-D])\b\)?|^([A-D])\.?$")
NO_KEY = re.compile(r"no\s+correct\s+option", re.I)
OR_LINE = re.compile(r"^\(?(?:OR|Or)\)?$")
LEAD_WORD = re.compile(r"^(?:EITHER|Either|\(?(?:OR|Or)\)?|Alternative(?:\s+Answer)?)(?!\w)\s*")
NUMBER_WORD = r"(one|two|three|four|five|six|[1-6])"
CHOICE = re.compile(
    rf"any\s+{NUMBER_WORD}\s+(?:case\s+study\s+)?(?:questions?\s+)?(?:out\s+of|from)\s+"
    rf"(?:the\s+)?(?:remaining\s+)?{NUMBER_WORD}\b",
    re.I,
)
SUB_CHOICE = re.compile(
    rf"any\s+{NUMBER_WORD}\s+(?:out\s+)?of\s+the\s+following\s+{NUMBER_WORD}\s+sub-?\s*parts",
    re.I,
)
COMPULSORY = re.compile(r"Question\s+No\.?\s*(\d+)\s+(?:which\s+)?is\s+compulsory", re.I)
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
LETTERS = tuple("abcdefghijklmn")
ROMANS = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")
ROMAN_UPPER = tuple(r.upper() for r in ROMANS)
LEVELS = {"letter": LETTERS, "roman": ROMANS, "upper": tuple("ABCDEFGH")}

SAME_X = 4.0  # labels of one level align within this many points
DEEPER_X = 26.0  # a label may sit at most this far right of its level's first label
CENTERED_X = 60.0  # an "OR" line this far right of the text margin is a separator

# ---------------------------------------------------------------------------- lines


def clean_lines(pages: Sequence[PageText]) -> list[Line]:
    """Body lines without bare page numbers or the copyright footer, cut before any
    examiner's comments (those pages are page text only)."""
    found: list[Line] = []
    for page in pages:
        body = [
            line
            for line in page.body
            if not COPYRIGHT.match(line.text.strip()) and not SECTION_HEAD.match(line.text.strip())
        ]
        while body and PAGE_NO.match(body[-1].text.strip()):
            body.pop()
        found += body
    for i, line in enumerate(found):
        if EXAMINERS.match(line.text.strip()):
            return found[:i]
    return found


def x(line: Line) -> float:
    return line.bbox[0]


def txt(line: Line) -> str:
    return line.text.strip()


def retext(line: Line, new: str) -> Line:
    return replace(line, text=new)


def cut_first(lines: Sequence[Line], pattern: re.Pattern[str]) -> list[Line]:
    """The lines with `pattern` removed from the start of the first one."""
    if not lines:
        return []
    return [retext(lines[0], pattern.sub("", txt(lines[0]), count=1)), *lines[1:]]


def join(lines: Sequence[Line]) -> str:
    return "\n".join(t for line in lines if (t := line.text.strip())).strip()


def marks_note(raw: str) -> tuple[str, Decimal | None, Decimal | None]:
    """(text without a trailing marks note, total, per-item marks of an "n x m" note)."""
    match = MARKS.search(raw)
    if not match:
        return raw, None, None
    each = Decimal(match.group(2)) if match.group(1) else None
    return raw[: match.start()].rstrip(), Decimal(match.group(3)), each


def without_marks(lines: Sequence[Line]) -> tuple[list[Line], Decimal | None, Decimal | None]:
    """Lines with the marks note cut from the end of the last line.

    When the last line has none, the only line with a marks note is used (a note or a
    table may follow the marks: "* In the question paper ..."); text after it is kept.
    """
    marked = [i for i, line in enumerate(lines) if MARKS.search(line.text)]
    if not marked or (marked[-1] != len(lines) - 1 and len(marked) > 1):
        return list(lines), None, None
    at = marked[-1]
    if any(re.match(r"^\([a-z]{1,4}\)\s", txt(line)) for line in lines[at + 1 :]):
        return list(lines), None, None  # a labelled part after the note has no marks
    rest, total, each = marks_note(lines[at].text)
    return [*lines[:at], retext(lines[at], rest), *lines[at + 1 :]], total, each


def label_re(label: str) -> re.Pattern[str]:
    return re.compile(rf"^\({re.escape(label)}\)\s*")


def segments(lines: Sequence[Line], starts: Sequence[int]) -> list[list[Line]]:
    ends = [*starts[1:], len(lines)]
    return [list(lines[a:b]) for a, b in zip(starts, ends, strict=True)]


# ---------------------------------------------------------------------- the item tree


@dataclass
class Node:
    kind: ItemKind
    number: str
    q_lines: list[Line]
    question_text: str
    a_lines: list[Line] = field(default_factory=list)
    answer_text: str | None = None
    marks: Decimal | None = None
    options: tuple[str, ...] | None = None
    key: str | None = None
    or_group: str | None = None
    children: list["Node"] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, object] = field(default_factory=dict)
    qp: PageSpan | None = None
    choices: tuple[ChoiceGroup, ...] = ()

    def walk(self) -> list["Node"]:
        return [self, *(n for child in self.children for n in child.walk())]

    def to_item(self) -> ExtractedItem:
        q_lines = [line for line in self.q_lines if txt(line)]
        a_lines = [line for line in self.a_lines if txt(line)]
        return ExtractedItem(
            kind=self.kind,
            number=self.number,
            question=span_of(q_lines),
            answer=span_of(a_lines) if a_lines else None,
            qp=self.qp,
            marks=self.marks,
            question_text=self.question_text,
            answer_text=self.answer_text,
            mcq_options=self.options,
            mcq_key=self.key,
            or_group=self.or_group,
            children=tuple(child.to_item() for child in self.children),
            choices=self.choices,
            blocks=blocks_of(q_lines) + (blocks_of(a_lines) if a_lines else ()),
            warnings=tuple(self.warnings),
            meta=dict(self.meta),
        )


# --------------------------------------------------------------- descriptive questions


def scan_labels(lines: Sequence[Line], labels: Sequence[str], *, strict: bool) -> list[int]:
    """Line indexes starting each of `labels` in order (stops at the first one missing).

    The first label fixes the level's x; later ones align with it (strict) or sit at most
    DEEPER_X to its right.
    """
    found: list[int] = []
    ref_x: float | None = None
    start = 0
    for label in labels:
        pattern = label_re(label)
        hit = None
        for i in range(start, len(lines)):
            if not pattern.match(txt(lines[i])):
                continue
            if ref_x is not None:
                gap = x(lines[i]) - ref_x
                if gap > DEEPER_X or (strict and abs(gap) > SAME_X):
                    continue
            hit = i
            break
        if hit is None:
            break
        ref_x = x(lines[hit]) if ref_x is None else ref_x
        found.append(hit)
        start = hit + 1
    return found


def split_or(lines: list[Line]) -> list[list[Line]]:
    """Question alternatives: split at centered lines reading just "OR"."""
    if not lines:
        return [lines]
    margin = min(x(line) for line in lines)
    cuts = [
        i for i, ln in enumerate(lines) if OR_LINE.match(txt(ln)) and x(ln) > margin + CENTERED_X
    ]
    starts = [0, *[c + 1 for c in cuts]]
    ends = [*cuts, len(lines)]
    return [lines[a:b] for a, b in zip(starts, ends, strict=True) if lines[a:b]]


def split_answer_or(lines: list[Line], label: str, n: int) -> list[list[Line]] | None:
    """Answer alternatives: "(c) Or ..." lines, else an "OR" line followed by "(c)"."""
    labelled_or = re.compile(
        rf"^\({re.escape(label)}\)\s*(?:\(?(?:OR|Or)\)?|Alternative(?:\s+Answer)?)(?!\w)"
    )
    cuts = [i for i, line in enumerate(lines) if i and labelled_or.match(txt(line))]
    if len(cuts) == n - 1:
        return segments(lines, [0, *cuts])
    cuts = [
        i
        for i, line in enumerate(lines[:-1])
        if OR_LINE.match(txt(line)) and label_re(label).match(txt(lines[i + 1]))
    ]
    if len(cuts) != n - 1:
        # Centered "Or" lines alone, when there are exactly as many as needed.
        margin = min((x(line) for line in lines), default=0.0)
        cuts = [
            i
            for i, line in enumerate(lines)
            if OR_LINE.match(txt(line)) and x(line) > margin + CENTERED_X
        ]
    if len(cuts) == n - 1:
        starts = [0, *[c + 1 for c in cuts]]
        return [lines[a:b] for a, b in zip(starts, [*cuts, len(lines)], strict=True)]
    return None


def strip_part_label(lines: Sequence[Line], label: str) -> list[Line]:
    """Cut "(c)" and a following "EITHER"/"OR" from the first line."""
    return cut_first(cut_first(lines, label_re(label)), LEAD_WORD)


def question_node(
    number: str, q: list[Line], a: list[Line], path: str, levels: Sequence[str]
) -> Node:
    """A descriptive question or part; `q` and `a` start after their own labels.

    It splits into labelled parts ((a).. then (i)..) only when every part carries its own
    marks note, so data lists such as "(a) .. (h)" before one "(14 Marks)" stay text.
    Labels aligned with the first one are tried before slightly indented ones, so a list
    "(a).. (e)" nested in part (b) does not pass for parts (c)..
    """
    for level, strict in ((lv, s) for lv in levels for s in (True, False)):
        labels = LEVELS[level]
        starts = scan_labels(q, labels, strict=strict)
        if len(starts) < 2:
            continue
        parts = segments(q, starts)
        # Every part carries its marks (a note or shared data may follow them).
        if not all(any(MARKS.search(line.text) for line in part) for part in parts):
            continue
        sub_levels = {"letter": ("roman", "upper"), "roman": ("upper",)}.get(level, ())
        node = parent_node(number, q, a, path, labels[: len(parts)], parts, sub_levels)
        node.choices = sub_choices(join(q[: starts[0]]), [c.number for c in node.children])
        return node
    body, marks, _ = without_marks(q)
    node = Node(
        kind="question",
        number=number,
        q_lines=q,
        question_text=join(body),
        a_lines=a,
        answer_text=join(a) or None,
        marks=marks,
    )
    notes = [str(marks_note(line.text)[1]) for line in q if MARKS.search(line.text)]
    if len(notes) > 1:
        # Unlabelled sub-questions or a source slip: a person decides the marks.
        node.marks = None
        node.warnings.append(f"several marks notes without part labels: {notes}")
    return node


def sub_choices(preamble: str, numbers: Sequence[str]) -> tuple[ChoiceGroup, ...]:
    """ "Answer any two out of the following three sub-parts" printed before the parts."""
    match = SUB_CHOICE.search(re.sub(r"\s+", " ", preamble))
    if not match:
        return ()
    pick, of = (NUMBERS.get(g.lower()) or int(g) for g in match.groups())
    if len(numbers) != of or pick >= of:
        return ()
    return (ChoiceGroup(numbers=tuple(numbers), pick=pick),)


def parent_node(
    number: str,
    q: list[Line],
    a: list[Line],
    path: str,
    labels: Sequence[str],
    parts: list[list[Line]],
    sub_levels: Sequence[str],
) -> Node:
    node = Node(kind="question", number=number, q_lines=q, question_text=join(q), a_lines=a)
    starts = scan_labels(a, labels, strict=True)
    if len(starts) < len(labels):
        starts = scan_labels(a, labels, strict=False)
    if len(starts) == len(labels):
        answers = segments(a, starts)
        if starts[0] > 0 and join(a[: starts[0]]):
            node.meta["answer_preamble"] = join(a[: starts[0]])
    else:
        node.warnings.append(f"answer parts {list(labels)} not all found; answer kept whole")
        node.answer_text = join(a) or None
        answers = [[] for _ in labels]
    for label, part, answer in zip(labels, parts, answers, strict=True):
        child_path = f"{path}({label})"
        alternatives = split_or(part)
        if len(alternatives) == 1:
            node.children.append(
                question_node(
                    f"({label})",
                    strip_part_label(part, label),
                    strip_part_label(answer, label),
                    child_path,
                    sub_levels,
                )
            )
            continue
        shared = next(
            (
                marks_note(line.text)[1]
                for alt in reversed(alternatives)
                for line in reversed(alt)
                if MARKS.search(line.text)
            ),
            None,
        )
        a_alts = split_answer_or(answer, label, len(alternatives)) if answer else None
        if answer and a_alts is None:
            node.warnings.append(f"({label}): answers to the OR alternatives not found")
        for k, alt in enumerate(alternatives):
            alt_answer = a_alts[k] if a_alts else (answer if k == 0 else [])
            name = f"({label})" if k == 0 else f"({label}) alt" + (str(k) if k > 1 else "")
            child = question_node(
                name,
                strip_part_label(alt, label),
                strip_part_label(alt_answer, label),
                child_path,
                sub_levels,
            )
            child.or_group = child_path
            if child.marks is None and not child.children:
                child.marks = shared
            node.children.append(child)
    return node


# ------------------------------------------------------------------------------ MCQs


def option_starts(lines: Sequence[Line]) -> list[int] | None:
    """Indexes of the lines starting options A-D ("(A) ", "A. ", "A "), or None."""
    found: list[int] = []
    for i, line in enumerate(lines):
        if len(found) == 4:
            break
        letter = "ABCD"[len(found)]
        if i > 0 and re.match(rf"^(?:\({letter}\)|{letter}[.)]?)\s+\S", txt(line)):
            found.append(i)
    return found if len(found) == 4 else None


def mcq_node(number: str, lines: list[Line], label: re.Pattern[str]) -> Node | None:
    """An MCQ: stem lines, then four options; the marks note ends option D."""
    starts = option_starts(lines)
    if starts is None:
        return None
    stem = cut_first(lines[: starts[0]], label)
    options: list[str] = []
    marks = each = None
    for k, part in enumerate(segments(lines, starts)):
        part = cut_first(part, OPTION_LABEL)
        if k == 3:
            # Option D ends at its marks note; a heading may follow ("Descriptive Questions").
            marked = [i for i, line in enumerate(part) if MARKS.search(line.text)]
            if marked:
                lines = lines[: starts[3] + marked[-1] + 1]
                part = part[: marked[-1] + 1]
            part, marks, each = without_marks(part)
        options.append(" ".join(t for line in part if (t := txt(line))))
    node = Node(
        kind="mcq",
        number=number,
        q_lines=lines,
        question_text=drop_option_heading(join(stem)),
        options=tuple(options),
        marks=each if each is not None else marks,
    )
    if each is not None:
        node.meta["group_marks_each"] = str(each)
    return node


def key_of(row: str) -> tuple[str | None, list[str]]:
    """The key letter of an answer row, and every letter it accepts: "(C) or (D)",
    "(A/C)", "Either Option (C) .. Or Option (A)"."""
    lines = row.split("\n")
    if NO_KEY.search(lines[0]):
        return None, []
    head = re.sub(r"\(([A-D])/([A-D])\)", r"(\1) (\2)", lines[0].split(":")[0])
    letters = [next(g for g in m.groups() if g) for m in KEY_IN_ROW.finditer(head)]
    if not letters:  # "Option: (C) Statement (ii) and (iii)"
        letters = [next(g for g in m.groups() if g) for m in KEY_IN_ROW.finditer(lines[0])][:1]
    for line in lines[1:]:
        if re.match(r"^Or\s+Option\b", line.strip()):
            letters += [next(g for g in m.groups() if g) for m in KEY_IN_ROW.finditer(line)][:1]
    return (letters[0] if letters else None), letters


# ----------------------------------------------------------------------- Part I MCQs


@dataclass
class Case:
    node: Node
    facts: list[Line] = field(default_factory=list)
    range_end: int | None = None
    each: Decimal | None = None


def key_row(cell: str) -> re.Match[str] | None:
    """A key row "n. text"; without the dot only when it names an option ("15   B"), so
    footnotes under the table ("2 Read as ...") are not rows."""
    match = re.match(r"^(\d{1,2})(\.\s*|\s+)(\S.*)$", cell.strip())
    if match is None or "." in match.group(2):
        return match
    rest = match.group(3)
    return match if KEY_IN_ROW.search(rest.split(":")[0]) or NO_KEY.search(rest) else None


def parse_keys(lines: Sequence[Line]) -> dict[int, tuple[str, list[Line]]]:
    """Key rows "n. ..." (one or more per printed row) → (row text, lines)."""
    rows: dict[int, tuple[list[str], list[Line]]] = {}
    current: int | None = None
    for line in lines:
        cells = re.split(r"\s{3}(?=\d{1,2}\.?\s)", txt(line))
        starts = [key_row(cell) for cell in cells]
        if starts and all(m and int(m.group(1)) not in rows for m in starts):
            for m in starts:
                if m is not None:
                    current = int(m.group(1))
                    rows[current] = ([m.group(3)], [line])
            continue
        if current is not None and not KEY_HEAD.match(txt(line)):
            rows[current][0].append(txt(line))
            rows[current][1].append(line)
    return {n: ("\n".join(t).strip(), ls) for n, (t, ls) in rows.items()}


def parse_part_one(lines: list[Line]) -> tuple[list[Node], list[str]]:
    """Case scenarios with their MCQs, standalone MCQs, and the key table."""
    key_at = next((i for i, ln in enumerate(lines) if KEY_HEAD.match(txt(ln))), len(lines))
    body, key_lines = lines[:key_at], lines[key_at:]
    notes: list[str] = []
    top: list[Node] = []
    cases: list[Case] = []
    mcqs: list[tuple[Node, Case | None]] = []
    case: Case | None = None
    mcq_lines: list[Line] | None = None
    mcq_no = 0
    expect = 1
    roman = any((m := CASE_HEAD.match(txt(ln))) and not m.group(1).isdigit() for ln in body)

    def close_mcq() -> None:
        nonlocal mcq_lines
        if mcq_lines is None:
            return
        node = mcq_node(f"MCQ {mcq_no}", mcq_lines, re.compile(rf"^{mcq_no}\.\s*"))
        if node is None:
            node = Node("mcq", f"MCQ {mcq_no}", mcq_lines, join(mcq_lines))
            node.warnings.append("options (A)-(D) not found")
        mcqs.append((node, case))
        (case.node.children if case else top).append(node)
        mcq_lines = None

    def is_mcq_start(i: int) -> bool:
        if not re.match(rf"^{expect}\.\s*\S", txt(body[i])):
            return False
        # An MCQ has its options before the next numbered line or heading.
        for line in body[i + 1 :]:
            t = txt(line)
            if re.match(rf"^{expect + 1}\.\s*\S", t) or CASE_HEAD.match(t):
                return False
            if re.match(r"^(?:\(A\)|A[.)]?)\s+\S", t):
                return True
        return False

    for i, line in enumerate(body):
        t = txt(line)
        head = CASE_HEAD.match(t)
        if head:
            close_mcq()
            num = head.group(1)
            label = num.upper()
            if roman and num.isdigit() and 0 < int(num) <= len(ROMAN_UPPER):
                label = ROMAN_UPPER[int(num) - 1]  # "Case Scenario -1" among "- II", "- III"
            node = Node("case_scenario", f"CS {label}", [], "")
            node.meta["heading"] = t
            case = Case(node=node)
            cases.append(case)
            top.append(node)
            continue
        if is_mcq_start(i):
            close_mcq()
            if case is not None and case.range_end is not None and expect > case.range_end:
                case = None
            mcq_no, expect = expect, expect + 1
            mcq_lines = [line]
            continue
        if mcq_lines is not None:
            # After option D, a line back at the stem's margin ends the MCQ.
            starts = option_starts(mcq_lines)
            if starts is None or x(line) >= x(mcq_lines[starts[3]]) - 5:
                mcq_lines.append(line)
                continue
            close_mcq()
        found = RANGE.search(t)
        if case is not None and not case.node.children:
            case.facts.append(line)
            if found and int(found.group(1)) == expect:
                case.range_end = int(found.group(2))
            case.each = marks_note(t)[2] or case.each
        elif found and int(found.group(1)) == expect:
            case = None  # a new group of standalone MCQs ("questions (6 to 8)")
    close_mcq()

    for c in cases:
        c.node.q_lines = c.facts or [line for line in body if txt(line) == c.node.meta["heading"]]
        c.node.question_text = join(c.facts)
        if not c.node.children:
            c.node.warnings.append("case scenario without MCQs")
    # Marks: per MCQ, or "(n x m = t Marks)" at the case head / after the group's last MCQ.
    for idx, (node, case_) in enumerate(mcqs):
        if node.marks is None and case_ is not None and case_.each is not None:
            node.marks = case_.each
        each = node.meta.get("group_marks_each")
        if each is not None:
            for prev, _ in reversed(mcqs[:idx]):
                if prev.marks is not None:
                    break
                prev.marks = Decimal(str(each))
    keys = parse_keys(key_lines)
    if mcqs and not keys:
        notes.append("no MCQ key table found")
    for node, _ in mcqs:
        n = int(node.number.split()[1])
        if n not in keys:
            node.warnings.append("no row in the answer key table")
            continue
        row, row_lines = keys[n]
        node.a_lines = row_lines
        node.answer_text = row or None
        node.key, accepted = key_of(row)
        if len(accepted) > 1:
            node.warnings.append(f"the key accepts several options: {', '.join(accepted)}")
        if node.key is None:
            node.warnings.append(f"the key row gives no option: {row[:60]!r}")
    return top, notes


# --------------------------------------------------------------------- Part II


def parse_part_two(lines: list[Line]) -> list[Node]:
    heads = [i for i, ln in enumerate(lines) if QUESTION_HEAD.match(txt(ln))]
    nodes: list[Node] = []
    for j, start in enumerate(heads):
        end = heads[j + 1] if j + 1 < len(heads) else len(lines)
        block = lines[start + 1 : end]
        head = QUESTION_HEAD.match(txt(lines[start]))
        assert head is not None
        number = f"Q{int(head.group(1))}"
        cut = next((i for i, ln in enumerate(block) if ANSWER_HEAD.match(txt(ln))), None)
        q, a = (block, []) if cut is None else (block[:cut], block[cut + 1 :])
        node = question_node(number, q, a, number, ("letter", "roman"))
        if cut is None:
            node.warnings.append("no Answer heading after the question")
        nodes.append(node)
    return nodes


# ---------------------------------------------------------------- Paper 6 case studies


def numbered(lines: Sequence[Line], n: int) -> list[int]:
    """Line indexes of "n.1", "n.2", ... in order, aligned at one margin."""
    found: list[int] = []
    margin: float | None = None
    for i, line in enumerate(lines):
        k = len(found) + 1
        if re.match(rf"^{n}\.{k}\.?(?:\s|$)", txt(line)) and (
            margin is None or abs(x(line) - margin) <= DEEPER_X
        ):
            margin = x(line) if margin is None else margin
            found.append(i)
    return found


def parse_case_studies(lines: list[Line]) -> tuple[list[Node], list[str]]:
    heads = [i for i, ln in enumerate(lines) if P6_CASE.match(txt(ln))]
    notes: list[str] = []
    nodes: list[Node] = []
    for j, start in enumerate(heads):
        end = heads[j + 1] if j + 1 < len(heads) else len(lines)
        head = P6_CASE.match(txt(lines[start]))
        assert head is not None
        n = int(head.group(1))
        block = lines[start + 1 : end]
        ans_at = next((i for i, ln in enumerate(block) if P6_ANSWER.match(txt(ln))), len(block))
        q_part, a_part = block[:ans_at], block[ans_at + 1 :]
        q_starts, a_starts = numbered(q_part, n), numbered(a_part, n)
        facts = q_part[: q_starts[0]] if q_starts else q_part
        case = Node("case_scenario", f"CS {n}", facts or [lines[start]], join(facts))
        case.meta["heading"] = txt(lines[start])
        nodes.append(case)
        if not q_starts:
            notes.append(f"CS {n}: no questions {n}.1.. found")
            continue
        a_by_k = dict(enumerate(segments(a_part, a_starts), start=1))
        for k, seg in enumerate(segments(q_part, q_starts), start=1):
            label = re.compile(rf"^{n}\.{k}\.?\s*")
            raw_answer = a_by_k.get(k, [])
            answer = cut_first(raw_answer, label)
            mcq = mcq_node(f"MCQ {k}", seg, label)
            if mcq is not None:
                mcq.a_lines = raw_answer
                mcq.answer_text = join(answer) or None
                mcq.key, accepted = key_of(mcq.answer_text or "")
                if mcq.key is None:
                    mcq.warnings.append(f"the answer gives no option: {join(answer)[:60]!r}")
                elif len(accepted) > 1:
                    mcq.warnings.append(f"the answer accepts several options: {accepted}")
                child = mcq
            else:
                child = question_node(
                    f"Q{k}", cut_first(seg, label), answer, f"CS {n}/Q{k}", ("letter", "roman")
                )
            if k not in a_by_k:
                child.warnings.append(f"answer {n}.{k} not found")
            case.children.append(child)
        # "(5 x 2 = 10 Marks)" after the last MCQ: every MCQ of the case carries 2.
        each = next(
            (c.meta["group_marks_each"] for c in case.children if "group_marks_each" in c.meta),
            None,
        )
        for child in case.children:
            if child.kind == "mcq" and child.marks is None and each is not None:
                child.marks = Decimal(str(each))
    return nodes, notes


# ----------------------------------------------------------------- QP cross-check

SHINGLE = 3
QP_MIN_SHARE = 0.04  # a neighbouring page needs at least this share of the item's shingles
QP_NEIGHBOUR = 0.3  # ... and at least this fraction of the best page's share
QP_MIN_SIMILARITY = 0.30  # below this, the item is not found on the QP
NOT_ON_QP = "not found on the question paper"
QP_PART_ONE_MIN = 0.5  # fewer Part I items than this share on the QP: it has no Part I


def words(raw: str) -> list[str]:
    raw = re.sub(r"([a-z])([A-Z])", r"\1 \2", raw)  # OCR merges such as "ofMr"
    return re.findall(r"[a-z]{2,}", raw.lower())


def shingles(raw: str) -> set[tuple[str, ...]]:
    w = words(raw)
    return {tuple(w[i : i + SHINGLE]) for i in range(len(w) - SHINGLE + 1)}


def match_qp(
    node: Node, qp_pages: dict[int, set[tuple[str, ...]]], window: tuple[int, int] | None
) -> None:
    """Set node.qp and meta["qp_similarity"] from the QP pages sharing its shingles."""
    own = shingles("\n".join([node.question_text, *(node.options or ())]))
    if len(own) < 3 or not qp_pages:
        return
    lo, hi = window or (min(qp_pages), max(qp_pages))
    share = {p: len(own & s) / len(own) for p, s in qp_pages.items() if lo <= p <= hi}
    if not share:
        return
    best = max(share, key=lambda p: (share[p], -p))
    # Long case facts spread over many pages: extend the run while a neighbour holds a
    # fair part of what the best page holds.
    floor = max(QP_MIN_SHARE, QP_NEIGHBOUR * share[best])
    start = end = best
    while share.get(start - 1, 0.0) >= floor:
        start -= 1
    while share.get(end + 1, 0.0) >= floor:
        end += 1
    union = set().union(*(qp_pages[p] for p in range(start, end + 1)))
    similarity = round(len(own & union) / len(own), 3)
    node.meta["qp_similarity"] = similarity
    if similarity < QP_MIN_SIMILARITY:
        node.warnings.append(f"{NOT_ON_QP} (similarity {similarity})")
        return
    node.qp = PageSpan(doc="qp", start=start, end=end)


def cross_check(nodes: Sequence[Node], qp: Sequence[PageText]) -> None:
    qp_pages = {page.page_no: shingles(page.text) for page in qp}
    last = max(qp_pages, default=0)
    for node in nodes:
        match_qp(node, qp_pages, None)
        # Parts and MCQs follow their stem or case facts.
        window = (node.qp.start - 1, last) if node.qp else None
        for child in node.walk()[1:]:
            match_qp(child, qp_pages, window)
        spans = [n.qp for n in node.walk() if n.qp is not None]
        if node.qp is not None:
            # The top-level item's QP pages cover its children's.
            node.qp = PageSpan(
                doc="qp", start=min(s.start for s in spans), end=max(s.end for s in spans)
            )


# --------------------------------------------------------------------- the extractor


def choice_groups(full: str, numbers: Sequence[str], p6: bool) -> tuple[ChoiceGroup, ...]:
    """ "Answer any four questions out of the remaining five" (or "any four case study
    questions out of five") as printed in the SA's instructions."""
    match = CHOICE.search(full)
    if not match:
        return ()
    pick, of = (NUMBERS.get(g.lower()) or int(g) for g in match.groups())
    if p6:
        group = tuple(n for n in numbers if n.startswith("CS "))
    else:
        compulsory = {f"Q{m}" for m in COMPULSORY.findall(full)}
        group = tuple(n for n in numbers if n.startswith("Q") and n not in compulsory)
    if len(group) != of:
        return ()
    return (ChoiceGroup(numbers=group, pick=pick),)


def extract(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    lines = clean_lines(pages["primary"])
    full = re.sub(r"\s+", " ", " ".join(txt(line) for line in lines))
    notes: list[str] = []
    p6 = sum(bool(P6_CASE.match(txt(ln))) for ln in lines) >= 2
    if p6:
        nodes, notes = parse_case_studies(lines)
        max_marks = Decimal(100)
    else:
        two = next((i for i, ln in enumerate(lines) if PART_TWO.match(txt(ln))), None)
        first_q = next((i for i, ln in enumerate(lines) if QUESTION_HEAD.match(txt(ln))), 0)
        split = two if two is not None else first_q
        part_one: list[Node] = []
        if any(KEY_HEAD.match(txt(ln)) or CASE_HEAD.match(txt(ln)) for ln in lines[:split]):
            part_one, notes = parse_part_one(lines[:split])
        nodes = part_one + parse_part_two(lines[split:])
        # Part II alone (May 2024): the QP is Part II only, 70 marks.
        max_marks = Decimal(100) if part_one else Decimal(70)
    if not nodes:
        return ExtractionResult(
            unit_key=unit.key,
            extractor=NAME,
            version=VERSION,
            outcome="failed",
            note="failed: no questions found in the suggested answers",
        )
    if pages.get("qp"):
        cross_check(nodes, pages["qp"])
        part_one_nodes = [
            n for top in nodes if not p6 and not top.number.startswith("Q") for n in top.walk()
        ]
        linked = sum(n.qp is not None for n in part_one_nodes)
        if part_one_nodes and linked < QP_PART_ONE_MIN * len(part_one_nodes):
            # Nov 2024 - Jan 2026: the scanned QP is Part II only (the MCQ booklet is not
            # in the file), so Part I items have no QP pages; the few chance matches go.
            for node in part_one_nodes:
                node.qp = None
                node.warnings = [w for w in node.warnings if not w.startswith(NOT_ON_QP)]
            notes.append("the question paper holds Part II only: Part I items have no QP pages")
    else:
        notes.append("no question paper to cross-check")
    choices = choice_groups(full, [n.number for n in nodes], p6)
    if not choices:
        notes.append("choice instruction not found")
    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        items=tuple(node.to_item() for node in nodes),
        expects_answers=True,
        marks_required=True,
        max_marks=max_marks,
        choices=choices,
        note="; ".join(notes) or None,
    )


EXTRACTORS = {"qp_sa": extract}
