"""`caf2 import`: ingest MTP PDFs the owner downloaded after signing in (Path B).

Each `*.pdf` directly in the inbox is validated, identified from its first page's text and
stored by hash. Identification is deterministic; flags override it. A file with any field
left unresolved stays in the inbox and is listed with what is missing: nothing is guessed.

- paper: `paper_in` ("Paper-4", "PAPER 4"), else exactly one Final paper title below.
  If both name a paper and disagree, the paper is unresolved.
- series: exactly one of "Series I/II", "Series-1/2" (any dash or colon in between).
- attempt: exactly one month-year (`attempts_in`).
- role: "answer" when a line is an answers heading ("Answers", "Suggested Answers",
  "Answer Key", or a "Mock Test Paper …"/"Series …" heading ending in answers) or
  mentions "suggested answer"; otherwise "question". Instructions such as "Answer any
  four questions" are not headings and do not count.
"""

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.acquire.download import InvalidPdf, open_pdf, pdf_page_count, store_document
from castudy.acquire.models import attempts_in, paper_in
from castudy.db.models import Document, SourceItem
from castudy.store.blob_store import BlobStore

Series = Literal[1, 2]
ImportRole = Literal["question", "answer"]

# Final (2023 scheme) paper titles, matched case-insensitively on word boundaries.
PAPER_TITLES: dict[int, re.Pattern[str]] = {
    1: re.compile(r"\bfinancial\s+reporting\b", re.IGNORECASE),
    2: re.compile(r"\badvanced\s+financial\s+management\b", re.IGNORECASE),
    3: re.compile(
        r"\badvanced\s+auditing,?\s+assurance\s+and\s+professional\s+ethics\b", re.IGNORECASE
    ),
    4: re.compile(r"\bdirect\s+tax\s+laws\b", re.IGNORECASE),  # \b excludes "indirect"
    5: re.compile(r"\bindirect\s+tax\s+laws\b", re.IGNORECASE),
    6: re.compile(r"\bintegrated\s+business\s+solutions\b", re.IGNORECASE),
}
_DASHES = re.compile(r"[‐-―−]")
_SERIES = re.compile(r"\bseries\s*[-:.]?\s*(ii|i|1|2)\b", re.IGNORECASE)
_ANSWER_LINE = re.compile(
    r"^\W*(?:(?:suggested\s+)?answers?(?:\s+key)?"
    r"|(?:mock\s+test\s+paper|test\s+series|series|mtp)\b.*\banswers?)\W*$",
    re.IGNORECASE,
)
_SUGGESTED = re.compile(r"\bsuggested\s+answers?\b", re.IGNORECASE)


@dataclass(frozen=True)
class Overrides:
    paper: int | None = None
    series: Series | None = None
    attempt: str | None = None
    role: ImportRole | None = None


@dataclass(frozen=True)
class Identity:
    paper: int | None
    series: Series | None
    attempt: str | None
    role: ImportRole

    def missing(self) -> list[str]:
        names = {"paper": self.paper, "series": self.series, "attempt": self.attempt}
        return [name for name, value in names.items() if value is None]


@dataclass
class ImportResult:
    imported: list[str] = field(default_factory=list)  # file names
    already: list[str] = field(default_factory=list)  # same bytes stored before
    unresolved: dict[str, list[str]] = field(default_factory=dict)  # file → missing fields
    invalid: dict[str, str] = field(default_factory=dict)  # file → reason


def _normalise(text: str) -> str:
    return _DASHES.sub("-", text)


def infer_paper(text: str) -> int | None:
    text = _normalise(text)
    numbered = paper_in(text)
    titled = {paper for paper, pattern in PAPER_TITLES.items() if pattern.search(text)}
    by_title = titled.pop() if len(titled) == 1 else None
    if numbered is not None and by_title is not None and numbered != by_title:
        return None
    return numbered if numbered is not None else by_title


def infer_series(text: str) -> Series | None:
    found = {2 if s.lower() in ("ii", "2") else 1 for s in _SERIES.findall(_normalise(text))}
    if len(found) != 1:
        return None
    return 2 if found.pop() == 2 else 1


def infer_attempt(text: str) -> str | None:
    found = attempts_in(text)
    return found[0] if len(found) == 1 else None


def infer_role(text: str) -> ImportRole:
    text = _normalise(text)
    if _SUGGESTED.search(text):
        return "answer"
    for line in text.splitlines():
        if _ANSWER_LINE.match(line.strip()):
            return "answer"
    return "question"


def identify(text: str, overrides: Overrides = Overrides()) -> Identity:
    return Identity(
        paper=overrides.paper if overrides.paper is not None else infer_paper(text),
        series=overrides.series if overrides.series is not None else infer_series(text),
        attempt=overrides.attempt if overrides.attempt is not None else infer_attempt(text),
        role=overrides.role if overrides.role is not None else infer_role(text),
    )


def first_page_text(data: bytes) -> str:
    with open_pdf(data) as pdf:
        text: str = pdf[0].get_text()
    return text


def _move_to_done(path: Path, done: Path) -> None:
    done.mkdir(exist_ok=True)
    target = done / path.name
    counter = 1
    while target.exists():
        target = done / f"{path.stem}.{counter}{path.suffix}"
        counter += 1
    shutil.move(path, target)


def import_inbox(
    session: Session, store: BlobStore, inbox: Path, overrides: Overrides = Overrides()
) -> ImportResult:
    """Import every `*.pdf` directly in `inbox` (sorted by name); commits per file."""
    result = ImportResult()
    done = inbox / "done"
    for path in sorted(inbox.glob("*.pdf")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        try:
            pages = pdf_page_count(data)
        except InvalidPdf as exc:
            result.invalid[path.name] = str(exc)
            continue
        sha = hashlib.sha256(data).hexdigest()
        url = f"import:sha256:{sha}"
        known = session.scalars(select(Document.id).where(Document.sha256 == sha)).first()
        if known is not None:
            result.already.append(path.name)
            _move_to_done(path, done)
            continue
        identity = identify(first_page_text(data), overrides)
        missing = identity.missing()
        if missing:
            result.unresolved[path.name] = missing
            continue
        row = session.scalars(select(SourceItem).where(SourceItem.url == url)).one_or_none()
        if row is None:
            row = SourceItem(url=url)
            session.add(row)
        row.listing_url = f"owner-import:{path.name}"
        row.category, row.title, row.language = "mtp", path.name, "en"
        row.paper, row.attempt, row.role = identity.paper, identity.attempt, identity.role
        row.part = f"S{identity.series}"
        row.status, row.sha256, row.byte_size = "downloaded", sha, len(data)
        row.downloaded_at = datetime.now(UTC)
        session.flush()
        store_document(session, store, row, data, pages)
        session.commit()
        result.imported.append(path.name)
        _move_to_done(path, done)
    return result
