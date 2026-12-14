"""Examiners' comments family (A1 lane C; analysis 10): page texts -> comment records.

Pure: no database, no ICAI text kept anywhere. A file holds one Group's comments, a block
per paper (`PAPER – 4 : ...`), each with optional "General" remarks, then "Question N.(a)"
comments. Papers 1-5 key `Question 3.(a)(ii)`; paper 6 keys `Question 1.6` (case scenario 1,
question 6). A file may carry other content before the comments (the May-2024-style
suggested-answer volume); everything before the comments title page is ignored and counted.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

TITLE = re.compile(
    r"^EXAMINERS?[’'`]?S?\s+COMMENTS?\s+ON\s+THE\s+PERFORMANCE(?:\s+OF\s+(?:THE\s+)?EXAMINEES)?\s*$",
    re.IGNORECASE,
)
RUNNING_HEAD = re.compile(
    r"^SUGGESTED\s+ANSWERS?\s+(?:EXAMINERS?[’'`]?S?\s+COMMENTS?$|FINAL\s+EXAMINATION\b)",
    re.IGNORECASE,
)
PAPER_HEAD = re.compile(r"^PAPER\s*[-–−—‒]\s*(\d)\b")
GENERAL = re.compile(r"^General\b[\s:.]*$", re.IGNORECASE)
SPECIFIC = re.compile(r"^Specific\s+Comments\b", re.IGNORECASE)
WISE = re.compile(r"^Question[-\s]wise\b", re.IGNORECASE)
PAGE_NO = re.compile(r"^\d{1,3}$")
QUESTION = re.compile(
    r"^Question\s+(\d{1,2})(?:\s*\.(?:(\d{1,2})(?!\d))?|(?=\())\s*((?:\((?:[a-h]|[ivx]{1,4})\)\s*)*)"
)
PART = re.compile(r"^\(([a-h]|[ivx]{1,4})\)\s*(.*)$")
ALT_WORD = re.compile(r"^\(?\s*or\b", re.IGNORECASE)
ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")

REFERENCE = re.compile(
    r"\b(?:Ind\s*AS|IFRS|SQC|SRE|SAE|SRS|SA|AS)[\s-]?(\d{1,4})\b"
    r"|\b[Ss]ections?\s+(\d{1,3}[A-Z]{0,3}(?:\(\w+\))?)"
    r"|\b(CARO\s*2020)\b|\b(Schedule\s+[IVX]+)\b"
)
SUBJECT = re.compile(
    r"\b(?:question|part)s?(?:\s+\w+){0,3}?\s+(?:on|relates?\s+to|related\s+to|based\s+on|"
    r"relating\s+to|regarding)\s+(?:the\s+)?(?:concept\s+of\s+|topic\s+of\s+)?"
    r"([^,.;:‘’'(]{3,60})",
    re.IGNORECASE,
)
HEADING = re.compile(r"^([A-Z][^:.]{3,80}):")


@dataclass(frozen=True)
class ParsedComment:
    paper: int
    question: str | None  # "Q3", paper 6 "Q1.6"; None: paper-level remarks
    parts: tuple[str, ...]  # ("(a)", "(ii)")
    alt: bool  # the "Or" alternative of the same part
    text: str
    page_start: int
    page_end: int
    topic_phrase: str | None

    @property
    def number(self) -> str | None:
        if self.question is None:
            return None
        return self.question + "".join(self.parts) + (" alt" if self.alt else "")


@dataclass
class ParsedFile:
    comments: list[ParsedComment] = field(default_factory=list)
    papers_found: list[int] = field(default_factory=list)
    first_page: int = 1  # first page of the comments (earlier pages are other content)
    ignored_pages: int = 0
    pages: int = 0  # pages in the file
    notes: list[str] = field(default_factory=list)


@dataclass
class _Open:
    paper: int
    question: str | None
    parts: tuple[str, ...]
    alt: bool
    lines: list[str]
    page_start: int
    page_end: int

    def close(self) -> ParsedComment | None:
        text = _join(self.lines)
        if not text:
            return None
        return ParsedComment(
            self.paper,
            self.question,
            self.parts,
            self.alt,
            text,
            self.page_start,
            self.page_end,
            topic_phrase(text),
        )


def _join(lines: Sequence[str]) -> str:
    out = ""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if out.endswith("-") and line[:1].islower():
            out += line
        else:
            out = f"{out} {line}" if out else line
    return re.sub(r"\s+", " ", out).strip()


def topic_phrase(text: str) -> str | None:
    """The short phrase naming the provision or topic, from the comment's opening words."""
    head = text[:300]
    for match in REFERENCE.finditer(head):
        label = re.sub(r"\s+", " ", match.group(0)).strip(" ,;")
        label = re.sub(r"^(Ind) ?AS", r"\1 AS", label)
        label = re.sub(r"^(IFRS|SQC|SRE|SAE|SRS|SA|AS)[\s-]?(\d)", r"\1 \2", label)
        if label.lower().startswith("section"):
            label = "section " + label.split(None, 1)[1]
        return label
    subject = SUBJECT.search(head)
    if subject:
        phrase = re.split(
            r"\s+(?:was|were|is|are|should|which|that|where|when)\b", subject.group(1)
        )[0]
        if len(phrase) >= 58:
            phrase = phrase[:58].rsplit(" ", 1)[0]
        phrase = re.sub(r"\s+(?:and|the|a|an|in|of|for|but|to)$", "", phrase.strip(" -"))
        return phrase or None
    heading = HEADING.match(text)
    return heading.group(1).strip() if heading else None


