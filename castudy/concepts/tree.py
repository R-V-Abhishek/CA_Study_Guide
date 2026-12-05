"""Concept-tree builder (lane A). Contract frozen in L0; lane A replaces the bodies.

Pure functions: no database, network or clock (contract 2).

Source of titles and topics is the module "DETAILED CONTENTS" (S2): `title ..... C.p` lines
with a chapter-relative page label. Chapters and units come from each file's manifest `part`
(plus `Unit n:` lines for single-file chapters). Page spans are PDF pages: a file's printed
labels give an offset (label page - PDF page), and every topic title is checked against the
text near its page (S1).
"""

import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from castudy.concepts.models import (
    EDITION,
    ConceptKind,
    ConceptNode,
    ConceptSource,
    ConceptTree,
    SourceFile,
    normalise_title,
    path_from_part,
)
from castudy.concepts.papers import P6_CHAPTERS, PAPER_TITLES, classify_part

# ---------------------------------------------------------------------------------------
# contents parsing

_DOTS = re.compile(r"\.{4,}")
_AFTER_DOTS = re.compile(r"^[\s.]*(?:(?P<c>\d+)\.(?P<p>\d+)|\d+\.?)?\s*$")
_CHAPTER = re.compile(r"^chapter\s*[-–—]?\s*(\d+)\s*[:–—-]?\s*(.*)$", re.I)
_UNIT = re.compile(r"^(?i:unit)[\s-]*(?:(\d+)|([IVX]+))\b\s*[:–—-]*\s*(.*)$")
_NUMBER = re.compile(r"^(\d{1,3}(?:\.\d{1,3})*)\.?\s+(\S.*)$")
_BOILERPLATE = re.compile(r"^(?:©.*|[\d.]*[ivxlc]+(?:\s+[ivxlc]+)?)$", re.I)
_ROMAN = {"I": 1, "V": 5, "X": 10}
_PART_RE = re.compile(r"^(?:(M\d+)/)?Ch(\d+)(?:/U(\d+))?(?:/(.+))?$")
_TITLE_PREFIX = re.compile(r"^(?:chapter|unit)\s*[-–—]?\s*\d+\s*[:–—-]?\s*", re.I)
_LABEL_AT_TOP = re.compile(r"(?<![\d.])(\d+)\.(\d+)(?!\d)")

Key = tuple[str | None, int]  # (module, chapter number)


def _leader(line: str) -> tuple[str, tuple[int, int] | None] | None:
    """(title, (chapter, page) label or None) for a `title ..... C.p` line, else None."""
    dots = _DOTS.search(line)
    if dots is None:
        return None
    after = _AFTER_DOTS.match(line[dots.end() :])
    if after is None:
        return None
    label = (int(after.group("c")), int(after.group("p"))) if after.group("c") else None
    return line[: dots.start()].rstrip(" ."), label


def _roman(text: str) -> int:
    total = 0
    for i, ch in enumerate(text):
        value = _ROMAN[ch]
        total += -value if i + 1 < len(text) and _ROMAN[text[i + 1]] > value else value
    return total


@dataclass
class TopicC:
    num: tuple[int, ...]
    title: str
    page: int | None  # chapter-relative page label (None when missing or another chapter's)


@dataclass
class UnitC:
    num: int
    title: str
    page: int | None
    topics: list[TopicC] = field(default_factory=list)


@dataclass
class ChapterC:
    num: int
    title: str
    topics: list[TopicC] = field(default_factory=list)  # before the first unit line
    units: dict[int, UnitC] = field(default_factory=dict)


def _region(pages: Sequence[str]) -> list[str]:
    lines: list[str] = []
    for page in pages:
        lines += [ln.strip() for ln in page.splitlines()]
    for i, ln in enumerate(lines):
        if re.match(r"^detailed\s+contents", ln, re.I):
            return lines[i + 1 :]
    for i, ln in enumerate(lines):  # P2: no "DETAILED CONTENTS" heading
        if re.match(r"^CHAPTER\s*\d+", ln) and any(_leader(x) for x in lines[i + 1 : i + 4]):
            return lines[i:]
    return []


