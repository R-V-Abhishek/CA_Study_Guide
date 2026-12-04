"""MTP family: ICAI Mock Test Paper question files paired with their answer files.

Question files (Papers 1-5, 2024-2026):
- a header with "Maximum Marks – 100";
- Division A / Part I: "Case Scenario I" facts followed by MCQs numbered 1..N across the
  scenarios (`MCQ n` children of `CS I`), then possibly standalone MCQs (top-level `MCQ n`),
  options (A)-(D) and a marks note per MCQ or per scenario ("(5 x 2 = 10 Marks)");
- Division B / Part II: numbering restarts at 1 (`Q1`..`Q6`), "Question No. 1 is
  compulsory ... any four from the remaining five" (a ChoiceGroup), parts (a), sub-parts
  (i)/(I), a marks note at the end of each part, "OR" alternatives, and "Answer any two of
  the following three sub-parts" choices inside a part.

Paper 6 files are five case studies (`CS 1`..`CS 5`, any four), each with MCQs and
descriptive questions; see `mtp_p6`.

Answer files mirror the questions: MCQ keys as a two-column table ("1. (B)   13. (C)") or
inline with explanations ("1. Option (b): ..."), then descriptive answers under the same
number/part labels. Answers are paired by number path; answers with no question are
reported as orphans. Corrigenda are linked by persistence; their text is never applied.

Parts become child items only when every sibling carries its own marks note (or has
children that all do); otherwise the labels are lists inside the question text.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from castudy.extract.models import (
    CheckResult,
    ChoiceGroup,
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
    ItemKind,
)
from castudy.extract.pages import Line, PageText
from castudy.extract.text import blocks_of, body_lines, drop_option_heading, span_of

NAME = "mtp"
VERSION = "4"

Pages = Mapping[str, Sequence[PageText]]

ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv"]
WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}

# ------------------------------------------------------------------------------ patterns

MAX_MARKS = re.compile(r"Maximum\s*Marks\s*[-–:]?\s*(\d{2,3})", re.I)
# What may follow a division heading ("PART I – Case Scenario based MCQs", "Division B:"),
# so that "Part I of the First Schedule" or "Division A, working notes ..." do not match.
_HEAD_TAIL = r"(?=\s*(?:$|[-–:(]|DESCRIPTIVE|Case|Multiple|MCQ))"
DIV_A = re.compile(
    rf"^(?:Division\s*[-–]?\s*A{_HEAD_TAIL}|PART\s*[-–]?\s*I{_HEAD_TAIL}|I\.\s+Multiple\s+Choice)",
    re.I,
)
DIV_B = re.compile(
    rf"^(?:Division\s*[-–]?\s*B{_HEAD_TAIL}|PART\s*[-–]?\s*II{_HEAD_TAIL}|II\.\s+Descriptive"
    rf"|Descriptive\s+Questions?\b|ANSWERS?\s+(?:OF|TO)\s+PART\s*[-–]?\s*II\b)",
    re.I,
)
CASE_SCENARIO = re.compile(
    r"^(?:Integrated\s+)?Case\s+Scenario\s*[-–:]?\s*([IVXL]+|\d+)\b\s*(.*)$", re.I
)
RANGE = re.compile(r"(\d{1,2})\s*(?:to|-|–|and)\s*(?:Q\.?\s*|MCQ\.?\s*)?(\d{1,2})\b", re.I)
RANGE_CONTEXT = re.compile(r"MCQ|Q\.|questions?\b", re.I)
# A numbered item at line start: "7.", "7", "Q.7", "Question 7", "Answer 7".
NUMBERED = re.compile(
    r"^(?:(?:Q(?:uestion)?|Ans(?:wer)?)\s*\.?\s*(?:No\.?\s*)?)?(\d{1,2})\s*\.{0,2}(?=\s|$|\()\s*",
    re.I,
)
NOT_A_QUESTION = re.compile(r"^Question\s*No\.?\s*\d+\s+(?:is|which)\b|^Answer\s+Question", re.I)
OPTION = re.compile(r"^\(([A-Da-d])\)\s*")
LABEL = re.compile(r"^\(([a-z]|[ivx]{1,4}|[IVX]{1,4}|[A-Z]|\d{1,2})\)\s*")
OR_LINE = re.compile(r"^OR$", re.I)
EITHER = re.compile(r"^Either\b\s*:?\s*", re.I)
OR_WORD = re.compile(r"^Or\s*$")
EITHER_ONLY = re.compile(r"^Either\s*:?\s*$", re.I)
NUMBER_MARGIN = 40.0  # question numbers sit near the left edge of the text
FOOTNOTE_SHRINK = 1.0  # points smaller than the numbered lines
INDENTS = (10.0, 45.0)
ANSWER_INDENTS = (
    10.0,
    45.0,
    120.0,
)  # label x beyond the text edge: tight, then loose (tables are further)
MARKS_NOTE = re.compile(
    r"[\(\[]\s*(\d{1,2}(?:\.\d+)?)\s*Marks?(?:\s*each)?\s*[\)\]]\s*\.?\s*$", re.I
)
# "(5 x 2 = 10 Marks)", "(2 x 4 = 8 Marks)" (either order), "(6 MCQs x 2 Marks each = 12 Marks)",
# "(2 x 4 marks)" (no total).
GROUP_MARKS = re.compile(
    r"\((?=[^()]*Marks?\s*\))\s*(\d{1,2})\s*(MCQs?|Marks?)?\s*[x×X*]\s*(\d{1,2}(?:\.\d+)?)\s*"
    r"(?:MCQs?|Marks?)?\s*(?:each\s*)?(?:=\s*(\d{1,3})\s*Marks?\s*)?\)\s*\.?\s*$",
    re.I,
)
DEFAULT_MCQ_MARKS = re.compile(r"carry(?:ing)?\s+(\d)\s+marks?\s+each", re.I)
COMPULSORY = re.compile(r"Question\s*No\.?\s*(\d+)\s*(?:is|which\s+is)\s*compulsory", re.I)
ANY_OF_REST = re.compile(
    r"any\s+(\w+)\s+(?:questions?\s+)?(?:out\s+)?(?:of|from)\s+the\s+(?:remaining|rest)", re.I
)
NESTED_CHOICE = re.compile(r"(?:answer|attempt)\s+any\s+(\w+)\b", re.I)
# "5.   Correct Option – Option A – Both ..." (no brackets).
KEY_WORDED = re.compile(r"^(\d{1,2})\.?\s+Correct\s+Option\s*[-–:]\s*Option\s+([A-D])\b", re.I)
# "Total = 5 Marks" printed on its own line after a case scenario's MCQs.
MCQ_NOTE = re.compile(r"^Note\s*:", re.I)  # "Note: Consider ... 2 decimal points"
SECTION_TOTAL = re.compile(r"^Total\s*[=:]\s*\d{1,3}\s*Marks?\.?$", re.I)
# "(1 + 2 + 1 + 2 = 6 Marks)" after a part with several sub-questions.
SUM_MARKS = re.compile(r"\(\s*\d+(?:\s*\+\s*\d+)+\s*=\s*(\d{1,2})\s*Marks?\s*\)\s*\.?\s*$", re.I)
CELL_NUMBER = re.compile(r"^(\d{1,2})\.?\s+(?!\(|Option)")
# "1. (B)", "1 Option (b):", "1.   The correct answer is (c)", "3,   (a)" (a typo for "3.").
KEY = re.compile(
    r"(?:^|(?<=\s))(\d{1,2})\s*[.,]?\s+"
    r"(?:Option\s*|(?:The\s+)?(?:correct\s+)?answer\s+is\s*)?\(([A-Da-d])\)",
    re.I,
)

# ---------------------------------------------------------------------------- structures

Piece = tuple[Line, str]  # a line and the part of its text that belongs to the item


@dataclass
class Node:
    label: str  # stored label: "Q1", "(a)", "MCQ 3", "CS I"
    kind: ItemKind
    pieces: list[Piece]  # question text pieces, own label removed from the first
    src_label: str = ""  # label as printed, for answer matching ("(II)")
    children: list["Node"] = field(default_factory=list)
    marks: Decimal | None = None
    options: list[list[Piece]] | None = None
    stem: list[Piece] | None = None  # MCQ stem pieces (before the options)
    or_group: str | None = None
    answer: list[Piece] | None = None
    answer_text: str | None = None
    key: str | None = None
    pick: int | None = None  # "answer any two of the following" inside this item
    warnings: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


SPLIT_NOTE_HEAD = re.compile(r"\(\s*[\d.]+(?:\s*[x×X*]\s*[\d.]+\s*=\s*[\d.]+)?\s*$")
SPLIT_NOTE_TAIL = re.compile(r"^Marks?\s*\)\.?$", re.I)


def _pieces(lines: Sequence[Line]) -> list[Piece]:
    """Lines as pieces; a marks note broken over two lines ("(2 x 2 = 4" / "Marks)") is
    joined onto the first line."""
    found: list[Piece] = []
    for line in lines:
        text = line.text.strip()
        if found and SPLIT_NOTE_TAIL.match(text) and SPLIT_NOTE_HEAD.search(found[-1][1]):
            found[-1] = (found[-1][0], f"{found[-1][1]} {text}")
            continue
        found.append((line, text))
    return found


def _drop_either(text: str) -> str:
    """Drop the "Either" / "Or" that announce OR alternatives after a part label."""
    return OR_WORD.sub("", EITHER.sub("", text))


def _word_number(word: str) -> int | None:
    word = word.lower()
    return int(word) if word.isdigit() else WORD_NUMBERS.get(word)


GroupNote = tuple[Decimal, Decimal, bool | None]  # factors, and "first factor is the count"


def strip_marks(text: str) -> tuple[str, Decimal | None, GroupNote | None]:
    """Remove a trailing marks note: (text, marks, group note)."""
    group = GROUP_MARKS.search(text)
    if group:
        unit = (group[2] or "").lower()
        first_is_count = (
            True if unit.startswith("mcq") else False if unit.startswith("mark") else None
        )
        note = (Decimal(group[1]), Decimal(group[3]), first_is_count)
        return text[: group.start()].rstrip(), None, note
    match = MARKS_NOTE.search(text) or SUM_MARKS.search(text)
    if match:
        return text[: match.start()].rstrip(), Decimal(match[1]), None
    return text, None, None


def piece_text(pieces: Sequence[Piece]) -> str:
    texts = [strip_marks(text)[0] for _, text in pieces]
    return "\n".join(t for t in texts if t.strip() and not EITHER_ONLY.match(t)).strip()


def body_x(pieces: Sequence[Piece]) -> float:
    """Left edge of an item's text, ignoring its first line (which carries outer labels)."""
    rest = pieces[1:] or pieces
    return min((line.bbox[0] for line, _ in rest), default=0.0)