def _successor(label: str) -> str | None:
    if label in ROMAN:
        index = ROMAN.index(label) + 1
        return ROMAN[index] if index < len(ROMAN) else None
    if len(label) == 1 and "a" <= label < "h":
        return chr(ord(label) + 1)
    return None


def _next_label(parts: tuple[str, ...], label: str) -> tuple[str, ...] | None:
    """The part path `label` continues from `parts`, or None when it only reads as text."""
    if not parts:
        return (f"({label})",) if label == "a" else None
    for depth in range(len(parts), 0, -1):
        successor = _successor(parts[depth - 1].strip("()"))
        if successor == label:
            return (*parts[: depth - 1], f"({label})")
    return None


def _clean_pages(pages: Sequence[tuple[int, str]]) -> list[tuple[int, str]]:
    """(page, line) pairs without running heads, the comments title and page numbers."""
    out: list[tuple[int, str]] = []
    for page_no, text in pages:
        lines = [line.strip() for line in text.splitlines()]
        while lines and not lines[-1]:
            lines.pop()
        if lines and PAGE_NO.match(lines[-1]):
            lines.pop()
        for line in lines:
            if not line or RUNNING_HEAD.match(line) or TITLE.match(line) or WISE.match(line):
                continue
            out.append((page_no, line))
    return out


def parse_comment_file(
    pages: Sequence[tuple[int, str]], expected_papers: Sequence[int]
) -> ParsedFile:
    """Parse one comment file; `pages` are (page_no, text) in order."""
    result = ParsedFile()
    start = next(
        (
            page_no
            for page_no, text in pages
            if any(TITLE.match(line.strip()) for line in text.splitlines())
        ),
        None,
    )
    if start is None:
        result.notes.append("no comments title page: parsed the whole file")
        start = pages[0][0] if pages else 1
    result.first_page = start
    kept = [(n, t) for n, t in pages if n >= start]
    result.pages = len(pages)
    result.ignored_pages = len(pages) - len(kept)

    paper: int | None = None
    state = "before"  # before | header | general | specific | question
    current: _Open | None = None

    def close() -> None:
        nonlocal current
        if current is not None:
            comment = current.close()
            if comment is not None:
                result.comments.append(comment)
        current = None

    for page_no, line in _clean_pages(kept):
        head = PAPER_HEAD.match(line)
        if head:
            close()
            paper = int(head.group(1))
            if paper not in result.papers_found:
                result.papers_found.append(paper)
            state = "header"
            continue
        if paper is None:
            continue
        if state == "header":
            if GENERAL.match(line):
                state = "general"
                current = _Open(paper, None, (), False, [], page_no, page_no)
                continue
            if SPECIFIC.match(line):
                state = "specific"
                continue
        if SPECIFIC.match(line):
            close()
            state = "specific"
            continue
        question = QUESTION.match(line)
        if question:
            close()
            number, sub, labels = question.groups()
            parts = tuple(re.findall(r"\(([a-h]|[ivx]+)\)", labels))
            label = f"Q{number}" + (f".{sub}" if sub else "")
            current = _Open(
                paper,
                label,
                tuple(f"({p})" for p in parts),
                False,
                [line[question.end() :]],
                page_no,
                page_no,
            )
            state = "question"
            continue
        if current is None or state not in ("general", "question"):
            continue  # header continuation lines and stray text
        part = PART.match(line) if state == "question" else None
        if part and current.question and not ("." in current.question and not current.parts):
            label, rest = part.groups()
            last = current.parts[-1].strip("()") if current.parts else None
            if last is not None and label == last and ALT_WORD.match(rest):
                follows: tuple[str, ...] | None = current.parts
                alt = True
            else:
                follows, alt = _next_label(current.parts, label), False
            if follows is not None:
                question_label = current.question
                close()
                current = _Open(paper, question_label, follows, alt, [rest], page_no, page_no)
                continue
        current.lines.append(line)
        current.page_end = page_no
    close()

    for number in expected_papers:
        if number not in result.papers_found:
            result.notes.append(f"paper {number}: no header found")
    return result
