"""Frozen B1 contracts: what every listing parser returns.

Parsers are pure functions `(url, html) -> ParseResult`: no network, no database, no clock.
Metadata comes from the link text, its table row and the nearest preceding headings or
breadcrumb; the CDN filename is a last resort (slugs such as `rtp-nov2026-ch1` mislead).
"""

import re
from collections.abc import Callable
from typing import Literal, get_args
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

Category = Literal[
    "study_material",
    "sm_corrigendum",
    "statutory_update",
    "judicial_update",
    "rtp",
    "question_paper",
    "suggested_answer",
    "case_scenario",
    "ibs_case_digest",
    "model_test_paper",
    "mtp",
    "applicability_notice",
    "section_weightage",
    "syllabus",
]
CATEGORIES: tuple[str, ...] = get_args(Category)

Language = Literal["en", "hi"]
LANGUAGES: tuple[str, ...] = get_args(Language)

Role = Literal["question", "answer", "combined", "corrigendum", "notice", "reference"]
ROLES: tuple[str, ...] = get_args(Role)

# The attempt the owner sits; scope rules pick the study-material edition for it.
TARGET_ATTEMPT = "2027-05"
# First attempt of the 2023 (current) scheme; anything older is out of scope.
CURRENT_SCHEME_FROM = "2024-05"

HTML_HOSTS = frozenset({"www.icai.org", "boslive.icai.org"})
CDN_HOST = "resource.cdn.icai.org"

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_UPLOAD_ID = re.compile(r"^(\d+)")


def normalise_url(href: str, base: str | None = None) -> str:
    """Resolve `href` against `base` and percent-encode it exactly once.

    Already-encoded sequences are decoded first, so `a%20b.pdf` and `a b.pdf` give the
    same result. The scheme and host are lowercased and the fragment is dropped.
    """
    absolute = urljoin(base, href.strip()) if base else href.strip()
    parts = urlsplit(absolute)
    path = quote(unquote(parts.path), safe="/-._~!$&'()*+,;=:@")
    query = quote(unquote(parts.query), safe="=&/-._~!$'()*+,;:@?")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


def upload_id_from_url(url: str) -> int | None:
    """The integer prefix of a CDN file name (`93963bos-…pdf` → 93963), else None."""
    parts = urlsplit(url)
    if parts.netloc != CDN_HOST:
        return None
    match = _UPLOAD_ID.match(unquote(parts.path.rsplit("/", 1)[-1]))
    return int(match.group(1)) if match else None


_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}  # fmt: skip
_MONTH_NAME = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
# A run of months sharing the year that follows them: "May/ June, 2024", "May & Nov 2027".
_MONTH_RUN = re.compile(
    rf"\b({_MONTH_NAME}(?:\s*(?:/|&|,|\band\b)\s*{_MONTH_NAME})*)[\s,/-]*((?:19|20)\d{{2}})\b",
    re.IGNORECASE,
)
_MONTH_WORD = re.compile(_MONTH_NAME, re.IGNORECASE)


def attempts_in(text: str) -> list[str]:
    """Every `Month Year` in `text` as `YYYY-MM`, in order of appearance, without repeats.

    "May 2027 and Nov 2027" → ["2027-05", "2027-11"]; "November, 2026" → ["2026-11"].
    Months that share a year count once each: "May/ September 2025 & January 2026" →
    ["2025-05", "2025-09", "2026-01"].
    """
    found: list[str] = []
    for run in _MONTH_RUN.finditer(text):
        for month in _MONTH_WORD.findall(run.group(1)):
            value = f"{run.group(2)}-{_MONTHS[month.lower()[:3]]:02d}"
            if value not in found:
                found.append(value)
    return found


_PAPER = re.compile(r"\bpaper[\s.:-]*([1-6])\b", re.IGNORECASE)
_GROUP = re.compile(r"\bgroup[\s.:-]*(ii|i|1|2)\b", re.IGNORECASE)


def paper_in(text: str) -> int | None:
    """The paper number named in `text` ("Paper-4: Direct Tax…" → 4) if exactly one is."""
    found = {int(n) for n in _PAPER.findall(text)}
    return found.pop() if len(found) == 1 else None


def group_in(text: str) -> Literal[1, 2] | None:
    """The group named in `text` ("Group-II" → 2) if exactly one is."""
    found = {2 if g.lower() in ("ii", "2") else 1 for g in _GROUP.findall(text)}
    if len(found) != 1:
        return None
    return 2 if found.pop() == 2 else 1


class DiscoveredLink(BaseModel):
    """One downloadable file found on a listing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str
    category: Category
    title: str = Field(min_length=1)
    # Heading path from the page title down to the link's row, outermost first.
    context: tuple[str, ...] = ()
    paper: int | None = Field(default=None, ge=1, le=6)
    # Set for group-wise files covering several papers; then `paper` is None.
    group_no: Literal[1, 2] | None = None
    # The exam attempt the file is for (RTP, QP, SA, MTP, updates).
    attempt: str | None = None
    # Study material and its corrigenda: the first attempt the edition applies to.
    edition: str | None = None
    language: Language = "en"
    role: Role | None = None
    # Position inside a publication: "M1/Ch3/U1", "M2/IP" (initial pages), "M1/Annex1",
    # "practice-questions-M1"; for MTPs the series, "S1" or "S2".
    part: str | None = None
    upload_id: int | None = None

    @field_validator("url")
    @classmethod
    def _absolute(cls, value: str) -> str:
        normalised = normalise_url(value)
        if urlsplit(normalised).scheme not in ("http", "https"):
            raise ValueError(f"not an absolute http(s) URL: {value!r}")
        return normalised

    @field_validator("attempt", "edition")
    @classmethod
    def _month(cls, value: str | None) -> str | None:
        if value is not None and not _MONTH.match(value):
            raise ValueError(f"expected YYYY-MM, got {value!r}")
        return value

    @field_validator("title")
    @classmethod
    def _squash(cls, value: str) -> str:
        return " ".join(value.split())


class ParseResult(BaseModel):
    """What a parser found on one page: files, and further listing pages to visit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    links: list[DiscoveredLink] = []
    follow: list[str] = []

    @field_validator("follow")
    @classmethod
    def _normalise(cls, value: list[str]) -> list[str]:
        return [normalise_url(url) for url in value]


Parser = Callable[[str, str], ParseResult]
"""`parser(url, html)`: `url` is the page's final URL, `html` its decoded text."""