def group_total(match: re.Match[str]) -> Decimal:
    return Decimal(match[4]) if match[4] else Decimal(match[1]) * Decimal(match[3])


def marks_notes(pieces: Sequence[Piece]) -> list[Decimal]:
    """Marks notes in descriptive text; a group note "(3 x 2 = 6 Marks)" counts its total."""
    found = []
    for _, text in pieces:
        if match := GROUP_MARKS.search(text):
            found.append(group_total(match))
        elif (marks := strip_marks(text)[1]) is not None:
            found.append(marks)
    return found


# ---------------------------------------------------------------------------- labels


def readings(inner: str) -> dict[str, int]:
    """Ordinal readings of a label's inside: letter, roman (any case), digit."""
    found: dict[str, int] = {}
    if inner.isdigit():
        found["digit"] = int(inner)
        return found
    if len(inner) == 1:
        found["letter" if inner.islower() else "upper"] = ord(inner.lower()) - ord("a") + 1
    if inner.lower() in ROMAN:
        found["roman" if inner.islower() else "ROMAN"] = ROMAN.index(inner.lower()) + 1
    return found


def same_label(a: str, b: str) -> bool:
    """'(II)' matches '(ii)', '(b)' matches '(B)'."""
    ra, rb = readings(a.strip("()")), readings(b.strip("()"))

    def fold(r: dict[str, int]) -> set[tuple[str, int]]:
        return {({"upper": "letter", "ROMAN": "roman"}.get(k, k), v) for k, v in r.items()}

    return bool(fold(ra) & fold(rb))


