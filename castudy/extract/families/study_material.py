"""Study material (lane E): illustrations with solutions and practice questions.

Owner decision D2: the theory text is not itemised (B3 builds concepts); what becomes an
item is what a student can attempt:

- `ILL n` illustrations ("Illustration 3", "ILLUSTRATION 3: Title"), question up to the
  "Solution"/"Answer" heading, solution up to the next boundary ("*****", the next
  illustration/example, a section heading). P3 ethics illustrations without a heading
  start their answer at the first bold run-in heading ("Topic: ...").
- `TYK n` practice questions after "TEST YOUR KNOWLEDGE" (or a "Questions" heading in the
  P1 practice-question files), answered in the "Answers" sections by number. Sections
  whose numbering restarts (P2 theoretical / practical, P1 practice files with one block
  per standard) continue the label sequence; `meta` keeps the source number and section.
- `MCQ n` multiple choice questions (keys from the answer section), numbered across the
  document (the shared numbering check requires it); `meta.source_number` keeps the
  printed number.
- `Q n` P3 "TEST YOUR UNDERSTANDING n" questions, answered in "Answers to Test Your
  Understanding" (the contract has no TYU prefix; see the lane report).
- `CS n` case studies: with a "Solution" heading they are one question; with question
  sections they are a case_scenario whose children are `Q1`… and `MCQ n`.

"Example n" blocks (P1, P3, P4) are worked theory examples with no solution heading; they
are boundaries only and are counted in a warning document check.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from castudy.extract.models import (
    CheckResult,
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
    ItemKind,
)
from castudy.extract.pages import Line, PageText
from castudy.extract.text import blocks_of, join_lines, span_of

NAME = "study_material"
VERSION = "4"

Pages = Mapping[str, Sequence[PageText]]

STAR = re.compile(r"^\*(?:\s*\*){2,}$")
ILL = re.compile(r"^(?:ILLUSTRATION|Illustration)\s*[-–]?\s*(\d{1,3})([A-Z]?)(?![\w,])\s*(.*)$")
EXAMPLE = re.compile(r"^(?:Example|EXAMPLE)\s*(\d{1,3}[A-Z]?)(?![\w,])\s*(.*)$")
TYU = re.compile(r"^TEST YOUR UNDERSTANDING\s*[-–:]?\s*(\d{1,3})\s*[:.]?\s*$", re.I)
CASE = re.compile(
    r"^(Case Study|CASE STUDY|(?:Integrated )?Case Scenario)\s*[-–]?\s*(\d{1,2})?(?!\w)(.*)$"
)
SOLUTION = re.compile(r"^(?:Solution|SOLUTION|Answer|ANSWER|Suggested Answer)\s*[:.\-–]?\s*(.*)$")
TYK = re.compile(r"^TEST YOUR KNOWLEDGE\b", re.I)
QSEC = re.compile(
    r"^(?:Questions?|QUESTIONS?|Theoretical Questions|Practical Questions|"
    r"Multiple Choice Questions|MCQs?)\s*:?$"
)
ASEC = re.compile(
    r"^(?:Hints?\s*/\s*)?(?:Answers?|ANSWERS?|HINTS|Solutions|SOLUTIONS|MCQ answers)\b"
)
NUMBERED_HEADING = re.compile(r"^\d+(?:\.\d+)+\.?\s+\S|^\d+\.\s+[A-Z][A-Z]")
# "12. text"; also "19   text" where ICAI dropped the dot before a cell-wide gap.
NUMBERED = re.compile(r"^(\d{1,3})(?:\s*\.(?:\s+|$)|\s{3})(.*)$")
# A working-table row "5.   Total loan   2,00,00,000": a cell gap, then an amount.
TABLE_ROW = re.compile(r"\s{3,}\(?₹?\s*[\d,.]*\d\)?\s*$")
OPTION = re.compile(r"^\(([a-dA-D])\)\s*(.*)$")
KEY = re.compile(r"(\d{1,3})\s*\.\s*\(([a-dA-D])\)")
RUN_IN = re.compile(r"^[A-Z][A-Za-z’'()&,/\- ]{2,80}:\s")
HEADER_TOKEN = re.compile(r"\b\d+\.\d+\b|\bPQ\s*\d+|^[ivxlc]+$|^CHAPTER\b", re.I)
SECTION_SIZE = 11.8
HEAD_SIZE = 13.0
SUBHEAD_SIZE = 11.8
# P4/P5 theory sub-headings carry their provision: "Deduction on premium [Section 30]".
SECTION_TAG = re.compile(
    r"^\[(?:Section|Sections|Rule)\b.*\]$|\[(?:Section|Sections|Rule|Schedule)\b[^\]]*\]$"
)
GROUP_SIZE = 15.0
INDENT = 15.0
NUMBER_SLIP = 9.0
NUMBER_SLIP_BOLD = 35.0
BODY_MIN_SIZE = 10.5  # footnotes are set smaller
FOOTNOTE_SIZE = 10.0
FOOTNOTE = re.compile(
    r"^\d{1,2}\s+[A-Z]"
)  # standard titles between blocks of the P1 practice-question files

NON_CONTENT_PARTS = {
    "IP": "initial pages",
    "copyright": "copyright page",
    "notifications": "notifications list",
    "appendix": "appendix",
    "crossword": "crossword puzzle",
    "crossword-answers": "crossword answers",
    "Annex": "annexure",
}


# ----------------------------------------------------------------------------- lines


def content_lines(pages: Sequence[PageText]) -> list[Line]:
    """Body lines without the running headers the shared layer missed (top 6% of a page
    holding a page-number token, roman numerals or an upper-case title)."""
    found = []
    for page in pages:
        body = list(page.body)
        # A page-bottom footnote: a trailing run of small lines opened by a marker.
        start = len(body)
        while start > 0 and body[start - 1].size < FOOTNOTE_SIZE:
            start -= 1
        run = body[start:]
        if run and len(run) <= 4 and run[0].text.strip()[:1] in "∗*†‡¹²³⁴⁵⁶⁷⁸⁹":
            body = body[:start]
        for line in body:
            top = line.bbox[1] < 0.06 * page.height
            if top and (HEADER_TOKEN.search(line.text) or line.text.isupper()):
                continue
            found.append(line)
    return found


def classify(line: Line, paper: int | None = None) -> str | None:
    """A structural tag for a line, or None for ordinary text.

    P2-P5 solutions have no end mark, so theory headings end them: bold lines in a larger
    size (P2-P5) and bold upper-case lines (P3-P5; in P1 solutions those are table labels
    such as "EQUITY AND LIABILITIES", and P1 ends solutions with "*****")."""
    text = line.text.strip()
    if STAR.match(text):
        return "star"
    if TYK.match(text):
        return "tyk"
    if line.size >= SECTION_SIZE and QSEC.match(text):
        return "qsec"
    if line.size >= SECTION_SIZE and ASEC.match(text):
        return "asec"
    match = ILL.match(text)
    rest = match.group(3) if match else ""
    if match and not rest.startswith(")") and (line.bold or not rest or rest[0] in ":-–(."):
        return "ill"  # ("…(continued from" / "Illustration 2)" wraps are not headings)
    match = EXAMPLE.match(text)
    if match and line.bold and (not match.group(2) or match.group(2)[0] in ":-–(."):
        return "example"
    if TYU.match(text):
        return "tyu"
    match = CASE.match(text)
    if match and line.bold and (not match.group(3).strip() or match.group(3).strip()[0] in ":-–"):
        return "case"
    match = SOLUTION.match(text)
    if match and _solution_heading(text) and (line.bold or not match.group(1)):
        return "solution"
    wordy = len(re.findall(r"[A-Za-z]{3,}", text)) >= 2
    if line.size >= HEAD_SIZE and re.fullmatch(r"[A-Z][A-Z ]{5,}", text):
        return "head"  # "ANALYSIS"
    if line.size >= HEAD_SIZE and (line.bold or text.isupper()) and "   " not in text and wordy:
        return "head"
    if line.bold and line.size >= 11.5 and NUMBERED_HEADING.match(text):
        return "head"
    if line.size >= HEAD_SIZE and NUMBERED_HEADING.match(text) and wordy:
        return "head"  # "4.10 WITHDRAWAL OF EXEMPTION IN" in a non-bold heading font (B2 audit)
    if line.bold and wordy and "   " not in text and re.match(r"\d+\.\d+\.\d+\s+[A-Z]", text):
        return "head"  # body-size "1.6.2 An Indian company ..." sub-headings
    if line.bold and wordy and "   " not in text and paper is not None:
        if paper >= 2 and line.size >= SUBHEAD_SIZE:
            return "head"
        if paper >= 3 and text.upper() == text:
            return "head"
        if paper >= 4 and SECTION_TAG.search(text):
            return "head"
    return None


def _solution_heading(text: str) -> bool:
    match = SOLUTION.match(text)
    if not match:
        return False
    rest = match.group(1)
    head = text[: match.start(1)]
    # "Answer the following ..." is a question, not a heading.
    return not rest or ":" in head or rest.startswith("₹")


BOUNDARIES = {"star", "tyk", "qsec", "asec", "ill", "example", "tyu", "case", "head"}


# ------------------------------------------------------------------------------ items


@dataclass
class Draft:
    """An item under construction; `number` is assigned at the end."""

    kind: ItemKind
    prefix: str  # "ILL", "TYK", "MCQ", "Q", "CS"
    source: str  # printed number ("3", "3A"), or "" when unnumbered
    question: list[Line]
    answer: list[Line] | None = None
    title: str = ""  # text after the heading ("Illustration 3: Title")
    options: list[list[Line]] | None = None
    key: str | None = None
    key_line: Line | None = None  # the answer-key line an MCQ's key came from
    children: list["Draft"] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _strip_number(lines: list[Line]) -> list[Line]:
    """The first line without its "12." prefix (empty first lines are dropped)."""
    if not lines:
        return lines
    match = NUMBERED.match(lines[0].text.strip())
    if not match:
        return lines
    rest = match.group(2).strip()
    first = [Line(lines[0].page_no, lines[0].bbox, rest, lines[0].size, lines[0].bold)]
    return (first if rest else []) + lines[1:]


def _strip_heading(lines: list[Line], pattern: re.Pattern[str], group: int) -> list[Line]:
    """Drop a heading line, keeping text after it ("Answer: text")."""
    if not lines:
        return lines
    match = pattern.match(lines[0].text.strip())
    rest = match.group(group).strip() if match else ""
    if rest and rest[0] in ":.-–":
        rest = rest[1:].strip()
    head = Line(lines[0].page_no, lines[0].bbox, rest, lines[0].size, lines[0].bold)
    return ([head] if rest else []) + lines[1:]


def _numbered(lines: list[Line]) -> list[tuple[str, list[Line]]]:
    """Split a section into its numbered items ("1.", "2." … at the section margin)."""
    candidates = [line for line in lines if NUMBERED.match(line.text.strip())]
    if not candidates:
        return []
    margin = min(line.bbox[0] for line in candidates)
    starts: list[tuple[int, int]] = []  # (index, number)
    expected: int | None = None
    for i, line in enumerate(lines):
        match = NUMBERED.match(line.text.strip())
        # A bold number may sit one indent in (source layout slips), never further.
        if not match or line.bbox[0] > margin + (NUMBER_SLIP_BOLD if line.bold else NUMBER_SLIP):
            continue
        slipped = line.bbox[0] > margin + NUMBER_SLIP
        if slipped and TABLE_ROW.search(line.text.strip()):
            continue  # a numbered row of a working table, not the next answer (B2 audit)
        number = int(match.group(1))
        if expected is None or number == expected:
            starts.append((i, number))
            expected = number + 1
    found = []
    for k, (i, number) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        found.append((str(number), lines[i:end]))
    return found


def _mcq(source: str, lines: list[Line]) -> Draft:
    """An MCQ: stem lines, then (a)-(d) options (each may wrap over several lines)."""
    body = _strip_number(lines)
    stem: list[Line] = []
    options: list[list[Line]] = []
    for line in body:
        match = OPTION.match(line.text.strip())
        if match and len(options) < 4 and match.group(1).upper() == "ABCD"[len(options)]:
            rest = match.group(2).strip()
            options.append([Line(line.page_no, line.bbox, rest, line.size, line.bold)])
        elif options:
            options[-1].append(line)
        else:
            stem.append(line)
    return Draft(
        kind="mcq",
        prefix="MCQ",
        source=source,
        question=lines,
        options=options,
        meta={"stem": stem},
    )


def _section_type(text: str) -> str:
    low = text.lower()
    for key, words in (
        ("tyu", ("understanding",)),
        ("mcq", ("mcq", "multiple choice")),
        ("case", ("case scenario", "case study")),
        ("theory", ("theoretical",)),
        ("practical", ("practical",)),
    ):
        if any(word in low for word in words):
            return key
    return "generic"


@dataclass
class Section:
    side: str  # "q" or "a"
    type: str
    heading: str
    lines: list[Line]


def _sections(lines: list[Line], tags: list[str | None], implicit: bool) -> list[Section]:
    """Question/answer sections of a practice block, in order."""
    found: list[Section] = []
    current: Section | None = (
        Section("q", "generic", "TEST YOUR KNOWLEDGE", []) if implicit else None
    )
    for line, tag in zip(lines, tags, strict=True):
        text = line.text.strip()
        if tag in ("qsec", "asec"):
            if current is not None:
                found.append(current)
            side = "q" if tag == "qsec" else "a"
            current = Section(side, _section_type(text), text, [])
        elif current is not None:
            current.lines.append(line)
    if current is not None:
        found.append(current)
    # "ANSWERS/ SOLUTIONS" directly followed by "Answers to …" is only a wrapper.
    return [s for s in found if s.lines or s.side == "q"]


def _pair(sections: list[Section], in_case: bool = False) -> list[tuple[Section, Section | None]]:
    questions = [s for s in sections if s.side == "q"]
    answers = [s for s in sections if s.side == "a"]
    paired: dict[int, Section] = {}
    for answer in answers:
        for q_index, question in enumerate(questions):
            if q_index in paired:
                continue
            # Inside a case study, "Answers to Integrated Case Scenario" answer its questions.
            loose = ("generic", "case") if in_case else ("generic",)
            if answer.type == question.type or answer.type in loose or question.type == "generic":
                paired[q_index] = answer
                break
    return [(q, paired.get(i)) for i, q in enumerate(questions)]


def _section_items(question: Section, answer: Section | None, orphans: list[str]) -> list[Draft]:
    """Items of one question section, with answers (or MCQ keys) from its answer section."""
    numbered = _numbered(question.lines)
    if not numbered and question.lines:
        numbered = [("", question.lines)]
    if question.heading.rstrip(":").lower() == "question":
        numbered = [("", question.lines)]  # one question whose facts are numbered
    is_mcq = question.type == "mcq"
    drafts = []
    for source, lines in numbered:
        if is_mcq:
            draft = _mcq(source, lines)
        else:
            draft = Draft(
                kind="question", prefix="TYK", source=source, question=_strip_number(lines)
            )
        draft.meta["section"] = question.heading
        drafts.append(draft)
    if answer is None:
        return drafts
    by_source = {d.source: d for d in drafts}
    if is_mcq:
        text = " ".join(line.text for line in answer.lines)
        for number, letter in KEY.findall(text):
            if number in by_source and by_source[number].key is None:
                by_source[number].key = letter.upper()
                cell = re.compile(rf"(?<!\d){number}\s*\.\s*\(")
                by_source[number].key_line = next(
                    (line for line in answer.lines if cell.search(line.text)), None
                )
            else:
                orphans.append(f"{answer.heading} {number}")
        return drafts
    answered = _numbered(answer.lines)
    if answer.lines and len(drafts) == 1 and (not answered or not drafts[0].source):
        answered = [(drafts[0].source, answer.lines)]  # one question, one answer
    for source, lines in answered:
        target = by_source.get(source)
        if target is None or target.answer is not None:
            orphans.append(f"{answer.heading} {source}")
            continue
        target.answer = _strip_number(lines)
    return drafts


# --------------------------------------------------------------------------- extract


def _end(tags: list[str | None], start: int, stop: set[str]) -> int:
    for j in range(start, len(tags)):
        if tags[j] in stop:
            return j
    return len(tags)


def _illustration(lines: list[Line], tags: list[str | None], i: int, end: int) -> Draft:
    match = ILL.match(lines[i].text.strip())
    assert match is not None
    title = match.group(3).strip().lstrip(":.-– ").strip()
    body = lines[i + 1 : end]
    body_tags = tags[i + 1 : end]
    if title.count("(") > title.count(")") and body and ")" in body[0].text:
        title = f"{title} {body[0].text.strip()}"  # a wrapped heading
        body, body_tags = body[1:], body_tags[1:]
    draft = Draft(
        kind="illustration",
        prefix="ILL",
        source=match.group(1) + match.group(2),
        question=body,
        title=title,
    )
    if "solution" in body_tags:
        k = body_tags.index("solution")
        draft.question = body[:k] or [lines[i]]
        draft.answer = _strip_heading(body[k:], SOLUTION, 1)
        return draft
    # P3: the answer starts at the first bold run-in heading after the facts.
    for k in range(1, len(body)):
        if body[k].bold and RUN_IN.match(body[k].text.strip()):
            draft.question, draft.answer = body[:k], body[k:]
            draft.warnings.append("answer starts at a run-in heading (no Solution heading)")
            return draft
    return draft


def _case(
    lines: list[Line], tags: list[str | None], i: int, end: int
) -> tuple[Draft | None, list[Section]]:
    """A case study: one question with a Solution, or facts plus question sections."""
    body, body_tags = lines[i + 1 : end], tags[i + 1 : end]
    match = CASE.match(lines[i].text.strip())
    assert match is not None
    source = match.group(2) or ""
    meta = {"source_label": lines[i].text.strip()}
    if "qsec" in body_tags:
        k = body_tags.index("qsec")
        sections = _sections(body[k:], body_tags[k:], implicit=False)
        return Draft("case_scenario", "CS", source, body[:k], meta=meta), sections
    if "solution" in body_tags:
        k = body_tags.index("solution")
        answer = _strip_heading(body[k:], SOLUTION, 1)
        return Draft("question", "CS", source, body[:k], answer, meta=meta), []
    if "asec" in body_tags:
        # Facts, then questions numbered from 1 with no section heading, then the answers.
        a = body_tags.index("asec")
        first = next((j for j in range(a) if re.match(r"1\s*\.\s", body[j].text.strip())), None)
        if first is not None:
            options = sum(1 for line in body[first:a] if OPTION.match(line.text.strip()))
            kind = "mcq" if options >= 4 else "generic"
            question = Section("q", kind, "Questions", body[first:a])
            answers = _sections(body[a:], body_tags[a:], implicit=False)
            facts = Draft("case_scenario", "CS", source, body[:first], meta=meta)
            return facts, [question, *answers]
    return None, []


def extract(unit: ExtractionUnit, pages: Pages) -> ExtractionResult:
    front = _front_matter(unit)
    if front:
        return ExtractionResult(
            unit_key=unit.key, extractor=NAME, version=VERSION, outcome="excluded", note=front
        )
    lines = content_lines(pages["primary"])
    tags = [classify(line, unit.primary.paper) for line in lines]
    for k in range(1, len(lines)):
        # A two-line sub-heading ends in its "[Section n]" tag: start at its first line.
        previous = lines[k - 1]
        if (
            tags[k] == "head"
            and tags[k - 1] is None
            and SECTION_TAG.search(lines[k].text.strip())
            and previous.bold
            and previous.page_no == lines[k].page_no
            and "   " not in previous.text
        ):
            tags[k - 1] = "head"
    margin = Counter(round(line.bbox[0]) for line in lines).most_common(1)[0][0] if lines else 0
    zone = next((i for i, tag in enumerate(tags) if tag == "tyk"), None)

    drafts: list[Draft] = []
    orphans: list[str] = []
    tyu: dict[str, Draft] = {}
    pending_answers: list[Section] = []
    examples = 0
    i = 0
    limit = zone if zone is not None else len(lines)
    while i < limit:
        tag = tags[i]
        if tag == "ill":
            end = _end(tags, i + 1, BOUNDARIES)
            if lines[i].bbox[0] >= margin + INDENT:
                # An indented illustration box ends where the text returns to the margin.
                inside = lines[i].bbox[0] - INDENT / 2
                end = next(
                    (
                        j
                        for j in range(i + 1, end)
                        if lines[j].bbox[0] < inside
                        and lines[j].size >= BODY_MIN_SIZE
                        and not FOOTNOTE.match(lines[j].text)
                    ),
                    end,
                )
            drafts.append(_illustration(lines, tags, i, end))
            i = end
        elif tag == "example":
            examples += 1
            i += 1
        elif tag == "tyu":
            end = _end(tags, i + 1, BOUNDARIES | {"solution"})
            match = TYU.match(lines[i].text.strip())
            assert match is not None
            draft = Draft("question", "Q", match.group(1), lines[i + 1 : end])
            draft.meta["source_label"] = lines[i].text.strip()
            tyu[draft.source] = draft
            drafts.append(draft)
            i = end
        elif tag == "case":
            stop = BOUNDARIES - {"qsec", "asec"}
            end = _end(tags, i + 1, stop)
            case, sections = _case(lines, tags, i, end)
            if case is not None:
                for question, answer in _pair(sections, in_case=True):
                    for child in _section_items(question, answer, orphans):
                        if child.kind == "question":
                            child.prefix = "Q"
                        case.children.append(child)
                pending_answers += [s for s in sections if s.side == "a" and s.type == "tyu"]
                drafts.append(case)
            i = end
        elif tag in ("qsec", "asec") and zone is None:
            limit = i  # a practice block without a TYK heading (P1 practice files)
            zone = i
        else:
            i += 1

    if zone is not None:
        drafts += _practice(lines[zone:], tags[zone:], tyu, orphans)
    for section in pending_answers:
        _answer_tyu(section, tyu, orphans)

    dropped: list[str] = []
    items = _finalise(drafts, dropped)
    checks = []
    if dropped:
        checks.append(
            CheckResult(
                name="structure",
                severity="blocking",
                ok=False,
                detail=f"headings with no text under them: {dropped}",
            )
        )
    if examples:
        checks.append(
            CheckResult(
                name="examples",
                severity="warning",
                ok=False,
                detail=f"{examples} 'Example n' blocks not itemised (worked theory, no solution)",
            )
        )
    if not items:
        note = _non_content(unit, tags)
        if note:
            return ExtractionResult(
                unit_key=unit.key,
                extractor=NAME,
                version=VERSION,
                outcome="excluded",
                note=note,
            )
    return ExtractionResult(
        unit_key=unit.key,
        extractor=NAME,
        version=VERSION,
        items=items,
        expects_answers=True,
        marks_required=False,
        orphan_answers=tuple(orphans),
        checks=tuple(checks),
    )


def _practice(
    lines: list[Line], tags: list[str | None], tyu: dict[str, Draft], orphans: list[str]
) -> list[Draft]:
    """The practice block: groups split at big headings (one per standard in P1 practice
    files); each group's question sections paired with its answer sections."""
    groups: list[tuple[str, list[Line], list[str | None]]] = []
    title = ""
    current: list[Line] = []
    current_tags: list[str | None] = []
    for line, tag in zip(lines, tags, strict=True):
        if (
            tag == "head"
            and line.size >= HEAD_SIZE
            and (line.size >= GROUP_SIZE or line.text.isupper())
        ):
            if current:
                groups.append((title, current, current_tags))
            title = line.text.strip() if not groups or current else f"{title} {line.text.strip()}"
            current, current_tags = [], []
            continue
        current.append(line)
        current_tags.append(tag)
    if current:
        groups.append((title, current, current_tags))

    drafts: list[Draft] = []
    for title, group, group_tags in groups:
        implicit = bool(group_tags) and group_tags[0] == "tyk"
        if implicit:
            group, group_tags = group[1:], group_tags[1:]
            implicit = not group_tags or group_tags[0] not in ("qsec", "asec")
        sections = _sections(group, group_tags, implicit)
        for section in sections:
            if section.side == "a" and section.type == "tyu":
                _answer_tyu(section, tyu, orphans)
        sections = [s for s in sections if not (s.side == "a" and s.type == "tyu")]
        for question, answer in _pair(sections):
            for draft in _section_items(question, answer, orphans):
                if title:
                    draft.meta["group"] = title
                drafts.append(draft)
    return drafts


