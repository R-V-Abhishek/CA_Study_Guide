"""Lane A: parsers for www.icai.org/post/... listing pages.

Every page keeps its content in `div.container.shadow`, as nested `<ul>` lists whose items
are either links or labels ("MODULE 1", "(Applicable for May 2027 Exam Onwards)",
"November 2026", "GROUP I"). A list is labelled either by the `<li>` that contains it or,
when ICAI closes that `<li>` early, by the `<li>` just before it. The labels above a link,
the page breadcrumb and the link text are the metadata; CDN file names are never read.
Links inside HTML comments are Comment nodes to BeautifulSoup and so never seen.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup, Comment, Tag
from bs4.element import NavigableString

from castudy.acquire.models import (
    CDN_HOST,
    Category,
    DiscoveredLink,
    Language,
    ParseResult,
    Role,
    attempts_in,
    group_in,
    normalise_url,
    paper_in,
    upload_id_from_url,
)
from castudy.acquire.parsers import Route, route

_POST = r"https://www\.icai\.org/post/"
SM_INDEX = _POST + r"sm-final-paper[1-6]"
SM_ARCHIVES = _POST + r"sm-final-paper[1-6]-archives"
# English edition pages only: Hindi ones are `hm-…` or carry "hindi" in the slug.
SM_EDITION = _POST + r"sm-final-p[1-6]-(?![a-z0-9-]*hindi)[a-z0-9-]+"
IBS = _POST + r"19442"
QUESTION_PAPERS = _POST + r"question-papers-final-course"
SA_INDEX = _POST + r"suggested-answer-final-course"
SA_ATTEMPT = _POST + r"sugg-ans-final-(?![a-z0-9-]*hindi)[a-z]+\d{4}"
CSB_INDEX = _POST + r"csb-final-course"
CSB_EDITION = _POST + r"bos-csb-final-[a-z]+\d{4}"
SYLLABUS = _POST + r"syllabus-nset-final"


# ------------------------------------------------------------------ page scanning


@dataclass(frozen=True)
class _Anchor:
    url: str
    text: str
    # List labels above the link, outermost first.
    labels: tuple[str, ...]


@dataclass(frozen=True)
class _Page:
    url: str
    # Breadcrumb, else the first centred heading.
    title: str
    # Breadcrumb and centred headings together, for "Applicable for …" lookups.
    headings: str
    anchors: list[_Anchor]


def _squash(text: str) -> str:
    return " ".join(text.split())


def _own_text(item: Tag) -> str:
    """The text of a list item without its nested lists."""
    parts: list[str] = []
    for child in item.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag) and child.name not in ("ul", "ol"):
            parts.append(child.get_text(" "))
    return _squash(" ".join(parts))


def _list_label(lst: Tag) -> Tag | None:
    """The `<li>` that labels list `lst`: its parent, or the `<li>` closed just before it."""
    if isinstance(lst.parent, Tag) and lst.parent.name == "li":
        return lst.parent
    sibling = lst.find_previous_sibling(True)
    while isinstance(sibling, Tag) and sibling.name in ("ul", "ol"):
        sibling = sibling.find_previous_sibling(True)
    if isinstance(sibling, Tag) and sibling.name == "li":
        return sibling
    return None


def _labels(anchor: Tag, container: Tag) -> tuple[str, ...]:
    found: list[str] = []
    node: Tag | None = anchor.find_parent("li")
    while node is not None and container in node.parents:
        lst = node.parent
        if not isinstance(lst, Tag) or lst.name not in ("ul", "ol"):
            break
        label = _list_label(lst)
        if label is None:
            # A list without a label of its own: keep climbing from the list itself.
            node = lst.find_parent("li")
            continue
        text = _own_text(label)
        if text:
            found.append(text)
        node = label
    return tuple(reversed(found))


def _scan(url: str, html: str) -> _Page:
    soup = BeautifulSoup(html, "lxml")
    crumb = soup.select_one("nav[aria-label=breadcrumb]")
    container = soup.select_one("div.container.shadow")
    centred = [] if container is None else container.select("td[align=center]")
    heading_texts = [_squash(td.get_text(" ")) for td in centred]
    crumb_text = _squash(crumb.get_text(" ")) if crumb is not None else ""
    title = crumb_text or next((text for text in heading_texts if text), "")
    anchors: list[_Anchor] = []
    seen: set[str] = set()
    # No content container means the page layout changed: report nothing rather than
    # pick up site navigation; the completeness report flags the empty listing.
    if container is None:
        return _Page(url, title, " ".join([crumb_text, *heading_texts]), anchors)
    for a in container.find_all("a", href=True):
        href = str(a["href"])
        if not href.strip() or href.strip().startswith(("#", "mailto:", "javascript:")):
            continue
        target = normalise_url(href, url)
        if urlsplit(target).scheme not in ("http", "https") or target in seen:
            continue
        seen.add(target)
        anchors.append(_Anchor(target, _squash(a.get_text(" ")), _labels(a, container)))
    return _Page(url, title, " ".join([crumb_text, *heading_texts]), anchors)


def _is_file(url: str) -> bool:
    parts = urlsplit(url)
    return parts.netloc == CDN_HOST or parts.path.lower().endswith(".pdf")


def _is_hindi(*texts: str) -> bool:
    return any("hindi" in text.lower() for text in texts)


# ------------------------------------------------------------------ metadata helpers

_MONTH_NAME = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
# "May/ September 2025", "May and November 2027", "May, 2026": the first month takes the
# year that follows the whole run of months.
_SHARED_YEAR = re.compile(
    rf"\b({_MONTH_NAME})(?:\s*(?:/|&|,|\band\b)\s*{_MONTH_NAME})*[\s,/-]*((?:19|20)\d{{2}})\b",
    re.IGNORECASE,
)


def _first_attempt(text: str) -> str | None:
    """The first exam attempt named in `text`, reading "May/ September 2025" as May 2025."""
    match = _SHARED_YEAR.search(text)
    if match is None:
        return None
    found = attempts_in(f"{match.group(1)} {match.group(2)}")
    return found[0] if found else None


def _applicable(texts: tuple[str, ...] | list[str]) -> str | None:
    """Edition: the first attempt of the innermost "Applicable/Relevant for …" label."""
    for text in reversed(texts):
        if re.search(r"\b(applicable|relevant)\b", text, re.IGNORECASE):
            found = _first_attempt(text)
            if found is not None:
                return found
    return None


def _paper(anchor: _Anchor, page: _Page) -> int | None:
    for text in (anchor.text, *reversed(anchor.labels), page.title):
        found = paper_in(text)
        if found is not None:
            return found
    return None


def _group(anchor: _Anchor) -> Literal[1, 2] | None:
    for text in (anchor.text, *reversed(anchor.labels)):
        found = group_in(text)
        if found is not None:
            return found
    return None


def _attempt(anchor: _Anchor, page: _Page) -> str | None:
    for text in (anchor.text, *reversed(anchor.labels), page.title):
        found = attempts_in(text)
        if found:
            return found[0]
    return None


def _update_kind(text: str) -> Category | None:
    lowered = text.lower()
    if "corrigend" in lowered:
        return "sm_corrigendum"
    if re.search(r"statutory\s+update", lowered):
        return "statutory_update"
    if re.search(r"judicial\s+update", lowered):
        return "judicial_update"
    return None


def _title(anchor: _Anchor) -> str:
    if anchor.text:
        return anchor.text
    return unquote(urlsplit(anchor.url).path.rsplit("/", 1)[-1]) or anchor.url


def _link(
    anchor: _Anchor,
    page: _Page,
    category: Category,
    role: Role,
    *,
    paper: int | None = None,
    group_no: Literal[1, 2] | None = None,
    attempt: str | None = None,
    edition: str | None = None,
    part: str | None = None,
) -> DiscoveredLink:
    language: Language = "hi" if _is_hindi(anchor.text, *anchor.labels, page.title) else "en"
    return DiscoveredLink(
        url=anchor.url,
        category=category,
        title=_title(anchor),
        context=(page.title, *anchor.labels) if page.title else anchor.labels,
        paper=paper,
        group_no=group_no if paper is None else None,
        attempt=attempt,
        edition=edition,
        language=language,
        role=role,
        part=part,
        upload_id=upload_id_from_url(anchor.url),
    )


# ------------------------------------------------------------------ study material


def _sm_link(anchor: _Anchor, page: _Page, edition: str | None) -> DiscoveredLink:
    """A study-material PDF, corrigendum or update listed on an index or archives page."""
    kind = _update_kind(anchor.text)
    if kind is None:
        return _link(
            anchor, page, "study_material", "reference",
            paper=_paper(anchor, page), edition=edition, part=_part(anchor),
        )  # fmt: skip
    found = attempts_in(anchor.text)
    return _link(
        anchor, page, kind, "corrigendum" if kind == "sm_corrigendum" else "reference",
        paper=_paper(anchor, page), edition=edition, attempt=found[0] if found else None,
    )  # fmt: skip


def _sm_listing(url: str, html: str, *, follow_editions: bool) -> ParseResult:
    page = _scan(url, html)
    links: list[DiscoveredLink] = []
    follow: list[str] = []
    for anchor in page.anchors:
        if _is_file(anchor.url):
            links.append(_sm_link(anchor, page, _applicable(anchor.labels)))
        elif follow_editions and _is_edition_or_archives(anchor):
            follow.append(anchor.url)
    return ParseResult(links=links, follow=follow)


def _is_edition_or_archives(anchor: _Anchor) -> bool:
    if _is_hindi(anchor.text, anchor.url) or "/post/hm-" in anchor.url:
        return False
    return any(re.fullmatch(p, anchor.url) for p in (SM_EDITION, SM_ARCHIVES))


def parse_sm_index(url: str, html: str) -> ParseResult:
    """`post/sm-final-paperN`: edition pages to follow; corrigenda and updates under them."""
    return _sm_listing(url, html, follow_editions=True)


def parse_sm_archives(url: str, html: str) -> ParseResult:
    """`post/sm-final-paperN-archives`: older editions; only their direct PDFs are recorded."""
    return _sm_listing(url, html, follow_editions=False)


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
_MODULE = re.compile(r"\bmodule[\s.:-]*(\d+)\b", re.IGNORECASE)
_CHAPTER = re.compile(r"^chapter[\s.:-]*(\d+)\b", re.IGNORECASE)
_UNIT = re.compile(r"^unit[\s.:-]*(\d+)\b", re.IGNORECASE)
_ANNEX = re.compile(r"^annexure\b[\s.:-]*(\d*)", re.IGNORECASE)
_PART = re.compile(r"^part[\s.:-]*(iv|v|i{1,3}|\d+)\b", re.IGNORECASE)
# Front and back matter with no chapter number: (pattern on link text, part token).
_MATTER: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^initial\s+pages?\b", re.IGNORECASE), "IP"),
    (re.compile(r"^crossword\s+answer", re.IGNORECASE), "crossword-answers"),
    (re.compile(r"^crossword\b", re.IGNORECASE), "crossword"),
    (re.compile(r"^copy\s*right\b", re.IGNORECASE), "copyright"),
    (re.compile(r"\bnotifications?\b", re.IGNORECASE), "notifications"),
    (re.compile(r"^comprehensive\s+illustrations?\b", re.IGNORECASE), "illustrations"),
    (re.compile(r"^test\s+your\s+knowledge\b", re.IGNORECASE), "test-your-knowledge"),
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _part(anchor: _Anchor) -> str | None:
    """Position in the publication from the link text and the list labels above it.

    "M1/Ch3/U1", "M1/IP", "M1/Annex1", "practice-questions-M1"; other matter keeps a
    slug of its own link text so the token is stable.
    """
    text = anchor.text.strip()
    module = next(
        (m.group(1) for label in reversed(anchor.labels) if (m := _MODULE.search(label))), None
    )
    prefix = [f"M{module}"] if module else []
    if re.match(r"^practice\s+questions?\b", text, re.IGNORECASE):
        return f"practice-questions-M{module}" if module else "practice-questions"
    chapter_match = _CHAPTER.match(text)
    chapter = chapter_match.group(1) if chapter_match else None
    if chapter is None:
        chapter = next(
            (m.group(1) for label in reversed(anchor.labels) if (m := _CHAPTER.match(label))),
            None,
        )
    segments = [*prefix, *([f"Ch{chapter}"] if chapter else [])]
    if chapter_match:
        return "/".join(segments)
    if unit := _UNIT.match(text):
        return "/".join([*segments, f"U{unit.group(1)}"])
    if annex := _ANNEX.match(text):
        return "/".join([*segments, f"Annex{annex.group(1)}"])
    if part := _PART.match(text):
        number = part.group(1).lower()
        return "/".join([*segments, f"Part{_ROMAN.get(number, number)}"])
    leaf = next((token for pattern, token in _MATTER if pattern.search(text)), None)
    if leaf is None:
        leaf = _slug(text)
    return "/".join([*segments, leaf]) if leaf else None


def parse_sm_edition(url: str, html: str) -> ParseResult:
    """`post/sm-final-pN-…`: one edition's module, chapter and unit PDFs."""
    page = _scan(url, html)
    edition = _applicable([page.headings])
    links = [
        _sm_link(anchor, page, edition)
        for anchor in page.anchors
        if _is_file(anchor.url)
    ]  # fmt: skip
    return ParseResult(links=links)