def stored_label(kind: str, inner: str) -> str:
    """Child labels allowed by the contract: upper roman is stored lower case."""
    if kind == "ROMAN":
        return f"({inner.lower()})"
    return f"({inner})"


# ------------------------------------------------------------------- descriptive parts


def split_children(
    pieces: list[Piece], kind: str, indent: float
) -> tuple[list[Piece], list[Node]] | None:
    """Split pieces at labels of one kind running 1, 2, 3 ... (OR alternatives repeat one).

    Returns (stem pieces, children) or None when the kind does not start at 1.
    """
    stem: list[Piece] = []
    children: list[Node] = []
    expected = 1
    after_or = False
    or_index: int | None = None
    min_x = body_x(pieces)
    for line, text in pieces:
        if OR_LINE.match(text):
            after_or = True
            or_index = len(children)
            if children:
                children[-1].pieces.append((line, text))
            else:
                stem.append((line, text))
            continue
        match = LABEL.match(text)
        value = readings(match[1]).get(kind) if match else None
        aligned = line.bbox[0] <= min_x + indent
        inline_or = bool(match and OR_LINE.match(text[match.end() :].strip()))
        if (
            match
            and aligned
            and value is not None
            and (value == expected or ((after_or or inline_or) and value == expected - 1))
        ):
            inner = match[1]
            rest = text[match.end() :]
            label = stored_label(kind, inner)
            alt = value == expected - 1
            if alt:
                count = sum(1 for c in children if c.label.split()[0] == label)
                label = f"{label} alt" if count == 1 else f"{label} alt{count}"
            else:
                expected += 1
            if children and children[-1].pieces and OR_LINE.match(children[-1].pieces[-1][1]):
                children[-1].pieces.pop()  # the OR belongs to neither alternative
            node = Node(
                label=label,
                kind="question",
                pieces=[(line, _drop_either(rest))],
                src_label=f"({inner})",
            )
            if alt:
                node.meta["alt_of"] = children[-1].label.split()[0]
            elif after_or and children:  # "(i) ... OR (ii) ...": alternatives, own labels
                prev = children[-1]
                node.meta["alt_of"] = prev.meta.get("alt_of") or prev.label.split()[0]
            children.append(node)
            after_or = False
            continue
        if after_or and children and or_index == len(children) and not match:
            # An unlabeled alternative after "OR": same label as the previous part.
            prev = children[-1]
            base = prev.label.split()[0]
            count = sum(1 for c in children if c.label.split()[0] == base)
            label = f"{base} alt" if count == 1 else f"{base} alt{count}"
            if prev.pieces and OR_LINE.match(prev.pieces[-1][1]):
                prev.pieces.pop()
            node = Node(label=label, kind="question", pieces=[(line, text)], src_label="")
            node.meta["alt_of"] = base
            children.append(node)
            after_or = False
            continue
        after_or = False
        if EITHER.match(text) and not EITHER.sub("", text).strip():
            continue  # "Either" announcing OR alternatives belongs to no single part
        (children[-1].pieces if children else stem).append((line, text))
    if not children:
        return None
    return stem, children


def has_marks(node: Node) -> bool:
    if node.children:
        return all(has_marks(child) for child in node.children)
    return node.marks is not None