def _answer_tyu(section: Section, tyu: dict[str, Draft], orphans: list[str]) -> None:
    for source, lines in _numbered(section.lines):
        draft = tyu.get(source)
        if draft is None or draft.answer is not None:
            orphans.append(f"TYU answer {source}")
            continue
        draft.answer = _strip_number(lines)


def _front_matter(unit: ExtractionUnit) -> str | None:
    """Parts that never hold items: initial pages, annexures, crosswords, notifications."""
    last = (unit.primary.part or "").split("/")[-1]
    for key, what in NON_CONTENT_PARTS.items():
        if last == key or (key == "Annex" and last.startswith(key)):
            return f"no illustrations or practice questions: {what}"
    return None


def _non_content(unit: ExtractionUnit, tags: list[str | None]) -> str | None:
    """Why a chapter legitimately holds no items, or None (then 'empty' must fail)."""
    markers = {"ill", "tyk", "qsec", "asec", "tyu", "case", "solution"} & set(tags)
    if not markers:
        return "no illustrations or practice questions in this unit (no markers found)"
    return None


# --------------------------------------------------------------------------- finalise


def _finalise(drafts: list[Draft], dropped: list[str]) -> tuple[ExtractedItem, ...]:
    """Assign labels: per prefix, the printed number while it stays unique and
    increasing, otherwise a continuing number with the printed one kept in meta.
    Headings with no text under them are listed in `dropped` (a blocking check)."""
    counters: dict[str, int] = {}
    used: set[str] = set()
    mcq_counter = [0]

    def label(draft: Draft, top: bool) -> str:
        if draft.kind == "mcq":
            if not top:  # MCQs restart within each case study (as printed)
                n = counters.get("child mcq", 0) + 1
                counters["child mcq"] = n
                return f"MCQ {n}"
            mcq_counter[0] += 1
            return f"MCQ {mcq_counter[0]}"
        if not top:
            counters_key = "child"
            n = counters.get(counters_key, 0) + 1
            counters[counters_key] = n
            return f"Q{n}"
        prefix = draft.prefix
        last = counters.get(prefix, 0)
        number = re.match(r"\d+", draft.source)
        suffix = draft.source[number.end() :] if number else ""
        if prefix == "CS" or number is None:
            n = last + 1
        else:
            n = int(number.group())
            if n <= last and not suffix or f"{prefix} {n}{suffix}" in used:
                n = last + 1
                suffix = ""
        counters[prefix] = max(last, n)
        text = f"{prefix} {n}{suffix}" if prefix != "Q" else f"Q{n}"
        used.add(text)
        return text

    def build(draft: Draft, top: bool) -> ExtractedItem:
        number = label(draft, top)
        if draft.kind == "case_scenario":
            counters["child"] = counters["child mcq"] = 0
        children = tuple(build(child, False) for child in draft.children)
        meta = {k: v for k, v in draft.meta.items() if k != "stem"}
        if draft.source and number.split()[-1].lstrip("Q") != draft.source:
            meta["source_number"] = draft.source
        if draft.title:
            meta["title"] = draft.title
        question_lines = draft.question
        if draft.kind == "mcq":
            question_lines = draft.meta.get("stem") or draft.question
        title_text = draft.title
        text = join_lines(question_lines)
        if title_text and draft.kind == "illustration":
            text = f"{title_text}\n{text}".strip()
        if draft.kind == "case_scenario" and children:
            text = "\n".join(
                [join_lines(draft.question)] + [c.question_text for c in children]
            ).strip()
        # A case study's pages run from its facts through its questions.
        all_question = draft.question + [ln for c in draft.children for ln in c.question]
        answer = draft.answer or None
        # A keyed MCQ links to its key's page (no answer text: the key list is shared).
        answer_span = (
            span_of(answer) if answer else span_of([draft.key_line]) if draft.key_line else None
        )
        options = None
        if draft.options is not None:
            options = tuple(join_lines(option) for option in draft.options)
        return ExtractedItem(
            kind=draft.kind,
            number=number,
            question=span_of(all_question),
            answer=answer_span,
            question_text=text,
            answer_text=join_lines(answer) if answer else None,
            mcq_options=options,
            mcq_key=draft.key,
            children=children,
            blocks=blocks_of(all_question) + (blocks_of(answer) if answer else ()),
            warnings=tuple(draft.warnings),
            meta=meta,
        )

    items = []
    for draft in drafts:
        if not draft.question and not draft.children:
            dropped.append(f"{draft.prefix} {draft.source}".strip())
            continue
        items.append(build(draft, True))
    return tuple(items)


EXTRACTORS = {"study_material": extract}
