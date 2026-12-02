"""Discovery: crawl the listing pages, merge their links and upsert the manifest.

The crawl is a breadth-first walk from `SEEDS` in order, so a run is deterministic. Pages
are deduplicated by normalised URL; a URL without a route is never fetched (it is counted
as unrouted). A page that fails to fetch is recorded and the crawl goes on.

Links are merged by URL: the first page that lists a file wins, later pages only fill
fields that are still empty, and a disagreeing non-empty value is recorded as a conflict.
`title` and `context` are descriptive and simply keep their first-seen value.
"""

import hashlib
import re
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.acquire.client import FetchError, PoliteClient
from castudy.acquire.models import DiscoveredLink, ParseResult, normalise_url
from castudy.acquire.parsers import SEEDS, Route, parser_for, saved_page_parser
from castudy.acquire.scope import Decision, Facts, decide
from castudy.db.models import ListingPage, SourceItem

# Fields merged across pages; a disagreement between non-empty values is a conflict.
MERGED_FIELDS = (
    "category", "paper", "group_no", "attempt", "edition", "language", "role", "part",
    "upload_id",
)  # fmt: skip
# Manifest columns copied from a link; a difference counts as a changed row.
ROW_FIELDS = ("category", "title", "context", *MERGED_FIELDS[1:])

_SAVED_FROM = re.compile(r"<!--\s*saved from url=\(\d+\)(\S+?)\s*-->", re.IGNORECASE)


@dataclass(frozen=True)
class PageError:
    url: str
    error: str


@dataclass(frozen=True)
class Conflict:
    url: str
    field: str
    kept: Any
    other: Any
    kept_from: str  # listing page of the kept value
    other_from: str


@dataclass
class DiscoveryResult:
    pages: list[str] = field(default_factory=list)  # fetched or saved pages, in order
    unrouted: list[str] = field(default_factory=list)
    page_errors: list[PageError] = field(default_factory=list)
    links: dict[str, DiscoveredLink] = field(default_factory=dict)  # merged, first-seen order
    listing_of: dict[str, str] = field(default_factory=dict)  # link URL → first page
    conflicts: list[Conflict] = field(default_factory=list)
    rows_inserted: int = 0
    rows_changed: int = 0  # existing rows whose metadata, status or skip reason changed
    edition_pending: list[int] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "pages_fetched": len(self.pages),
            "unrouted": self.unrouted,
            "page_errors": [{"url": e.url, "error": e.error} for e in self.page_errors],
            "links_discovered": len(self.links),
            "rows_inserted": self.rows_inserted,
            "rows_changed": self.rows_changed,
            "conflicts": [
                {
                    "url": c.url,
                    "field": c.field,
                    "kept": c.kept,
                    "other": c.other,
                    "kept_from": c.kept_from,
                    "other_from": c.other_from,
                }
                for c in self.conflicts
            ],  # fmt: skip
            "edition_pending": self.edition_pending,
        }


def saved_page_url(html: str, path: Path) -> str:
    """The URL Chrome recorded in a saved page, else the file's own `file://` URL."""
    match = _SAVED_FROM.search(html)
    if match:
        return normalise_url(match.group(1))
    return path.resolve().as_uri()


def discover(
    client: PoliteClient,
    session: Session,
    *,
    seeds: Sequence[str] = SEEDS,
    routes: list[Route] | None = None,
    saved_pages: Sequence[Path] = (),
    categories: Iterable[str] | None = None,
) -> DiscoveryResult:
    """Crawl, merge links and upsert `source_item` rows (committed at the end).

    Saved pages are parsed first, offline, so an unsupported saved page (the parser raises
    NotImplementedError) fails before any request is made.
    """
    result = DiscoveryResult()
    now = datetime.now(UTC)
    for path in saved_pages:
        html = path.read_text(encoding="utf-8", errors="replace")
        url = saved_page_url(html, path)
        parser = saved_page_parser()
        _record_page(session, result, url, parser.__name__, html, parser(url, html), now)

    seen: set[str] = set()
    unrouted: set[str] = set()
    frontier = deque(normalise_url(url) for url in seeds)
    while frontier:
        url = frontier.popleft()
        if url in seen:
            continue
        seen.add(url)
        found = parser_for(url, routes)
        if found is None:
            if url not in unrouted:
                unrouted.add(url)
                result.unrouted.append(url)
            continue
        try:
            page = client.get_html(url)
        except FetchError as exc:
            result.page_errors.append(PageError(url, str(exc)))
            continue
        seen.add(normalise_url(page.url))
        parsed = found.parser(page.url, page.text)
        _record_page(session, result, url, found.name, page.text, parsed, now)
        frontier.extend(next_url for next_url in parsed.follow if next_url not in seen)

    wanted = None if categories is None else set(categories)
    _upsert_manifest(session, result, wanted, now)
    session.commit()
    return result