def parse_ibs(url: str, html: str) -> ParseResult:
    """`post/19442` (Paper 6 IBS): the case-study digests.

    The page's other entries are post pages (Students' Journal case studies, notes and
    assignments) with no parser yet, so they are not followed.
    """
    page = _scan(url, html)
    links = [
        _link(anchor, page, "ibs_case_digest", "reference", paper=_paper(anchor, page))
        for anchor in page.anchors
        if _is_file(anchor.url)
    ]
    return ParseResult(links=links)


# ------------------------------------------------------------------ exam papers


_EXAMINER = re.compile(r"\bexaminer\W?s?\W*comments?\b", re.IGNORECASE)


def _exam_files(url: str, html: str, category: Category, role: Role) -> ParseResult:
    page = _scan(url, html)
    links: list[DiscoveredLink] = []
    for anchor in page.anchors:
        if not _is_file(anchor.url):
            continue
        paper = _paper(anchor, page)
        # "Summary of Examiner's Comment" files sit beside the answers but are not answers.
        comments = any(_EXAMINER.search(text) for text in (anchor.text, *anchor.labels))
        links.append(
            _link(
                anchor, page, category, "reference" if comments else role, paper=paper,
                group_no=None if paper is not None else _group(anchor),
                attempt=_attempt(anchor, page),
                part="examiner-comments" if comments else None,
            )
        )  # fmt: skip
    return ParseResult(links=links)


