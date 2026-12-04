"""MTP Paper 6 (Integrated Business Solutions): five case studies, any four.

Each "CASE STUDY n" (`CS n`) holds facts and annexures, then "Multiple Choice Questions"
(`MCQ 1`..`MCQ 5`, options (a)-(d), "(5 x 2 = 10 Marks)" after the last) and
"Descriptive Questions" (`Q6`.., numbering continuing after the MCQs, marks per question).
Some papers number "1.1".."1.8" within case study 1; the case-study prefix is dropped.
The answer file mirrors it under "ANSWERS TO THE CASE STUDY n".
"""

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal

from castudy.extract.families import mtp
from castudy.extract.families.mtp import Node, Piece
from castudy.extract.models import ChoiceGroup, ExtractionResult, ExtractionUnit
from castudy.extract.pages import PageText
from castudy.extract.text import body_lines

CASE_STUDY = re.compile(r"^CASE\s+STUDY\s*[-–]?\s*(\d)\s*$", re.I)
ANSWER_CASE_STUDY = re.compile(
    r"^(?:(?:SUGGESTED\s+)?ANSWERS?\s+(?:TO|OF|FOR)\s+(?:THE\s+)?)?CASE\s+STUDY\s*[-–]?\s*(\d)\b",
    re.I,
)
MCQ_HEAD = re.compile(
    r"^(?:(?:I|1)\.\s*)?(?:Answers?\s+to\s+the\s+)?Multiple\s+Choice\s+Questions?", re.I
)
DESCRIPTIVE_HEAD = re.compile(
    r"^(?:(?:II|2)\.\s*)?(?:Answers?\s+to\s+the\s+)?Descriptive\s+(?:Questions?|Answers?)", re.I
)
ANY_CASE_STUDIES = re.compile(r"any\s+(\w+)\s+(?:out\s+)?of\s+(\w+)\s+case\s+stud", re.I)


def drop_prefix(pieces: Sequence[Piece], number: int) -> list[Piece]:
    """'1.6   (a) ...' → '6.   (a) ...' inside case study 1 (not '1.06' table values)."""
    prefix = re.compile(rf"^{number}\.([1-9]\d?)\.?(?=\s|$)")
    return [(line, prefix.sub(r"\1.", text)) for line, text in pieces]


def split_case_studies(
    pieces: Sequence[Piece], heading: re.Pattern[str]
) -> list[tuple[int, list[Piece]]]:
    found: list[tuple[int, list[Piece]]] = []
    for line, text in pieces:
        match = heading.match(text)
        if match and int(match[1]) == (found[-1][0] + 1 if found else 1):
            found.append((int(match[1]), []))
            continue
        if found:
            found[-1][1].append((line, text))
    return [(n, drop_prefix(own, n)) for n, own in found]


def build_case_study(
    number: int, pieces: list[Piece], warnings: list[str]
) -> tuple[Node, list[Node], list[Node]]:
    """The case-study node with its MCQ and descriptive children."""
    node = Node(label=f"CS {number}", kind="case_scenario", pieces=[])
    m_start = mtp.region_index(pieces, MCQ_HEAD)
    d_start = mtp.region_index(pieces, DESCRIPTIVE_HEAD, (m_start or 0) + 1)
    if m_start is None or d_start is None:
        warnings.append(f"CS {number}: MCQ or descriptive heading not found")
        node.pieces = pieces
        return node, [], []
    node.pieces = pieces[:m_start]
    mcqs = mtp.build_division_a(pieces[m_start + 1 : d_start], warnings)
    questions = mtp.build_questions(pieces[d_start + 1 :], first=len(mcqs) + 1)
    if not questions:
        # The paper skips a number ("1.5" then "1.7"): keep the source numbers, but the
        # answers cannot be paired by number, so the case study goes to attention.
        questions = mtp.build_questions(pieces[d_start + 1 :], first=len(mcqs) + 2)
        if questions:
            node.meta["skipped_number"] = len(mcqs) + 1
            warnings.append(f"CS {number}: descriptive numbering skips {len(mcqs) + 1}")
    node.children = [*mcqs, *questions]
    return node, mcqs, questions


def pair_case_study(
    pieces: list[Piece],
    number: int,
    mcqs: Sequence[Node],
    questions: Sequence[Node],
    warnings: list[str],
    orphans: list[str],
) -> None:
    numbers = [int(node.label.split()[1]) for node in mcqs]
    head = mtp.region_index(pieces, MCQ_HEAD)
    start = 0 if head is None else head + 1
    d_start = mtp.region_index(pieces, DESCRIPTIVE_HEAD, start)
    keys, end = mtp.collect_keys(pieces[start:d_start], numbers)
    for node in mcqs:
        found = keys.get(int(node.label.split()[1]))
        if found:
            node.key, node.answer = found[0], found[1]
    rest = pieces[d_start + 1 :] if d_start is not None else pieces[start + end :]
    mtp.pair_descriptive(rest, questions, warnings, orphans, prefix=f"CS {number}/")


def extract(unit: ExtractionUnit, pages: Mapping[str, Sequence[PageText]]) -> ExtractionResult:
    warnings: list[str] = []
    pieces = mtp._pieces(body_lines(pages["primary"]))
    header = "\n".join(text for _, text in pieces[:30])
    max_marks = Decimal(m[1]) if (m := mtp.MAX_MARKS.search(header)) else Decimal(100)
    studies = split_case_studies(pieces, CASE_STUDY)
    if not studies:
        return mtp._result(unit, [], note="no CASE STUDY headings found", outcome="attention")
    built = {n: build_case_study(n, own, warnings) for n, own in studies}
    nodes = [node for node, _, _ in built.values()]
    choices: list[ChoiceGroup] = []
    if (rule := ANY_CASE_STUDIES.search(header)) and (pick := mtp._word_number(rule[1])):
        choices.append(ChoiceGroup(numbers=tuple(n.label for n in nodes), pick=pick))
    orphans: list[str] = []
    if unit.answer is not None:
        answer = mtp._pieces(body_lines(pages["answer"]))
        answered = dict(split_case_studies(answer, ANSWER_CASE_STUDY))
        for n, (node, mcqs, questions) in built.items():
            if n in answered:
                pairable = [] if "skipped_number" in node.meta else questions
                pair_case_study(answered[n], n, mcqs, pairable, warnings, orphans)
            else:
                warnings.append(f"CS {n}: no answers found")
    return mtp.finish(unit, nodes, choices, max_marks, warnings, orphans)