def _record_page(
    session: Session,
    result: DiscoveryResult,
    url: str,
    parser_name: str,
    html: str,
    parsed: ParseResult,
    now: datetime,
) -> None:
    result.pages.append(url)
    # Navigation pages hold no files but must still lead somewhere: count both.
    found = len(parsed.links) + len(parsed.follow)
    _upsert_listing_page(session, url, parser_name, html, found, now)
    for link in parsed.links:
        _merge(result, link, url)


def _upsert_listing_page(
    session: Session, url: str, parser_name: str, html: str, link_count: int, now: datetime
) -> None:
    digest = hashlib.sha256(html.encode("utf-8")).hexdigest()
    page = session.scalars(select(ListingPage).where(ListingPage.url == url)).one_or_none()
    if page is None:
        session.add(
            ListingPage(
                url=url,
                parser=parser_name,
                content_sha256=digest,
                link_count=link_count,
                fetched_at=now,
                changed_at=now,
            )  # fmt: skip
        )
        return
    page.parser = parser_name
    page.fetched_at = now
    if page.content_sha256 != digest:
        # previous_link_count moves only with content, so a drop stays visible until
        # the page changes again (U4).
        page.previous_link_count = page.link_count
        page.content_sha256 = digest
        page.link_count = link_count
        page.changed_at = now
    else:
        # Same page, newer parser: refresh the count without faking a drop.
        page.link_count = link_count


def _merge(result: DiscoveryResult, link: DiscoveredLink, page_url: str) -> None:
    current = result.links.get(link.url)
    if current is None:
        result.links[link.url] = link
        result.listing_of[link.url] = page_url
        return
    fills: dict[str, Any] = {}
    for name in MERGED_FIELDS:
        kept, other = getattr(current, name), getattr(link, name)
        if other is None or kept == other:
            continue
        if kept is None:
            fills[name] = other
        else:
            result.conflicts.append(
                Conflict(link.url, name, kept, other, result.listing_of[link.url], page_url)
            )
    if fills:
        result.links[link.url] = current.model_copy(update=fills)


def _row_values(link: DiscoveredLink) -> dict[str, Any]:
    values = {name: getattr(link, name) for name in ROW_FIELDS}
    values["context"] = list(link.context)
    return values


def _apply_decision(row: SourceItem, decision: Decision) -> bool:
    """Move a row's status to match its scope decision; True if anything changed.

    A downloaded file stays downloaded even when scope now skips it (we keep what we have);
    a skipped row that scope now allows goes back to discovered.
    """
    if decision.download:
        if row.status != "skipped":
            return False
        row.status, row.skip_reason = "discovered", None
        return True
    if row.status == "downloaded":
        return False
    if row.status == "skipped" and row.skip_reason == decision.reason:
        return False
    row.status, row.skip_reason = "skipped", decision.reason
    return True


def _upsert_manifest(
    session: Session, result: DiscoveryResult, wanted: set[str] | None, now: datetime
) -> None:
    links = [link for link in result.links.values() if wanted is None or link.category in wanted]
    rows = {
        row.url: row
        for row in session.scalars(select(SourceItem).where(SourceItem.url.like("http%")))
    }
    # Scope sees this run's links over the whole manifest, so a page that failed this run
    # does not make an older edition look like the newest one.
    facts = {url: Facts.of_row(row) for url, row in rows.items()}
    facts.update({link.url: Facts.of_link(link) for link in links})
    scope = decide(facts.values())
    result.edition_pending = sorted(scope.edition_pending)

    for link in links:
        decision = scope.decisions[link.url]
        values = _row_values(link)
        row = rows.get(link.url)
        if row is None:
            row = SourceItem(
                url=link.url,
                listing_url=result.listing_of[link.url],
                status="discovered" if decision.download else "skipped",
                skip_reason=decision.reason,
                last_seen_at=now,
                **values,
            )
            session.add(row)
            rows[link.url] = row
            result.rows_inserted += 1
            continue
        changed = False
        for name, value in values.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
                changed = True
        changed |= _apply_decision(row, decision)
        row.last_seen_at = now  # bookkeeping, not a change
        result.rows_changed += changed

    # Rows not listed this run are re-scoped too (e.g. an edition superseded by a new one).
    listed = {link.url for link in links}
    for url, row in rows.items():
        if url in listed or (wanted is not None and row.category not in wanted):
            continue
        result.rows_changed += _apply_decision(row, scope.decisions[url])