def link_alternatives(parent_path: str, children: list[Node]) -> None:
    """Give OR alternatives a shared or_group; a marks note printed once covers both."""
    for child in children:
        base = child.meta.get("alt_of")
        if not base:
            continue
        group = [c for c in children if c.label == base or c.meta.get("alt_of") == base]
        for member in group:
            member.or_group = f"{parent_path}/{base}"
        marks = [m.marks for m in group if m.marks is not None and not m.children]
        for member in group:
            if member.marks is None and not member.children and marks:
                member.marks = marks[0]


def share_choice_marks(children: list[Node], pick: int) -> None:
    """ "Answer any two of three" ending in "(2 x 4 marks)": each sub-part carries 4."""
    *rest, last = children
    if last.children or any(has_marks(child) or child.children for child in rest):
        return
    group = next((m for _, text in last.pieces if (m := GROUP_MARKS.search(text))), None)
    if group is None or pick not in (int(group[1]), int(Decimal(group[3]))):
        return
    per = Decimal(group[3]) if int(group[1]) == pick else Decimal(group[1])
    for child in children:
        child.marks = per


def build_part(node: Node, path: str) -> Node:
    """Find the node's parts recursively; keep them only when every part has marks."""
    kinds: list[str] = []
    for _, text in node.pieces:
        match = LABEL.match(text)
        if match:
            for kind, value in readings(match[1]).items():
                if value == 1 and kind not in kinds:
                    kinds.append(kind)
    # Tight alignment first: a list "(a) (b) (c)" indented inside part (a) is not a part.
    for indent, kind in ((indent, kind) for indent in INDENTS for kind in kinds):
        split = split_children(node.pieces, kind, indent)
        if split is None:
            continue
        stem, children = split
        if len(children) < 2:
            continue
        for child in children:
            build_part(child, f"{path}/{child.label}")
        link_alternatives(path, children)
        # A stem with its own marks ("Comment. (1 Mark) Also explain: (i) .. (ii) ..")
        # is answered as one leaf, unless its note only repeats the parts' total.
        stem_notes = sum(marks_notes(stem), Decimal(0))
        if stem_notes and stem_notes != sum((nested_marks(c) for c in children), Decimal(0)):
            break
        choice = NESTED_CHOICE.search(piece_text(stem))
        pick = _word_number(choice[1]) if choice else None
        if pick and pick < len(children) and kind in ("roman", "ROMAN"):
            share_choice_marks(children, pick)  # the choices are always sub-parts (i), (ii)
        if all(has_marks(child) for child in children):
            node.children = children
            if pick and pick < len(children):
                node.pick = pick
            break
    if not node.children:
        notes = marks_notes(node.pieces)
        if notes:
            node.marks = sum(notes, Decimal(0))
    return node


def split_numbered(
    pieces: Sequence[Piece], first: int = 1, last: int | None = None
) -> tuple[list[Piece], list[tuple[int, bool, list[Piece]]]]:
    """Split at top-level numbers first, first+1, ... (left-aligned); "OR" + same number = alt.

    Returns (pieces before the first number, [(number, is_alt, pieces)]).
    """
    before: list[Piece] = []
    found: list[tuple[int, bool, list[Piece]]] = []
    expected = first
    base_x: float | None = None
    base_size = 0.0
    left = min((line.bbox[0] for line, _ in pieces), default=0.0)
    after_or = False
    for line, text in pieces:
        if OR_LINE.match(text):
            after_or = True
            (found[-1][2] if found else before).append((line, text))
            continue
        match = NUMBERED.match(text)
        if match and not NOT_A_QUESTION.match(text):
            number = int(match[1])
            # Footnotes ("1 It was held by ...") are left-aligned too, but smaller.
            aligned = line.bbox[0] <= left + NUMBER_MARGIN and (
                base_x is None
                or (line.bbox[0] <= base_x + 12 and line.size >= base_size - FOOTNOTE_SHRINK)
            )
            fresh = number == expected and (last is None or number <= last)
            alt = after_or and found and number == found[-1][0]
            if aligned and (fresh or alt):
                if base_x is None:
                    base_x, base_size = line.bbox[0], line.size
                if found and found[-1][2] and OR_LINE.match(found[-1][2][-1][1]):
                    found[-1][2].pop()
                found.append((number, bool(alt), [(line, text[match.end() :])]))
                if fresh:
                    expected += 1
                after_or = False
                continue
        after_or = False
        (found[-1][2] if found else before).append((line, text))
    return before, found


def build_questions(pieces: list[Piece], first: int = 1) -> list[Node]:
    _, numbered = split_numbered(pieces, first)
    nodes: list[Node] = []
    for number, alt, own in numbered:
        label = f"Q{number}" + (" alt" if alt else "")
        node = Node(label=label, kind="question", pieces=own, src_label=str(number))
        if alt:
            node.or_group = f"Q{number}"
            nodes[-1].or_group = f"Q{number}"
        nodes.append(build_part(node, label))
    return nodes


# ------------------------------------------------------------------------- Division A


def option_cells(text: str) -> list[str]:
    """Cells of a line; "(a) x (b) y (c) z (d) w" on one line splits at each option."""
    if OPTION.match(text):
        letters = "abcd" if text[1].islower() else "ABCD"
        inline = re.split(rf"\s+(?=\([{letters[1:]}]\)\s)", text)
        if [cell[1] for cell in inline] == list(letters[: len(inline)]) and len(inline) > 1:
            return inline
    return text.split("   ") if "   " in text else [text]