def _kind(line: str) -> str | None:
    if _CHAPTER.match(line):
        return "chapter"
    if _UNIT.match(line):
        return "unit"
    if _NUMBER.match(line):
        return "number"
    return None


class _Contents:
    """Parse one module's contents lines into chapters, units and numbered entries."""

    def __init__(self) -> None:
        self.chapters: dict[int, ChapterC] = {}
        self.chapter: ChapterC | None = None
        self.unit: UnitC | None = None

    def parse(self, pages: Sequence[str]) -> dict[int, ChapterC]:
        pend: list[str] = []
        for line in _region(pages):
            if not line or _BOILERPLATE.match(line) or line.lower() == "contents:":
                continue
            if re.match(r"^(?:APPENDIX|ANNEXURE)\b", line) and not _leader(line):
                if pend:  # an appendix list is not part of the chapter's topics
                    self._emit(" ".join(pend), None)
                pend, self.chapter, self.unit = [], None, None
                continue
            if found := _leader(line):
                text, label = found
                if pend and _kind(pend[0]) in ("unit", "number") and not _kind(text):
                    self._emit(" ".join([*pend, text]), label)
                else:
                    if pend:
                        self._emit(" ".join(pend), None)
                    if _kind(text):
                        self._emit(text, label)
                pend = []
            elif _kind(line):
                if pend:
                    self._emit(" ".join(pend), None)
                pend = [line]
            elif pend and len(pend) < 4:
                pend.append(line)
        if pend:
            self._emit(" ".join(pend), None)
        return self.chapters

    def _page(self, label: tuple[int, int] | None) -> int | None:
        if label is None or self.chapter is None or label[0] != self.chapter.num:
            return None
        return label[1]

    def _emit(self, text: str, label: tuple[int, int] | None) -> None:
        if m := _CHAPTER.match(text):
            num = int(m.group(1))
            self.chapter = self.chapters.setdefault(num, ChapterC(num, normalise_title(m.group(2))))
            self.unit = None
        elif self.chapter is None:
            return
        elif m := _UNIT.match(text):
            num = int(m.group(1)) if m.group(1) else _roman(m.group(2))
            title = normalise_title(m.group(3))
            self.unit = self.chapter.units.setdefault(num, UnitC(num, title, self._page(label)))
        elif m := _NUMBER.match(text):
            number = tuple(int(x) for x in m.group(1).split("."))
            topic = TopicC(number, normalise_title(m.group(2)), self._page(label))
            (self.unit.topics if self.unit else self.chapter.topics).append(topic)


def _first_level(entries: list[TopicC]) -> list[TopicC]:
    """The shallowest numbered level that occurs at least twice (a stray line cannot hide it)."""
    if not entries:
        return []
    depths = Counter(len(t.num) for t in entries)
    level = min((d for d, n in depths.items() if n >= 2), default=min(depths))
    return [t for t in entries if len(t.num) == level]


# ---------------------------------------------------------------------------------------
# page layer


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


class _Pages:
    """Normalised page text of one file, for the S1 check and heading search."""

    def __init__(self, file: SourceFile) -> None:
        self.file = file
        self.count = len(file.pages)
        self._norm: dict[int, str] = {}

    def has(self, phrase: str, lo: int, hi: int) -> bool:
        return self.find(phrase, lo, hi) is not None

    def find(self, phrase: str, lo: int, hi: int) -> int | None:
        needle = f" {phrase} "
        for page in range(max(1, lo), min(self.count, hi) + 1):
            if page not in self._norm:
                self._norm[page] = f" {_norm(self.file.pages[page - 1])} "
            if needle in self._norm[page]:
                return page
        return None


def _offset(file: SourceFile, chapter: int) -> int | None:
    """Most common (printed label page - PDF page) over the chapter's labels in page headers."""
    votes: Counter[int] = Counter()
    for page_no, text in enumerate(file.pages, start=1):
        head = " ".join(text.splitlines()[:2])
        for m in _LABEL_AT_TOP.finditer(head):
            if int(m.group(1)) == chapter:
                votes[int(m.group(2)) - page_no] += 1
    return votes.most_common(1)[0][0] if votes else None


def _words(title: str) -> str:
    return " ".join(_norm(title).split()[:4])


# ---------------------------------------------------------------------------------------
# tree building


