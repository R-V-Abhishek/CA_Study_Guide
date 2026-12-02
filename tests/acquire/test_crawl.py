from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.acquire import crawl
from castudy.acquire.client import PoliteClient
from castudy.acquire.crawl import discover, saved_page_url
from castudy.acquire.models import DiscoveredLink, ParseResult
from castudy.acquire.parsers import Route, route
from castudy.db.models import ListingPage, SourceItem
from castudy.testing.icai import FakeClock

POST = "https://www.icai.org/post"
CDN = "https://resource.cdn.icai.org"
SEED, CHILD, BROKEN, ELSEWHERE = (f"{POST}/{name}" for name in ("seed", "child", "broken", "x"))


def toy(url: str, html: str) -> ParseResult:
    """Toy listing format: `follow <url>` and `link <url> <category> key=value…` lines."""
    links, follow = [], []
    for line in html.splitlines():
        kind, _, rest = line.partition(" ")
        if kind == "follow":
            follow.append(rest)
        elif kind == "link":
            href, category, *pairs = rest.split()
            fields = dict(pair.split("=", 1) for pair in pairs)
            links.append(DiscoveredLink(url=href, category=category, title=href, **fields))  # type: ignore[arg-type]
    return ParseResult(links=links, follow=follow)


ROUTES: list[Route] = [route(r"https://www\.icai\.org/post/(seed|child|broken)", toy)]

SEED_HTML = f"""follow {CHILD}
follow {BROKEN}
follow {ELSEWHERE}
follow {CHILD}
link {CDN}/1rtp.pdf rtp paper=1 attempt=2026-11 role=question
link {CDN}/2sm.pdf study_material paper=1 edition=2027-05 part=M1
link {CDN}/3rtp-hi.pdf rtp paper=1 attempt=2026-11 language=hi role=question
"""
CHILD_HTML = f"""follow {SEED}
link {CDN}/1rtp.pdf rtp paper=2 attempt=2026-11 part=all
link {CDN}/2sm.pdf study_material paper=1 edition=2027-05 part=M1
"""


def make_client(pages: dict[str, str]) -> PoliteClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = pages.get(str(request.url))
        return httpx.Response(404) if body is None else httpx.Response(200, text=body)

    return PoliteClient(transport=httpx.MockTransport(handler), clock=FakeClock())


def run(engine: Engine, pages: dict[str, str], **kwargs: object) -> crawl.DiscoveryResult:
    with make_client(pages) as client, Session(engine) as session:
        return discover(client, session, seeds=(SEED, SEED), routes=ROUTES, **kwargs)  # type: ignore[arg-type]


def rows(engine: Engine) -> dict[str, SourceItem]:
    with Session(engine) as session:
        return {
            row.url.removeprefix(f"{CDN}/"): row
            for row in session.scalars(select(SourceItem)).all()
        }


def test_crawl_is_deterministic_dedupes_and_records_conflicts(engine: Engine) -> None:
    pages = {SEED: SEED_HTML, CHILD: CHILD_HTML}
    with make_client(pages) as client, Session(engine) as session:
        result = discover(client, session, seeds=(SEED, SEED), routes=ROUTES)
        # seed and child succeed; robots.txt and the broken page are 404s
        assert client.stats.html == 2 and client.stats.by_status == {200: 2, 404: 2}

    assert result.pages == [SEED, CHILD]
    assert result.unrouted == [ELSEWHERE]
    assert [error.url for error in result.page_errors] == [BROKEN]
    assert "HTTP 404" in result.page_errors[0].error
    assert [url.removeprefix(f"{CDN}/") for url in result.links] == [
        "1rtp.pdf", "2sm.pdf", "3rtp-hi.pdf",
    ]  # fmt: skip
    rtp = result.links[f"{CDN}/1rtp.pdf"]
    assert (rtp.paper, rtp.part, rtp.role) == (1, "all", "question")  # first wins, gaps filled
    assert [(c.field, c.kept, c.other, c.kept_from, c.other_from) for c in result.conflicts] == [
        ("paper", 1, 2, SEED, CHILD)
    ]
    assert result.rows_inserted == 3 and result.rows_changed == 0

    stored = rows(engine)
    assert stored["1rtp.pdf"].listing_url == SEED
    assert stored["1rtp.pdf"].status == "discovered" and stored["1rtp.pdf"].part == "all"
    assert (stored["3rtp-hi.pdf"].status, stored["3rtp-hi.pdf"].skip_reason) == (
        "skipped", "hindi",
    )  # fmt: skip
    with Session(engine) as session:
        listing = {p.url: p for p in session.scalars(select(ListingPage))}
    assert set(listing) == {SEED, CHILD}
    assert (listing[SEED].parser, listing[SEED].link_count) == ("toy", 7)  # 3 files + 4 follows
    assert listing[SEED].previous_link_count is None


def test_second_discover_changes_no_rows(engine: Engine) -> None:
    pages = {SEED: SEED_HTML, CHILD: CHILD_HTML}
    run(engine, pages)
    before = rows(engine)
    again = run(engine, pages)
    assert (again.rows_inserted, again.rows_changed) == (0, 0)
    after = rows(engine)
    assert after["2sm.pdf"].last_seen_at > before["2sm.pdf"].last_seen_at  # bookkeeping only