def has_options_ahead(pieces: Sequence[Piece], index: int, window: int = 60) -> bool:
    """A numbered line starts an MCQ only if option (A) follows before the next numbered
    line at its indent (facts often hold numbered lists: "1. All amounts are ...")."""
    x = pieces[index][0].bbox[0]
    for line, text in pieces[index + 1 : index + window]:
        if OPTION.match(text) and OPTION.match(text)[1] in "Aa":  # type: ignore[index]
            return True
        if CASE_SCENARIO.match(text) or (NUMBERED.match(text) and line.bbox[0] <= x + 10):
            return False
    return False


@dataclass
class McqState:
    node: Node
    expected_option: int = 0  # index of the next option letter


def build_division_a(pieces: list[Piece], warnings: list[str]) -> list[Node]:
    """Case scenarios with MCQ children, and standalone MCQs."""
    items: list[Node] = []
    scenario: Node | None = None
    scenario_range: tuple[int, int] | None = None
    mcq: McqState | None = None
    expected = 1
    base_x: float | None = None
    default_marks: Decimal | None = None
    unmarked: list[Node] = []  # MCQs waiting for a group marks note

    def close_mcq() -> None:
        nonlocal mcq
        mcq = None

    for index, (line, text) in enumerate(pieces):
        if default_marks is None and (dm := DEFAULT_MCQ_MARKS.search(text)):
            default_marks = Decimal(dm[1])
        cs = CASE_SCENARIO.match(text)
        if cs:
            close_mcq()
            # Some papers mix "Case Scenario 1" and "Case Scenario II": store roman.
            label = ROMAN[int(cs[1]) - 1].upper() if cs[1].isdigit() else cs[1].upper()
            scenario = Node(label=f"CS {label}", kind="case_scenario", pieces=[])
            scenario.meta["heading"] = text
            scenario_range = None
            if rng := RANGE.search(cs[2]):
                scenario_range = (int(rng[1]), int(rng[2]))
            items.append(scenario)
            continue
        match = NUMBERED.match(text)
        if (
            match
            and int(match[1]) == expected
            and (base_x is None or line.bbox[0] <= base_x + 10)
            and has_options_ahead(pieces, index)
        ):
            if base_x is None:
                base_x = line.bbox[0]
            number = int(match[1])
            if scenario is not None and scenario_range and number > scenario_range[1]:
                scenario = None
            node = Node(label=f"MCQ {number}", kind="mcq", pieces=[(line, text[match.end() :])])
            node.stem, node.options = [(line, text[match.end() :])], []
            (scenario.children if scenario is not None else items).append(node)
            mcq = McqState(node)
            expected += 1
            unmarked.append(node)
            continue
        if mcq is None:
            if scenario is not None and not scenario.children:
                scenario.pieces.append((line, text))
                rng = RANGE.search(text) if RANGE_CONTEXT.search(text) else None
                if scenario_range is None and rng:
                    scenario_range = (int(rng[1]), int(rng[2]))
            elif text.strip() and items:
                warnings.append(f"Division A text outside any MCQ: {text[:50]!r}")
            continue
        node = mcq.node
        if SECTION_TOTAL.match(text.strip()):
            continue  # "Total = 5 Marks" after a case's last option (B2 audit)
        node.pieces.append((line, text))
        # A line may hold one or more options ("(a) 10   (b) 20"); split at cell starts.
        cells = option_cells(text)
        assert node.options is not None and node.stem is not None
        rest_cells: list[str] = []
        for cell in cells:
            opt = OPTION.match(cell)
            if opt and mcq.expected_option < 4 and opt[1].upper() == "ABCD"[mcq.expected_option]:
                node.options.append([(line, cell[opt.end() :])])
                mcq.expected_option += 1
            elif opt and opt[1].upper() == "A" and 0 < mcq.expected_option < 4:
                # "(a)" again before (d): the earlier labels were rows of the stem's
                # table ("(a) Revenue expenditure  3,00,000") (B2 audit).
                for letter, option in zip("abcd", node.options, strict=False):
                    rows = [piece for piece in option if piece[1].strip()] or option
                    first_line, first_text = rows[0]
                    node.stem += [(first_line, f"({letter}) {first_text.strip()}"), *rows[1:]]
                node.options[:] = [[(line, cell[opt.end() :])]]
                mcq.expected_option = 1
            elif mcq.expected_option == 4 and MCQ_NOTE.match(cell):
                rest_cells.append(cell)  # a note under the options belongs to the question
            elif node.options:
                node.options[-1].append((line, cell))
            else:
                rest_cells.append(cell)
        if rest_cells:
            node.stem.append((line, "   ".join(rest_cells)))
        _, marks, group = strip_marks(text)
        if marks is not None:
            node.marks = marks
            unmarked.clear()
        elif group is not None:
            first, second, first_is_count = group
            if first_is_count is None:  # whichever factor matches the MCQs waiting
                first_is_count = first == len(unmarked) or second != len(unmarked)
            count, per = (int(first), second) if first_is_count else (int(second), first)
            for target in unmarked[-count:]:
                target.marks = per
            if len(unmarked) < count:
                warnings.append(f"group marks note for {count} MCQs after {len(unmarked)}")
            unmarked.clear()
    if default_marks is not None:
        for _, item in _walk_nodes(items):
            if item.kind == "mcq" and item.marks is None:
                item.marks = default_marks
    return items