@dataclass
class _ChapterFiles:
    file: SourceFile | None = None
    units: dict[int, SourceFile] = field(default_factory=dict)


PagesOf = Callable[[SourceFile], _Pages]


def _node(
    paper: int,
    kind: ConceptKind,
    path: str,
    title: str,
    ordinal: int,
    source: ConceptSource,
    *,
    file: SourceFile | None = None,
    span: tuple[int, int] | None = None,
    children: Sequence[ConceptNode] = (),
) -> ConceptNode:
    return ConceptNode(
        paper=paper,
        kind=kind,
        path=path,
        title=title,
        ordinal=ordinal,
        source=source,
        document_sha256=file.sha256 if file else None,
        page_start=span[0] if span else None,
        page_end=span[1] if span else None,
        children=tuple(children),
    )


def _file_title(file: SourceFile | None) -> str:
    """A file's own title without its `Chapter n:`/`Unit n:` prefix ('' when it has none)."""
    if file is None or not _TITLE_PREFIX.match(file.title):
        return ""
    return normalise_title(_TITLE_PREFIX.sub("", normalise_title(file.title)))


def _topics(
    paper: int,
    scope: str,
    entries: list[TopicC],
    pages: _Pages,
    offset: int | None,
    scope_span: tuple[int, int],
    warnings: list[str],
) -> list[ConceptNode]:
    """Topic nodes of a chapter or unit: the shallowest numbered level, with page spans."""
    chosen = _first_level(entries)
    first, last = scope_span
    starts: list[int] = []
    sources: list[ConceptSource] = []
    for t in chosen:
        label = f"{scope} {'.'.join(map(str, t.num))}"
        prev = starts[-1] if starts else first
        start = t.page - offset if t.page is not None and offset is not None else None
        source: ConceptSource = "contents"
        phrase = _words(t.title)
        if start is None or not 1 <= start <= pages.count:
            found = pages.find(phrase, prev, last) if phrase else None
            reason = "no usable page label"
            if found is None:
                warnings.append(f"{label}: {reason}; title not found, placed at page {prev}")
                start = prev
            else:
                warnings.append(f"{label}: {reason}; placed by heading at page {found}")
                start, source = found, "heading"
        elif phrase and not pages.has(phrase, start - 2, start + 2):
            found = pages.find(phrase, prev, last) if start < prev else None
            if found is None:
                warnings.append(f"{label}: S1 title not within 2 pages of label page {start}")
            else:
                warnings.append(f"{label}: S1 label page {start} out of order; heading at {found}")
                start, source = found, "heading"
        starts.append(start)
        sources.append(source)
    nodes: list[ConceptNode] = []
    seen_numbers: Counter[int] = Counter()
    previous_number = 0
    for i, t in enumerate(chosen):
        number = t.num[-1]
        seen = seen_numbers[number]
        seen_numbers[number] += 1
        tag = f"T{number}" + (chr(ord("a") + seen - 1) if seen else "")
        path = f"{scope}/{tag}"
        if seen:
            warnings.append(f"{path}: duplicate topic number {number} in {scope}")
        elif number < previous_number:
            warnings.append(f"{path}: topic number {number} after {previous_number} in {scope}")
        previous_number = max(previous_number, number)
        end = starts[i + 1] - 1 if i + 1 < len(chosen) else last
        nodes.append(
            _node(
                paper,
                "topic",
                path,
                normalise_title(t.title) or tag,
                i + 1,
                sources[i],
                file=pages.file,
                span=(starts[i], max(starts[i], end)),
            )
        )
    return nodes


def _group_files(files: Sequence[SourceFile]) -> dict[Key, _ChapterFiles]:
    found: dict[Key, _ChapterFiles] = {}
    for f in files:
        kind = classify_part(f.part)
        m = _PART_RE.match(f.part or "")
        if f.category != "study_material" or kind is None or kind.kind != "content" or not m:
            continue
        module, chapter, unit, extra = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        if extra:  # illustrations, test-your-knowledge: mapped to the chapter, not nodes
            continue
        entry = found.setdefault((module, chapter), _ChapterFiles())
        if unit:
            entry.units[int(unit)] = f
        else:
            entry.file = f
    return found