def parse_question_papers(url: str, html: str) -> ParseResult:
    """`post/question-papers-final-course`: every attempt's question papers."""
    return _exam_files(url, html, "question_paper", "question")


def parse_sa_index(url: str, html: str) -> ParseResult:
    """`post/suggested-answer-final-course`: English per-attempt pages, plus any direct PDF."""
    page = _scan(url, html)
    follow = [
        anchor.url
        for anchor in page.anchors
        if re.fullmatch(SA_ATTEMPT, anchor.url) and not _is_hindi(anchor.text)
    ]
    files = _exam_files(url, html, "suggested_answer", "answer")
    return ParseResult(links=files.links, follow=follow)


def parse_sa_attempt(url: str, html: str) -> ParseResult:
    """`post/sugg-ans-final-<attempt>`: per-paper and group-wise suggested answers."""
    return _exam_files(url, html, "suggested_answer", "answer")


# ------------------------------------------------------------------ case scenarios, syllabus


def parse_csb_index(url: str, html: str) -> ParseResult:
    """`post/csb-final-course`: one page per booklet edition."""
    page = _scan(url, html)
    return ParseResult(
        follow=[anchor.url for anchor in page.anchors if re.fullmatch(CSB_EDITION, anchor.url)]
    )


def parse_csb_edition(url: str, html: str) -> ParseResult:
    """`post/bos-csb-final-<edition>`: case-scenario booklets (questions with answers)."""
    page = _scan(url, html)
    edition = _applicable([page.headings])
    links: list[DiscoveredLink] = []
    for anchor in page.anchors:
        if not _is_file(anchor.url):
            continue
        corrigendum = _update_kind(anchor.text) == "sm_corrigendum"
        paper = _paper(anchor, page)
        links.append(
            _link(
                anchor, page, "case_scenario", "corrigendum" if corrigendum else "combined",
                paper=paper, group_no=None if paper is not None else _group(anchor),
                edition=edition,
            )
        )  # fmt: skip
    return ParseResult(links=links)