DIVISION_MARKS = re.compile(r"\((\d{2,3})\s*Marks\)", re.I)


def spread_division_marks(total: Decimal | None, items: Sequence[Node]) -> None:
    """MCQs without a marks note share what the division total leaves, when exact.

    Whole papers without per-MCQ notes ("Division A (30 Marks)", 15 MCQs) and the odd MCQ
    whose note ICAI left out (the remainder of the division total).
    """
    mcqs = [node for _, node in _walk_nodes(items) if node.kind == "mcq"]
    missing = [node for node in mcqs if node.marks is None]
    if total is None or not missing:
        return
    left = total - sum((node.marks for node in mcqs if node.marks is not None), Decimal(0))
    per = left / len(missing)
    if per <= 0 or per != per.to_integral_value():
        return
    for node in missing:
        node.marks = per
        node.meta["marks_from"] = f"division total {total} Marks"
        if len(missing) < len(mcqs):
            node.warnings.append(f"no marks note; {per} from the division total {total}")


def _walk_nodes(nodes: Sequence[Node], path: str = "") -> list[tuple[str, Node]]:
    found: list[tuple[str, Node]] = []
    for node in nodes:
        here = f"{path}/{node.label}" if path else node.label
        found.append((here, node))
        found += _walk_nodes(node.children, here)
    return found


# ---------------------------------------------------------------------------- answers


def collect_keys(
    pieces: Sequence[Piece], numbers: Sequence[int]
) -> tuple[dict[int, tuple[str, list[Piece]]], int]:
    """MCQ keys in key-table or inline layout: number → (letter, answer pieces).

    Returns the keys and the index of the first piece after the last key's answer.
    """
    wanted = set(numbers)
    keys: dict[int, tuple[str, list[Piece]]] = {}
    current: list[Piece] | None = None
    end = 0
    skip: set[int] = set()
    for index, (line, text) in enumerate(pieces):
        if index in skip:
            continue
        # A key-table cell taller than its number: "(a)   Penalty is ..." / "5   breach."
        cell = OPTION.match(text)
        if cell and not KEY.search(text):
            for j in range(index + 1, min(index + 7, len(pieces))):
                below_line, below_text = pieces[j]
                below = CELL_NUMBER.match(below_text)
                if below and below_line.bbox[0] < line.bbox[0]:
                    break
            else:
                below = None
            if below and int(below[1]) in wanted and int(below[1]) not in keys:
                own = [*pieces[index:j], (below_line, below_text[below.end() :])]
                keys[int(below[1])] = (cell[1].upper(), own)
                skip.update(range(index + 1, j + 1))
                current = None
                end = j + 1
                continue
        # The last inline answer runs until a heading or the next numbered block.
        done = len(keys) == len(wanted) and current is not None
        if done and (DIV_B.match(text) or NUMBERED.match(text) or CASE_SCENARIO.match(text)):
            return keys, index
        found_keys = list(KEY.finditer(text)) or [m for m in [KEY_WORDED.match(text)] if m]
        hits = [(int(m[1]), m[2].upper(), m) for m in found_keys]
        hits = [h for h in hits if h[0] in wanted and h[0] not in keys]
        if hits:
            if len(hits) > 1:  # key table row: each cell is its own answer
                for number, letter, m in hits:
                    own_cell = text[m.end() - 3 :].split("   ")[0]
                    keys[number] = (letter, [(line, own_cell.strip())])
                current = None
            else:
                number, letter, m = hits[0]
                if m.start() > 0 and text[: m.start()].strip():
                    hits = []
                else:
                    current = [(line, re.sub(r"^\s*[.,]?\s*", "", text[m.end(1) :]))]
                    keys[number] = (letter, current)
            end = index + 1
            if hits:
                continue
        if DIV_B.match(text) and keys:
            return keys, index
        if CASE_SCENARIO.match(text):
            current = None  # a scenario heading ends the previous MCQ's explanation
            continue
        if current is not None:
            current.append((line, text))
            end = index + 1
    return keys, end


def answer_bounds(node: Node, pieces: list[Piece], indent: float) -> list[tuple[int, Node, str]]:
    """Where each child's answer starts: (piece index, child, text after the label)."""
    bounds: list[tuple[int, Node, str]] = []
    start = 0
    min_x = body_x(pieces)
    for child in node.children:
        base = child.label.split()[0].strip("()")
        found = None
        for index in range(start, len(pieces)):
            line, text = pieces[index]
            if child.meta.get("alt_of") and OR_LINE.match(text) and index + 1 < len(pieces):
                nxt = pieces[index + 1][1]
                label = LABEL.match(nxt)
                rest = nxt[label.end() :] if label and same_label(label[1], base) else nxt
                found = (index + 1, child, _drop_either(rest))
                break
            label = LABEL.match(text)
            if label and same_label(label[1], base) and line.bbox[0] <= min_x + indent:
                found = (index, child, _drop_either(text[label.end() :]))
                break
        if found is not None:
            bounds.append(found)
            start = found[0] + 1
    return bounds