def _contents(files: Sequence[SourceFile]) -> dict[Key, ChapterC]:
    out: dict[Key, ChapterC] = {}
    for f in files:
        if f.category != "study_material" or not (f.part or "").endswith("IP"):
            continue
        module = f.part.split("/")[0] if f.part and "/" in f.part else None
        for number, chapter in _Contents().parse(f.pages).items():
            out[(module, number)] = chapter
    return out


def build_tree(paper: int, files: Sequence[SourceFile], *, edition: str = EDITION) -> ConceptTree:
    """The paper's tree (P1-P5 from the study material, P6 thin tree from its syllabus).

    `files` holds every held study-material file of the paper (P6: its syllabus file), front
    matter included: the module initial pages (`part` ending in `IP`) carry the detailed
    contents the tree is built from (S2). Paths, kinds and sources follow
    `castudy.concepts.models`. Node page spans are PDF pages of `document_sha256`; a chapter
    split over unit files has no document of its own. Every topic title is checked against
    the text near its page (S1); misses go to `ConceptTree.warnings`.
    """
    warnings: list[str] = []
    if paper == 6:
        return _p6_tree(files, edition, warnings)

    contents = _contents(files)
    grouped = _group_files(files)
    caches: dict[str, _Pages] = {}

    def pages_of(f: SourceFile) -> _Pages:
        return caches.setdefault(f.sha256, _Pages(f))

    modules: dict[str | None, list[ConceptNode]] = {}
    for key in sorted(grouped, key=lambda k: (k[0] or "", k[1])):
        module, number = key
        path = f"P{paper}" + (f"/{module}" if module else "") + f"/C{number}"
        c = contents.get(key)
        if c is None:
            warnings.append(f"{path}: chapter not found in the detailed contents")
        siblings = modules.setdefault(module, [])
        siblings.append(
            _chapter_node(
                paper, path, number, grouped[key], c, len(siblings) + 1, pages_of, warnings
            )
        )
    for module, number in contents:
        if (module, number) not in grouped:
            warnings.append(f"P{paper} {module or ''} C{number}: in the contents but has no file")

    children: list[ConceptNode] = []
    if None in modules:
        children = modules[None]
    else:
        for i, module in enumerate(sorted(m for m in modules if m), start=1):
            children.append(
                _node(
                    paper,
                    "module",
                    f"P{paper}/{module}",
                    f"Module {module[1:]}",
                    i,
                    "part",
                    children=modules[module],
                )
            )
    root = _node(paper, "paper", f"P{paper}", PAPER_TITLES[paper], 1, "syllabus", children=children)
    return ConceptTree(edition=edition, paper=paper, root=root, warnings=tuple(warnings))


def _chapter_node(
    paper: int,
    path: str,
    number: int,
    cf: _ChapterFiles,
    c: ChapterC | None,
    ordinal: int,
    pages_of: PagesOf,
    warnings: list[str],
) -> ConceptNode:
    title = _file_title(cf.file) or (c.title if c else "") or f"Chapter {number}"
    if cf.units:
        if cf.file:
            warnings.append(f"{path}: has both a chapter file and unit files")
        units = _unit_file_nodes(paper, path, number, cf, c, pages_of, warnings)
        return _node(paper, "chapter", path, title, ordinal, "part", children=units)
    f = cf.file
    assert f is not None  # grouped chapters have a chapter file or unit files
    pages = pages_of(f)
    span = (1, pages.count)
    if c is None:
        return _node(paper, "chapter", path, title, ordinal, "part", file=f, span=span)
    offset = _offset(f, number)
    if offset is None:
        warnings.append(f"{path}: no printed page labels in the file")
    units = _unit_span_nodes(paper, path, c, pages, offset, warnings)
    first_unit = units[0].page_start if units else None
    scope_end = max(1, first_unit - 1) if first_unit else pages.count
    children = _topics(paper, path, c.topics, pages, offset, (1, scope_end), warnings) + units
    return _node(
        paper, "chapter", path, title, ordinal, "part", file=f, span=span, children=children
    )