def test_changed_metadata_and_listing_drop_are_tracked(engine: Engine) -> None:
    run(engine, {SEED: SEED_HTML, CHILD: CHILD_HTML})
    with Session(engine) as session:
        first_changed = session.scalars(
            select(ListingPage.changed_at).where(ListingPage.url == SEED)
        ).one()
    edited = SEED_HTML.replace("edition=2027-05 part=M1", "edition=2027-05 part=M2")
    edited = "\n".join(line for line in edited.splitlines() if "3rtp-hi" not in line)
    result = run(engine, {SEED: edited, CHILD: CHILD_HTML.replace("part=M1", "part=M2")})
    assert (result.rows_inserted, result.rows_changed) == (0, 1)
    assert rows(engine)["2sm.pdf"].part == "M2"
    with Session(engine) as session:
        page = session.scalars(select(ListingPage).where(ListingPage.url == SEED)).one()
        assert (page.link_count, page.previous_link_count) == (6, 7)
        assert page.changed_at > first_changed


def test_status_transitions_follow_scope(engine: Engine) -> None:
    run(engine, {SEED: SEED_HTML, CHILD: CHILD_HTML})
    with Session(engine) as session:
        sm = session.scalars(select(SourceItem).where(SourceItem.url == f"{CDN}/2sm.pdf")).one()
        sm.status, sm.sha256 = "downloaded", "a" * 64
        session.commit()
    newer = SEED_HTML.replace("language=hi ", "") + (
        f"link {CDN}/4sm.pdf study_material paper=1 edition=2027-05 part=M1\n"
        f"link {CDN}/5sm.pdf study_material paper=1 edition=2026-11 part=M1\n"
    )
    newer = newer.replace("2sm.pdf study_material paper=1 edition=2027-05",
                          "2sm.pdf study_material paper=1 edition=2026-05")  # fmt: skip
    result = run(engine, {SEED: newer, CHILD: CHILD_HTML.replace("2027-05", "2026-05")})
    stored = rows(engine)
    assert stored["2sm.pdf"].status == "downloaded"  # superseded but kept
    assert stored["2sm.pdf"].edition == "2026-05"
    assert (stored["5sm.pdf"].status, stored["5sm.pdf"].skip_reason) == (
        "skipped", "older edition",
    )  # fmt: skip
    assert (stored["3rtp-hi.pdf"].status, stored["3rtp-hi.pdf"].skip_reason) == (
        "discovered", None,
    )  # fmt: skip
    # 2sm: edition changed; 3rtp-hi: language and status changed
    assert (result.rows_inserted, result.rows_changed) == (2, 2)


def test_category_filter_limits_manifest(engine: Engine) -> None:
    result = run(engine, {SEED: SEED_HTML, CHILD: CHILD_HTML}, categories=["study_material"])
    assert len(result.links) == 3 and result.rows_inserted == 1
    assert set(rows(engine)) == {"2sm.pdf"}


def test_saved_pages_are_parsed_offline(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = tmp_path / "mtp.html"
    saved.write_text(
        "<!-- saved from url=(0040)https://boslive.icai.org/mtp.php?c=Final -->\n"
        f"link {CDN}/9mtp.pdf mtp paper=1 attempt=2027-05 part=S1 role=question\n"
    )
    monkeypatch.setattr(crawl, "saved_page_parser", lambda: toy)
    with make_client({}) as client, Session(engine) as session:
        result = discover(client, session, seeds=(), routes=ROUTES, saved_pages=[saved])
        assert client.stats.html == 0
    assert result.pages == ["https://boslive.icai.org/mtp.php?c=Final"]
    row = rows(engine)["9mtp.pdf"]
    assert (row.category, row.part, row.listing_url) == ("mtp", "S1", result.pages[0])


def test_saved_page_without_parser_fails_before_network(engine: Engine, tmp_path: Path) -> None:
    saved = tmp_path / "page.html"
    saved.write_text("<html></html>")
    assert saved_page_url("<html></html>", saved) == saved.resolve().as_uri()
    with make_client({}) as client, Session(engine) as session:
        with pytest.raises(NotImplementedError, match="mtp-access"):
            discover(client, session, routes=ROUTES, saved_pages=[saved])
        assert client.stats.html == 0


def test_parser_change_on_unchanged_page_refreshes_count(engine: Engine) -> None:
    pages = {SEED: SEED_HTML, CHILD: CHILD_HTML}
    run(engine, pages)

    def fewer(url: str, html: str) -> ParseResult:
        return ParseResult(follow=toy(url, html).follow)

    with make_client(pages) as client, Session(engine) as session:
        discover(client, session, seeds=(SEED,), routes=[route(r".*/seed", fewer)])
    with Session(engine) as session:
        page = session.scalars(select(ListingPage).where(ListingPage.url == SEED)).one()
        assert (page.link_count, page.previous_link_count) == (4, None)