def match_answers(node: Node, pieces: list[Piece], path: str, warnings: list[str]) -> None:
    """Give each leaf of `node` its answer pieces, finding child labels in order."""
    if not node.children:
        node.answer = pieces
        return
    # The tightest alignment that finds the most labels (answers indent less regularly).
    bounds: list[tuple[int, Node, str]] = []
    for indent in ANSWER_INDENTS:
        found_here = answer_bounds(node, pieces, indent)
        if len(found_here) > len(bounds):
            bounds = found_here
    found = {child.label for _, child, _ in bounds}
    missing = [child for child in node.children if child.label not in found]
    if len(missing) == 1:
        relabelled = mislabelled_answer(node, missing[0], pieces, bounds)
        if relabelled is not None:
            bounds = sorted([*bounds, relabelled], key=lambda b: b[0])
            missing = []
    for child in missing:
        warnings.append(f"{path}/{child.label}: answer label not found")
    for i, (index, child, rest) in enumerate(bounds):
        stop = bounds[i + 1][0] if i + 1 < len(bounds) else len(pieces)
        own = [(pieces[index][0], rest), *pieces[index + 1 : stop]]
        while own and OR_LINE.match(own[-1][1]):
            own.pop()
        match_answers(child, own, f"{path}/{child.label}", warnings)


def mislabelled_answer(
    node: Node, child: Node, pieces: list[Piece], bounds: list[tuple[int, Node, str]]
) -> tuple[int, Node, str] | None:
    """The answer file labels one part differently ("(c)" for "(b)"): when exactly one
    unclaimed label of the same kind sits where the part's answer belongs, take it."""
    position = node.children.index(child)
    before = [b[0] for b in bounds if node.children.index(b[1]) < position]
    after = [b[0] for b in bounds if node.children.index(b[1]) > position]
    low, high = (max(before) + 1 if before else 0), (min(after) if after else len(pieces))
    kinds = set(readings(child.label.split()[0].strip("()")))
    min_x = body_x(pieces)
    candidates = []
    for index in range(low, high):
        line, text = pieces[index]
        label = LABEL.match(text)
        if label and line.bbox[0] <= min_x + INDENTS[0] and kinds == set(readings(label[1])):
            candidates.append((index, label))
    if len(candidates) != 1:
        return None
    index, label = candidates[0]
    child.warnings.append(f"answer labelled {label[0].strip()} in the answer file")
    return index, child, _drop_either(pieces[index][1][label.end() :])


# ------------------------------------------------------------------------- conversion


def to_item(node: Node, path: str) -> ExtractedItem:
    lines = [line for line, _ in node.pieces]
    children = tuple(to_item(child, f"{path}/{child.label}") for child in node.children)
    warnings = list(node.warnings)
    if node.kind == "mcq":
        assert node.stem is not None
        text = drop_option_heading(piece_text(node.stem))
        options = tuple(" ".join(piece_text(o).split("\n")) for o in node.options or [])
    else:
        text = piece_text(node.pieces)
        options = None
    answer = None
    answer_text = None
    blocks = blocks_of(lines)
    if node.answer:
        answer_lines = [line for line, _ in node.answer]
        answer = span_of(answer_lines, "answer")
        answer_text = piece_text(node.answer) or None
        blocks = blocks + blocks_of(answer_lines, "answer")
    return ExtractedItem(
        kind=node.kind,
        number=node.label,
        question=span_of(lines),
        answer=answer,
        marks=node.marks if not node.children else None,
        question_text=text,
        answer_text=answer_text,
        mcq_options=options,
        mcq_key=node.key,
        or_group=node.or_group,
        children=children,
        choices=(
            (ChoiceGroup(numbers=tuple(c.label for c in node.children), pick=node.pick),)
            if node.pick and node.children
            else ()
        ),
        blocks=blocks,
        warnings=tuple(warnings),
        meta=node.meta,
    )


def nested_marks(node: Node) -> Decimal:
    """Attemptable marks honouring "answer any n" choices inside an item."""
    if not node.children:
        return node.marks or Decimal(0)
    groups: dict[str, list[Decimal]] = {}
    for child in node.children:
        groups.setdefault(child.or_group or f"#{child.label}", []).append(nested_marks(child))
    best = sorted((max(v) for v in groups.values()), reverse=True)
    return sum(best[: node.pick] if node.pick else best, Decimal(0))


# ---------------------------------------------------------------------------- extract


def division_a_total(
    pieces: Sequence[Piece], heading: int | None, b_start: int, max_marks: Decimal
) -> Decimal | None:
    """Division A's marks from its heading, else the maximum less Division B's heading."""
    if heading is not None and (match := DIVISION_MARKS.search(pieces[heading][1])):
        return Decimal(match[1])
    if match := DIVISION_MARKS.search(pieces[b_start][1]):
        return max_marks - Decimal(match[1])
    return None


def region_index(pieces: Sequence[Piece], pattern: re.Pattern[str], start: int = 0) -> int | None:
    for index in range(start, len(pieces)):
        if pattern.match(pieces[index][1]):
            return index
    return None