def _unit_file_nodes(
    paper: int,
    path: str,
    number: int,
    cf: _ChapterFiles,
    c: ChapterC | None,
    pages_of: PagesOf,
    warnings: list[str],
) -> list[ConceptNode]:
    nodes: list[ConceptNode] = []
    for i, (num, f) in enumerate(sorted(cf.units.items()), start=1):
        upath = f"{path}/U{num}"
        uc = c.units.get(num) if c else None
        if c and uc is None:
            warnings.append(f"{upath}: unit file not found in the contents")
        title = _file_title(f) or (uc.title if uc else "") or f"Unit {num}"
        pages = pages_of(f)
        offset = _offset(f, number)
        if offset is None and uc and uc.page is not None:
            offset = uc.page - 1  # the unit's first printed page opens its file
        children = (
            _topics(paper, upath, uc.topics, pages, offset, (1, pages.count), warnings)
            if uc
            else []
        )
        nodes.append(
            _node(
                paper,
                "unit",
                upath,
                title,
                i,
                "part",
                file=f,
                span=(1, pages.count),
                children=children,
            )  # fmt: skip
        )
    for num in c.units if c else ():
        if num not in cf.units:
            warnings.append(f"{path}/U{num}: unit in the contents but has no file")
    return nodes


def _unit_span_nodes(
    paper: int,
    path: str,
    c: ChapterC,
    pages: _Pages,
    offset: int | None,
    warnings: list[str],
) -> list[ConceptNode]:
    """Units of a single-file chapter (from `Unit n:` lines), with spans inside the file."""
    units = sorted(c.units.values(), key=lambda u: u.num)
    starts: list[int] = []
    for u in units:
        label_page = u.page
        if label_page is None:
            label_page = next((t.page for t in _first_level(u.topics) if t.page is not None), None)
        start = label_page - offset if label_page is not None and offset is not None else None
        if start is None or not 1 <= start <= pages.count:
            warnings.append(f"{path}/U{u.num}: no usable page label for the unit")
            start = starts[-1] if starts else 1
        starts.append(start)
    nodes: list[ConceptNode] = []
    for i, u in enumerate(units):
        end = starts[i + 1] - 1 if i + 1 < len(units) else pages.count
        span = (starts[i], max(starts[i], end))
        upath = f"{path}/U{u.num}"
        topics = _topics(paper, upath, u.topics, pages, offset, span, warnings)
        nodes.append(
            _node(
                paper,
                "unit",
                upath,
                u.title or f"Unit {u.num}",
                i + 1,
                "contents",
                file=pages.file,
                span=span,
                children=topics,
            )  # fmt: skip
        )
    return nodes


def _p6_tree(files: Sequence[SourceFile], edition: str, warnings: list[str]) -> ConceptTree:
    text = _norm(" ".join(p for f in files for p in f.pages))
    paper_title = " ".join(_norm(f.title) for f in files)
    for number, title, phrase in P6_CHAPTERS:
        ok = _norm(phrase) in text if phrase else _norm(title) in paper_title
        if not ok:
            where = "syllabus text" if phrase else "paper title"
            warnings.append(f"P6/C{number}: {title!r} not named in the {where}")
    chapters = [
        _node(6, "chapter", f"P6/C{number}", title, i, "syllabus")
        for i, (number, title, _) in enumerate(P6_CHAPTERS, start=1)
    ]
    root = _node(6, "paper", "P6", PAPER_TITLES[6], 1, "syllabus", children=chapters)
    return ConceptTree(edition=edition, paper=6, root=root, warnings=tuple(warnings))


def map_files(tree: ConceptTree, files: Sequence[SourceFile]) -> dict[str, str]:
    """sha256 -> the concept path a content file covers (chapter or unit), or a reason
    starting with `not content:` (initial pages, crossword, annexure, appendix, copyright,
    notifications) or `practice:` (practice-question files, whose items carry `meta.group`).
    Every file of the paper gets an entry, so exit criterion 2 can count unexplained files."""
    known = tree.by_path()
    out: dict[str, str] = {}
    for f in files:
        if f.category == "syllabus":
            out[f.sha256] = "not content: syllabus"
            continue
        kind = classify_part(f.part)
        if kind is None:
            continue
        if kind.kind == "content":
            path = path_from_part(tree.paper, f.part)
            if path in known:
                out[f.sha256] = path
        elif reason := kind.reason():
            out[f.sha256] = reason
    return out