def parse_syllabus(url: str, html: str) -> ParseResult:
    """`post/syllabus-nset-final`: per-paper syllabus PDFs (Paper 5 in two parts)."""
    page = _scan(url, html)
    links: list[DiscoveredLink] = []
    for anchor in page.anchors:
        if not _is_file(anchor.url):
            continue
        part = _PART.match(anchor.text)
        token = part.group(1).lower() if part else None
        links.append(
            _link(
                anchor, page, "syllabus", "reference", paper=_paper(anchor, page),
                part=f"Part{_ROMAN.get(token, token)}" if token else None,
            )
        )  # fmt: skip
    return ParseResult(links=links)


_FAMILIES: list[tuple[str, Callable[[str, str], ParseResult]]] = [
    (SM_ARCHIVES, parse_sm_archives),
    (SM_INDEX, parse_sm_index),
    (SM_EDITION, parse_sm_edition),
    (IBS, parse_ibs),
    (QUESTION_PAPERS, parse_question_papers),
    (SA_INDEX, parse_sa_index),
    (SA_ATTEMPT, parse_sa_attempt),
    (CSB_INDEX, parse_csb_index),
    (CSB_EDITION, parse_csb_edition),
    (SYLLABUS, parse_syllabus),
]

ROUTES: list[Route] = [route(pattern, parser) for pattern, parser in _FAMILIES]
