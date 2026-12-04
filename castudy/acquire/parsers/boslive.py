"""Lane B: parsers for boslive.icai.org listing pages and saved (signed-in) MTP pages.

Every parser is a pure function `(url, html) -> ParseResult`. Pages are parsed with lxml
through BeautifulSoup, so links inside HTML comments (ICAI hides stale rows that way) are
never seen. Links are deduped by URL within a page.

Rules that are choices rather than facts of the page:
- RTP role: "question" unless the row or page text names answers ("answer" alone →
  "answer", questions and answers → "combined"); "Corrigendum" rows are "corrigendum" and
  attach to the paper or group of the row above. ICAI's RTP list pages say nothing about
  answers today, so RTPs come out as "question".
- RTP index: follow English labels whose attempt is ≥ CURRENT_SCHEME_FROM; labels naming
  Hindi, or with no recognisable attempt, are not followed.
- Announcements: `is_final_notice` is the title filter (see its docstring).
- Section-wise weightage: rows for Final, and rows naming no course at all (the
  "Skill wise weightage" row sits beside the per-course rows without naming one, so it is a
  cross-course document that applies to Final too); rows for other courses are dropped.
"""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup, Tag

from castudy.acquire.models import (
    CDN_HOST,
    CURRENT_SCHEME_FROM,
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

_BOSLIVE = r"(?i)https://boslive\.icai\.org/"

# ------------------------------------------------------------------------- helpers


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _text(node: Tag) -> str:
    return " ".join(node.get_text(" ", strip=True).split())


def _heading(soup: BeautifulSoup) -> str:
    """The page heading: the BoS `inner-title` banner, else the first h1–h3."""
    for selector in (".inner-title h3", "h1", "h2", "h3"):
        node = soup.select_one(selector)
        if node is not None and _text(node):
            return _text(node)
    return ""


def _href(anchor: Tag, page_url: str) -> str | None:
    """The anchor's absolute URL, or None for empty and non-http(s) hrefs."""
    raw = anchor.get("href")
    if not isinstance(raw, str) or not raw.strip() or raw.strip().startswith("#"):
        return None
    url = normalise_url(raw, page_url)
    return url if urlsplit(url).scheme in ("http", "https") else None


def _is_file(url: str) -> bool:
    parts = urlsplit(url)
    return parts.netloc == CDN_HOST or parts.path.lower().endswith(".pdf")


def _query(url: str, key: str) -> str:
    values = parse_qs(urlsplit(url).query).get(key, [])
    return values[0].strip() if values else ""


def _single_attempt(text: str) -> str | None:
    found = attempts_in(text)
    return found[0] if len(found) == 1 else None


def _is_hindi(text: str) -> bool:
    return re.search(r"\bhindi\b", text, re.IGNORECASE) is not None


def _unique(urls: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(urls))


class _Links:
    """Collects links for one page, keeping the first occurrence of each URL."""

    def __init__(self) -> None:
        self._by_url: dict[str, DiscoveredLink] = {}

    def add(
        self,
        url: str,
        category: Category,
        title: str,
        context: tuple[str, ...],
        *,
        paper: int | None = None,
        group_no: Literal[1, 2] | None = None,
        attempt: str | None = None,
        language: Language = "en",
        role: Role | None = None,
        part: str | None = None,
    ) -> None:
        link = DiscoveredLink.model_validate(
            {
                "url": url,
                "category": category,
                "title": title,
                "context": context,
                "paper": paper,
                "group_no": group_no,
                "attempt": attempt,
                "language": language,
                "role": role,
                "part": part,
                "upload_id": upload_id_from_url(url),
            }
        )
        self._by_url.setdefault(link.url, link)

    def result(self, follow: Iterable[str] = ()) -> ParseResult:
        return ParseResult(links=list(self._by_url.values()), follow=_unique(follow))


@dataclass(frozen=True)
class _Row:
    """One table body row: its cell texts keyed by column header, and its anchors."""

    cells: dict[str, str]
    anchors: list[Tag]

    @property
    def label(self) -> str:
        """The first cell's text (the "Paper" / "Subject" / "Title" column)."""
        return next(iter(self.cells.values()), "")


def _rows(soup: BeautifulSoup) -> Iterator[_Row]:
    for table in soup.find_all("table"):
        headers = [_text(th).lower() for th in table.select("thead th")]
        for tr in table.select("tbody tr"):
            tds = tr.find_all("td", recursive=False)
            if not tds:
                continue
            names = headers if len(headers) == len(tds) else [str(i) for i in range(len(tds))]
            cells = {name: _text(td) for name, td in zip(names, tds, strict=True)}
            yield _Row(cells, tr.find_all("a"))


# -------------------------------------------------------- study material navigation


def parse_sm_language(url: str, html: str) -> ParseResult:
    """SM language chooser: follow the English Final page only (Hindi is out of scope)."""
    follow: list[str] = []
    for anchor in _soup(html).find_all("a"):
        target = _href(anchor, url)
        if target is None or "study_material_new_paper_details.php" not in target:
            continue
        if _query(target, "language").lower() == "english" and _query(target, "c").lower() == (
            "final"
        ):
            follow.append(target)
    return ParseResult(follow=_unique(follow))


def parse_sm_years(url: str, html: str) -> ParseResult:
    """English SM pages: follow the year (edition) pages and the icai.org paper indexes."""
    follow: list[str] = []
    for anchor in _soup(html).find_all("a"):
        target = _href(anchor, url)
        if target is None:
            continue
        parts = urlsplit(target)
        paper_index = parts.netloc == "www.icai.org" and parts.path.startswith("/post/")
        year_page = (
            parts.path.endswith("/study_material_new_paper_details.php")
            and _query(target, "language").lower() == "english"
            and bool(_query(target, "year"))
        )
        if paper_index or year_page:
            follow.append(target)
    return ParseResult(follow=_unique(follow))


# ----------------------------------------------------------------------------- RTPs


def parse_rtp_index(url: str, html: str) -> ParseResult:
    """RTP attempts: follow English list pages for current-scheme attempts."""
    follow: list[str] = []
    for anchor in _soup(html).find_all("a"):
        target = _href(anchor, url)
        if target is None or "education_content_rtp_list.php" not in target:
            continue
        label = _query(target, "content_year") or _text(anchor)
        attempt = _single_attempt(label)
        if _is_hindi(label) or _is_hindi(_text(anchor)) or attempt is None:
            continue
        if attempt >= CURRENT_SCHEME_FROM:
            follow.append(target)
    return ParseResult(follow=_unique(follow))


def _rtp_role(text: str) -> Role:
    lowered = text.lower()
    # Addenda sit under the paper they amend, like corrigenda.
    if "corrigendum" in lowered or re.search(r"\baddendum\b", lowered):
        return "corrigendum"
    has_answer = re.search(r"\banswers?\b", lowered) is not None
    has_question = re.search(r"\bquestions?\b", lowered) is not None
    if has_answer and not has_question:
        return "answer"
    # ICAI RTPs carry the questions with their answers in one file.
    return "combined"


def parse_rtp_list(url: str, html: str) -> ParseResult:
    """One attempt's RTPs: a row per paper or group, corrigenda under the paper above."""
    soup = _soup(html)
    heading = _heading(soup)
    label = _query(url, "content_year")
    attempt = _single_attempt(label) or _single_attempt(heading)
    language: Language = "hi" if _is_hindi(label) or _is_hindi(heading) else "en"
    context = tuple(part for part in (heading, label) if part)
    page_role = _rtp_role(heading)
    links = _Links()
    above: tuple[str, int | None, Literal[1, 2] | None] | None = None  # (label, paper, group)
    for row in _rows(soup):
        paper = paper_in(row.label)
        group = group_in(row.label) if paper is None else None
        title = row.label
        row_role = _rtp_role(row.label)
        role = row_role if row_role != "combined" else page_role
        if role == "corrigendum" and paper is None and group is None and above is not None:
            title = f"{row.label} ({above[0]})"
            _, paper, group = above
        elif role != "corrigendum":
            above = (row.label, paper, group)
        for anchor in row.anchors:
            target = _href(anchor, url)
            if target is None or not _is_file(target):
                continue
            links.add(
                target, "rtp", title or _text(anchor), context,
                paper=paper, group_no=group, attempt=attempt, language=language, role=role,
            )  # fmt: skip
    return links.result()


# ----------------------------------------------------------------------- amendments


def parse_amendments(url: str, html: str) -> ParseResult:
    """Final amendments: Title column → statutory/judicial update, Paper column → metadata.

    "Judicial" in the Title (or Paper) column makes a judicial_update; every other row of
    this Amendments/Developments page is a statutory_update.
    """
    soup = _soup(html)
    context = (_heading(soup),)
    links = _Links()
    for row in _rows(soup):
        kind = row.cells.get("title", "")
        detail = row.cells.get("paper", "") or row.label
        category: Category = (
            "judicial_update"
            if re.search(r"\bjudicial\b", f"{kind} {detail}", re.IGNORECASE)
            else "statutory_update"
        )
        paper = paper_in(detail)
        for anchor in row.anchors:
            target = _href(anchor, url)
            if target is None or not _is_file(target):
                continue
            links.add(
                target, category, detail or kind or _text(anchor), (*context, kind),
                paper=paper, group_no=group_in(detail) if paper is None else None,
                attempt=_single_attempt(detail), role="reference",
            )  # fmt: skip
    return links.result()


# -------------------------------------------------------------------- announcements

_FINAL = re.compile(r"\bfinal\b", re.IGNORECASE)
_NOTICE_TOPICS = re.compile(
    r"study material|publications?\b|mock test papers?|applicability|pronouncements?"
    r"|notifications?|guidance notes?|legislative amendments?|weightages?",
    re.IGNORECASE,
)
_NOT_NOTICES = re.compile(
    r"\bresults?\b|virtual|induction|webinar|webcast|\bclasses\b|\bsessions?\b"
    r"|expression of interest|talent|\bold (?:scheme|course)\b|success at ca",
    re.IGNORECASE,
)


def is_final_notice(title: str) -> bool:
    """Whether an announcement title is a CA Final notice worth recording.

    The title must name Final (the word, so "Grand Finale" does not count) and a topic:
    study material or publication applicability, mock test papers, applicability of
    pronouncements, notifications, or paper weightage. Classes, sessions, webinars,
    induction, results, talent events, expressions of interest and old-scheme notices are
    excluded. When the title names exam attempts, the latest must be in the current scheme
    (≥ CURRENT_SCHEME_FROM).
    """
    if not _FINAL.search(title) or not _NOTICE_TOPICS.search(title):
        return False
    if _NOT_NOTICES.search(title):
        return False
    attempts = attempts_in(title)
    return not attempts or max(attempts) >= CURRENT_SCHEME_FROM


def parse_announcements(url: str, html: str) -> ParseResult:
    """BoS announcements list: follow the details of Final notices (`is_final_notice`)."""
    follow: list[str] = []
    for anchor in _soup(html).find_all("a"):
        target = _href(anchor, url)
        if target is None or "announcement_details.php" not in target:
            continue
        title = _text(anchor) or str(anchor.get("title") or "")
        if is_final_notice(title):
            follow.append(target)
    return ParseResult(follow=_unique(follow))


def parse_announcement(url: str, html: str) -> ParseResult:
    """One announcement: its PDF (iframe or direct links), titled by the page heading."""
    soup = _soup(html)
    body = soup.select_one(".blog-details-content")
    heading_node = body.find("h2") if body is not None else None
    title = _text(heading_node) if isinstance(heading_node, Tag) else _heading(soup)
    # A notice applies from the first attempt it names ("May/June, 2024" → 2024-05).
    attempt = next(iter(attempts_in(title)), None)
    paper = paper_in(title)
    scope = body if body is not None else soup
    sources: list[str] = []
    for node in scope.find_all(["iframe", "embed", "a"]):
        raw = node.get("src") if node.name in ("iframe", "embed") else node.get("href")
        if isinstance(raw, str) and raw.strip():
            target = normalise_url(raw, url)
            if urlsplit(target).scheme in ("http", "https") and _is_file(target):
                sources.append(target)
    links = _Links()
    for target in sources:
        links.add(
            target, "applicability_notice", title or "Announcement", ("BoS Announcements",),
            paper=paper, attempt=attempt, role="notice",
        )  # fmt: skip
    return links.result()


def parse_mock_test_page(url: str, html: str) -> ParseResult:
    """Public "Mock Test Papers" page: Final MTP announcement PDFs and detail pages.

    The current question/answer papers are login-only (docs/owner/mtp-access.md); this page
    holds the public schedule announcements, recorded like announcement details.
    """
    soup = _soup(html)
    context = ("BoS Announcements", _heading(soup))
    links = _Links()
    follow: list[str] = []
    for row in _rows(soup):
        if not is_final_notice(row.label):
            continue
        for anchor in row.anchors:
            target = _href(anchor, url)
            if target is None:
                continue
            if _is_file(target):
                links.add(
                    target, "applicability_notice", row.label, context,
                    paper=paper_in(row.label), attempt=_single_attempt(row.label), role="notice",
                )  # fmt: skip
            elif "announcement_details.php" in target:
                follow.append(target)
    return links.result(follow)


# ------------------------------------------------------- model tests and weightages


def parse_model_test_papers(url: str, html: str) -> ParseResult:
    """Final model test papers: one combined (questions and answers) PDF per group."""
    soup = _soup(html)
    context = (_heading(soup), "Final")
    links = _Links()
    for row in _rows(soup):
        paper = paper_in(row.label)
        for anchor in row.anchors:
            target = _href(anchor, url)
            if target is None or not _is_file(target):
                continue
            links.add(
                target, "model_test_paper", row.label or _text(anchor), context,
                paper=paper, group_no=group_in(row.label) if paper is None else None,
                attempt=_single_attempt(row.label), role="combined",
            )  # fmt: skip
    return links.result()


_COURSES = re.compile(r"\b(final|foundation|intermediate|inter|self[\s-]*paced)\b", re.IGNORECASE)


def _for_final(label: str) -> bool:
    courses = {course.lower() for course in _COURSES.findall(label)}
    return not courses or "final" in courses


def parse_sectionwise(url: str, html: str) -> ParseResult:
    """Section-wise/skill-wise weightages: the Final row and course-neutral rows."""
    soup = _soup(html)
    context = (_heading(soup),)
    links = _Links()
    for row in _rows(soup):
        if not _for_final(row.label):
            continue
        for anchor in row.anchors:
            target = _href(anchor, url)
            if target is None or not _is_file(target):
                continue
            links.add(
                target, "section_weightage", row.label or _text(anchor), context,
                role="reference",
            )  # fmt: skip
    return links.result()


# ------------------------------------------------------------------------- routes

ROUTES: list[Route] = [
    route(
        _BOSLIVE + r"education_content_study_material_new_scheme_language\.php\?c=final",
        parse_sm_language,
    ),
    route(
        _BOSLIVE
        + r"study_material_new_paper_details\.php\?c=final&language=english(?:&year=[^&]*)?",
        parse_sm_years,
    ),
    route(_BOSLIVE + r"education_content_rtp\.php\?c=final", parse_rtp_index),
    route(
        _BOSLIVE + r"education_content_rtp_list\.php\?c=final&content_year=[^&]+",
        parse_rtp_list,
    ),
    route(
        _BOSLIVE
        + r"education_content_amendmentsdevelopments\.php\?p=amendments/developments&c=final",
        parse_amendments,
    ),
    route(_BOSLIVE + r"bos_announcement\.php", parse_announcements),
    route(_BOSLIVE + r"announcement_details\.php\?id=\d+", parse_announcement),
    route(_BOSLIVE + r"education_content\.php\?p=mock%20test%20papers", parse_mock_test_page),
    route(_BOSLIVE + r"education_content_modeltestpapers\.php\?c=final", parse_model_test_papers),
    route(
        _BOSLIVE + r"education_content_sectionwise\.php\?p=section-wise_skill%20wise%20weightages",
        parse_sectionwise,
    ),
]


# ------------------------------------------------------------- saved MTP details pages

_BOS_ROOT = "https://boslive.icai.org/"
# MTP files live under boslive's /mock_test_paper/; subscribe forms carry bare file names.
_MTP_DIR = _BOS_ROOT + "mock_test_paper/"
_MTP_INPUTS: dict[str, Role] = {"question_link": "question", "answer_link": "answer"}
# "Series - I", "Series– II", "Series â€“ II" (mojibake dash): any non-alphanumerics between.
_SERIES = re.compile(r"\bseries[^A-Za-z0-9]*(ii|i|1|2)\b", re.IGNORECASE)


_MTP_ROLE_WORDS: tuple[tuple[str, Role], ...] = (
    ("corrigendum", "corrigendum"),
    ("answer", "answer"),
    ("question", "question"),
)


def _mtp_file_role(name: str) -> Role | None:
    lowered = name.lower()
    return next((role for word, role in _MTP_ROLE_WORDS if word in lowered), None)


def parse_saved_mtp(url: str, html: str) -> ParseResult:
    """Files on a CA Final MTP details page (`mock_test_paper_details.php?id=N`) the owner
    saved while signed in (docs/owner/mtp-access.md).

    Series and attempt come from the page heading ("Mock Test Papers Series - I for Students
    appearing in September 2025 Final Examination"), the paper from the row's "Paper Name".
    Question and answer files are named in the subscribe forms' hidden `question_link` /
    `answer_link` inputs (or linked directly once subscribed); corrigenda are plain links.
    Relative names resolve against boslive, because a saved page's own URL is `file://`.
    """
    soup = _soup(html)
    heading = _heading(soup)
    series = _SERIES.search(heading)
    attempt = _single_attempt(heading)
    if (
        "mock test paper" not in heading.lower()
        or "final" not in heading.lower()
        or series is None
        or attempt is None
    ):
        raise NotImplementedError(
            f"{url} (heading {heading!r}) is not a CA Final MTP details page"
            " (mock_test_paper_details.php?id=N); see docs/owner/mtp-access.md"
        )
    part = "S2" if series.group(1).lower() in ("ii", "2") else "S1"
    context = (heading,)
    links = _Links()
    for table in soup.find_all("table"):
        headers = [_text(th).lower() for th in table.select("thead th")]
        if "paper name" not in headers:
            continue
        column = headers.index("paper name")
        for tr in table.select("tbody tr"):
            tds = tr.find_all("td", recursive=False)
            if len(tds) != len(headers):
                continue
            label = _text(tds[column])
            files: list[tuple[str, Role | None]] = [
                (normalise_url(str(field["value"]), _MTP_DIR), _MTP_INPUTS[str(field["name"])])
                for field in tr.find_all("input", attrs={"name": list(_MTP_INPUTS)})
                if str(field.get("value", "")).strip()
            ]
            for anchor in tr.find_all("a"):
                target = _href(anchor, _BOS_ROOT)
                if target is not None and _is_file(target):
                    name = target.rsplit("/", 1)[-1]
                    files.append((target, _mtp_file_role(name) or _mtp_file_role(_text(anchor))))
            for target, role in files:
                links.add(
                    target, "mtp", f"{heading} — {label} — {role or 'file'}", context,
                    paper=paper_in(label), attempt=attempt, role=role, part=part,
                )  # fmt: skip
    return links.result()
