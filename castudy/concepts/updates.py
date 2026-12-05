"""Statutory and judicial update parser (lane B)."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from castudy.concepts.citations import citation_keys, item_act
from castudy.concepts.models import ConceptTree, SourceFile, UpdateBlock

_CHAPTER_CAPS = re.compile(r"^CHAPTER(?:[\s-]+CHAPTER)?[\s-]+(\d{1,2})(?:\s+(\d{1,2}))?\s*$")
_CHAPTER_MIXED = re.compile(r"^Chapter[\s-]*(\d{1,2})\s*[:.-]\s*(\S.*)$")
_PART = re.compile(r"^PART\s*-?\s*(II|I)\b")
_NUMBERED = re.compile(r"^(\d{1,2})\.(?:\s+(\S.*)|\s*)$")
_STOP = {"and", "of", "the", "under", "to", "in", "for", "on", "a"}
_PREFIX = re.compile(r"^chapter\s*\d+\s*")
_MAX_TITLE_LINES = 3


def _norm(text: str) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return _PREFIX.sub("", text.strip()).strip()


def _tokens(text: str) -> list[str]:
    return [t for t in _norm(text).split() if t not in _STOP]


def _strict(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    prefix = len(short) >= 3 and long[: len(short)] == short
    return prefix or SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio() >= 0.9


def _loose(a: str, b: str) -> bool:
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return False
    small, large = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(ta & tb) / len(ta | tb) >= 0.5 or (len(small) >= 2 and small <= large):
        return True
    return SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio() >= 0.7


def resolve_chapter(
    tree: ConceptTree, number: int | None, title: str, part: str | None
) -> str | None:
    """Chapter path for an update heading: by normalised title, else by number with a loose title.

    P5 headings sit under a Part: Part II (Customs and FTP) is module 4, Part I the rest.
    """
    chapters = [
        c
        for c in tree.chapters()
        if tree.paper != 5 or part is None or ("/M4/" in c.path) == (part == "II")
    ]
    if title:
        hits = [c.path for c in chapters if _strict(c.title, title)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            exact = [c.path for c in chapters if _norm(c.title) == _norm(title)]
            return exact[0] if len(exact) == 1 else None
    if number is not None:
        numbered = [c for c in chapters if re.search(rf"/C{number}$", c.path)]
        if len(numbered) == 1 and (not title or _loose(numbered[0].title, title)):
            return numbered[0].path
    return None


@dataclass
class _Block:
    title: str
    start: int
    end: int
    lines: list[str] = field(default_factory=list)


@dataclass
class _Chapter:
    label: str
    path: str | None
    title: str
    preamble: _Block
    blocks: list[_Block] = field(default_factory=list)


def _heading(lines: list[str], i: int) -> tuple[int, str, str, int] | None:
    """A chapter heading at line i: (number, label suffix, title, lines used)."""
    line = lines[i].strip()
    if m := _CHAPTER_CAPS.match(line):
        number = int(m.group(2) or m.group(1))
        title: list[str] = []
        for nxt in lines[i + 1 : i + 1 + _MAX_TITLE_LINES]:
            nxt = nxt.strip()
            if not nxt or nxt != nxt.upper() or _NUMBERED.match(nxt):
                break
            title.append(nxt)
        return number, str(number), " ".join(title), 1 + len(title)
    if m := _CHAPTER_MIXED.match(line):
        return int(m.group(1)), m.group(1), m.group(2).strip(), 1
    return None


def _parse_file(file: SourceFile, tree: ConceptTree | None) -> list[UpdateBlock]:
    assert file.paper is not None
    kind = "statutory_update" if file.category == "statutory_update" else "judicial_update"
    attempt = file.attempt or file.edition or ""
    chapters: list[_Chapter] = []
    loose = _Chapter("", None, "", _Block("", 1, 1))  # judicial blocks before any chapter
    current = loose
    part: str | None = None
    last = 0
    block: _Block | None = None
    for page_no, text in enumerate(file.pages, 1):
        lines = text.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            i += 1
            if not line:
                continue
            if m := _PART.match(line):
                part = m.group(1)
                block = None
                continue
            if head := _heading(lines, i - 1):
                number, suffix, title, used = head
                i += used - 1
                label = f"Part {part} CHAPTER {suffix}" if part else f"CHAPTER {suffix}"
                path = resolve_chapter(tree, number, title, part) if tree else None
                current = _Chapter(label, path, title, _Block(title, page_no, page_no))
                chapters.append(current)
                block = None
                last = 0 if kind == "statutory_update" else last
                continue
            numbered = _NUMBERED.match(line)
            if numbered:
                n = int(numbered.group(1))
                # Judicial updates number cases across chapters; statutory ones restart at 1.
                restart = n == 1 and kind == "statutory_update" and current is not loose
                allowed = kind == "judicial_update" or current is not loose
                if allowed and (n == last + 1 or restart):
                    title_text = numbered.group(2) or (lines[i].strip() if i < len(lines) else "")
                    last = n
                    block = _Block(title_text[:300], page_no, page_no, [line])
                    current.blocks.append(block)
                    continue
            target = block or current.preamble
            target.lines.append(line)
            target.end = page_no
    if loose.blocks:
        chapters.insert(0, loose)
    out: list[UpdateBlock] = []
    for chapter in chapters:
        blocks = chapter.blocks or ([chapter.preamble] if chapter.preamble.lines else [])
        for b in blocks:
            body = "\n".join(b.lines)
            act = item_act(file.attempt, file.edition, body)
            keys = sorted(citation_keys(body, paper=file.paper, it_act=act))
            out.append(
                UpdateBlock(
                    document_sha256=file.sha256,
                    kind=kind,  # type: ignore[arg-type]
                    paper=file.paper,
                    attempt=attempt,
                    path=chapter.path,
                    chapter_label=chapter.label,
                    title=b.title,
                    keys=tuple(keys),
                    page_start=b.start,
                    page_end=b.end,
                )
            )
    return out


def parse_updates(
    files: Sequence[SourceFile], trees: Mapping[int, ConceptTree]
) -> list[UpdateBlock]:
    """Amendment/update blocks of every `statutory_update` and `judicial_update` file (S6).

    Updates group their content under study-material chapter headings ("CHAPTER 2" + title;
    P5 also "PART I: GOODS AND SERVICES TAX" / "PART II: CUSTOMS ..."). A heading resolves to a
    chapter path in the current tree by normalised title first (older editions number chapters
    differently), then by number when that chapter's title also loosely matches; otherwise the
    block's `path` is None. Each numbered amendment under a chapter is one block (a chapter
    without numbered amendments is one block). `keys` use the Act the update is written under.
    """
    out: list[UpdateBlock] = []
    for file in files:
        if file.category not in ("statutory_update", "judicial_update") or file.paper is None:
            continue
        out.extend(_parse_file(file, trees.get(file.paper)))
    return out