def extract(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    if unit.primary.paper == 6:
        from castudy.extract.families import mtp_p6

        return mtp_p6.extract(unit, pages)
    warnings: list[str] = []
    pieces = _pieces(body_lines(pages["primary"]))
    header = "\n".join(text for _, text in pieces[:40])
    max_marks = Decimal(m[1]) if (m := MAX_MARKS.search(header)) else Decimal(100)

    heading = region_index(pieces, DIV_A)
    a_start = heading + 1 if heading is not None else region_index(pieces, CASE_SCENARIO) or 0
    b_start = region_index(pieces, DIV_B, a_start)
    if b_start is None:
        return _result(unit, [], note="Division B heading not found", outcome="attention")
    div_a = build_division_a(pieces[a_start:b_start], warnings)
    spread_division_marks(division_a_total(pieces, heading, b_start, max_marks), div_a)
    div_b = build_questions(pieces[b_start + 1 :])

    # Choice instruction: in the Division B heading area or the paper header.
    intro = " ".join(text for _, text in pieces[b_start : b_start + 6]) + " " + header
    choices: list[ChoiceGroup] = []
    rest = ANY_OF_REST.search(intro)
    compulsory = COMPULSORY.search(intro)
    if rest and (pick := _word_number(rest[1])):
        mandatory = {f"Q{compulsory[1]}"} if compulsory else set()
        numbers = tuple(
            n.label for n in div_b if n.label not in mandatory and " alt" not in n.label
        )
        choices.append(ChoiceGroup(numbers=numbers, pick=pick))

    orphans: list[str] = []
    if unit.answer is not None:
        pair_answers(pages["answer"], div_a, div_b, warnings, orphans)

    return finish(unit, div_a + div_b, choices, max_marks, warnings, orphans)


def finish(
    unit: ExtractionUnit,
    nodes: Sequence[Node],
    choices: Sequence[ChoiceGroup],
    max_marks: Decimal,
    warnings: Sequence[str],
    orphans: Sequence[str],
) -> ExtractionResult:
    """Items and the result."""
    items = [to_item(node, node.label) for node in nodes]
    checks: list[CheckResult] = []
    if warnings:
        checks.append(
            CheckResult(
                name="extractor", severity="warning", ok=False, detail="; ".join(warnings[:8])
            )
        )
    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        items=tuple(items),
        expects_answers=unit.answer is not None,
        marks_required=True,
        max_marks=max_marks,
        choices=tuple(choices),
        orphan_answers=tuple(orphans),
        checks=tuple(checks),
    )


def pair_answers(
    answer_pages: Sequence[PageText],
    div_a: list[Node],
    div_b: list[Node],
    warnings: list[str],
    orphans: list[str],
) -> None:
    pieces = _pieces(body_lines(answer_pages))
    mcqs = [node for _, node in _walk_nodes(div_a) if node.kind == "mcq"]
    numbers = [int(node.label.split()[1]) for node in mcqs]
    first_b = region_index(pieces, DIV_B)
    a_start = region_index(pieces, DIV_A) or 0
    if first_b is not None and a_start > first_b:
        a_start = 0
    keys, end = collect_keys(pieces[a_start:], numbers)
    for node in mcqs:
        found = keys.get(int(node.label.split()[1]))
        if found:
            node.key, node.answer = found[0], found[1]
    # Division B starts at its heading after the keys (some files explain a few MCQs
    # between the key table and that heading), else right after the keys.
    b_start = region_index(pieces, DIV_B, a_start + end)
    if b_start is not None and b_start > a_start + end:
        explained, _ = collect_keys(pieces[a_start + end : b_start], numbers)
        by_number = {int(node.label.split()[1]): node for node in mcqs}
        for number, (letter, own) in explained.items():
            mcq = by_number[number]
            if mcq.key == letter and mcq.answer is not None:
                mcq.answer = [*mcq.answer, *own]
    rest = pieces[(b_start + 1) if b_start is not None else a_start + end :]
    pair_descriptive(rest, div_b, warnings, orphans)


def pair_descriptive(
    rest: list[Piece],
    div_b: Sequence[Node],
    warnings: list[str],
    orphans: list[str],
    prefix: str = "",
) -> None:
    """Split answer pieces by question number and give each question its answers."""
    if not div_b:
        return
    # Numbers beyond the last question are lists inside answers ("7. If there is ...").
    numbers = [int(node.src_label) for node in div_b]
    _, numbered = split_numbered(rest, first=min(numbers), last=max(numbers))
    by_label = {node.label: node for node in div_b}
    seen: set[str] = set()
    for number, alt, own in numbered:
        label = f"Q{number}" + (" alt" if alt else "")
        question = by_label.get(label)
        if question is None:
            orphans.append(prefix + label)
            continue
        seen.add(label)
        match_answers(question, own, prefix + label, warnings)
    for node in div_b:
        if node.label not in seen:
            warnings.append(f"{prefix}{node.label}: no answer found")


def _result(
    unit: ExtractionUnit, items: list[ExtractedItem], *, note: str, outcome: str
) -> ExtractionResult:
    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        items=tuple(items),
        expects_answers=unit.answer is not None,
        outcome=outcome,  # type: ignore[arg-type]
        note=note,
    )


EXTRACTORS = {"mtp": extract}
