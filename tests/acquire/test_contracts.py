import httpx
import pytest
from pydantic import ValidationError

from castudy.acquire.client import FetchError, PoliteClient
from castudy.acquire.models import (
    DiscoveredLink,
    ParseResult,
    attempts_in,
    group_in,
    normalise_url,
    paper_in,
    upload_id_from_url,
)
from castudy.acquire.parsers import SEEDS, Route, parser_for, route
from castudy.testing.icai import FakeClock, load_fixture

CDN = "https://resource.cdn.icai.org"


def test_normalise_url_encodes_spaces_exactly_once() -> None:
    raw = f"{CDN}/94202CHP-8 Deduction from Gross Total Income.pdf"
    once = normalise_url(raw)
    assert once == f"{CDN}/94202CHP-8%20Deduction%20from%20Gross%20Total%20Income.pdf"
    assert normalise_url(once) == once


def test_normalise_url_resolves_relative_and_query() -> None:
    page = "https://boslive.icai.org/education_content_rtp.php?c=Final"
    href = "education_content_rtp_list.php?c=Final&content_year=November, 2026"
    assert normalise_url(href, page) == (
        "https://boslive.icai.org/education_content_rtp_list.php"
        "?c=Final&content_year=November,%202026"
    )


def test_upload_id_only_for_cdn() -> None:
    assert upload_id_from_url(f"{CDN}/93963bos-aps6169-rtp-nov2026-ch1.pdf") == 93963
    assert upload_id_from_url("https://www.icai.org/post/19442") is None


def test_attempts_in() -> None:
    assert attempts_in("(Applicable for May 2027 and Nov 2027 Examinations)") == [
        "2027-05",
        "2027-11",
    ]
    assert attempts_in("November, 2026") == ["2026-11"]
    assert attempts_in("Sept. 2025") == ["2025-09"]
    assert attempts_in("Paper-4") == []
    assert attempts_in("May/ September 2025 & January 2026") == ["2025-05", "2025-09", "2026-01"]
    assert attempts_in("for May/June, 2024 Examination") == ["2024-05", "2024-06"]


def test_discovered_link_validates() -> None:
    link = DiscoveredLink(
        url=f"{CDN}/a b.pdf", category="rtp", title="  Paper-1:\n Financial  Reporting ",
        paper=1, attempt="2026-11", role="question", context=("RTP", "November, 2026"),
    )  # fmt: skip
    assert link.url == f"{CDN}/a%20b.pdf"
    assert link.title == "Paper-1: Financial Reporting"
    for bad in ({"paper": 7}, {"attempt": "Nov 2026"}, {"category": "video"}, {"group_no": 3}):
        with pytest.raises(ValidationError):
            DiscoveredLink(**{"url": f"{CDN}/a.pdf", "category": "rtp", "title": "x", **bad})
    with pytest.raises(ValidationError):
        DiscoveredLink(url="/relative.pdf", category="rtp", title="x")


def test_parse_result_normalises_follow() -> None:
    result = ParseResult(follow=["https://www.icai.org/post/a b"])
    assert result.follow == ["https://www.icai.org/post/a%20b"]


def test_parser_for_uses_first_matching_route() -> None:
    def first(url: str, html: str) -> ParseResult:
        return ParseResult()

    routes: list[Route] = [route(r"https://www\.icai\.org/post/.*", first)]
    found = parser_for("https://www.icai.org/post/sm-final-paper4", routes)
    assert found is not None and found.name == "first"
    assert parser_for("https://example.test/", routes) is None
    assert len(SEEDS) == len(set(SEEDS))


def test_fixtures_carry_their_source_url() -> None:
    url, html = load_fixture("rtp_nov2026")
    assert url.startswith("https://boslive.icai.org/education_content_rtp_list.php")
    assert "93963bos-aps6169-rtp-nov2026-ch1.pdf" in html


# ---------------------------------------------------------------- PoliteClient


def _client(handler: httpx.MockTransport, clock: FakeClock) -> PoliteClient:
    return PoliteClient(transport=handler, clock=clock, backoff=1.0)


def test_client_spaces_requests_on_one_clock() -> None:
    seen: list[tuple[str, float]] = []
    clock = FakeClock()

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, clock.now))
        assert request.headers["user-agent"].startswith("castudy/")
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.host == "resource.cdn.icai.org":
            return httpx.Response(200, content=b"%PDF-1.7", headers={"etag": '"e1"'})
        return httpx.Response(200, text="<html></html>")

    with _client(httpx.MockTransport(handle), clock) as client:
        client.get_html("https://www.icai.org/post/a")
        client.get_html("https://www.icai.org/post/b")
        client.get_file(f"{CDN}/1a.pdf")
        client.get_file(f"{CDN}/2b.pdf")
    times = [t for _, t in seen]
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    # robots → a (html 5s) → b (html 5s) → 1a.pdf (cdn 3s) → 2b.pdf (cdn 3s)
    assert gaps == [5.0, 5.0, 3.0, 3.0]
    assert [path for path, _ in seen][0] == "/robots.txt"
    assert client.stats.html == 2 and client.stats.cdn == 2


def test_client_conditional_get_and_304() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.headers.get("if-none-match") == '"e1"':
            return httpx.Response(304, headers={"etag": '"e1"'})
        return httpx.Response(200, content=b"%PDF", headers={"etag": '"e1"'})

    with _client(httpx.MockTransport(handle), FakeClock()) as client:
        first = client.get_file(f"{CDN}/1a.pdf")
        again = client.get_file(f"{CDN}/1a.pdf", etag=first.etag)
    assert first.status == "ok" and first.content == b"%PDF"
    assert again.status == "not_modified" and again.content is None
    assert client.stats.not_modified == 1


def test_client_retries_5xx_then_gives_up_on_4xx() -> None:
    calls = {"n": 0}

    def handle(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if request.url.path == "/flaky.pdf":
            return httpx.Response(503) if calls["n"] < 3 else httpx.Response(200, content=b"x")
        return httpx.Response(404)

    clock = FakeClock()
    with _client(httpx.MockTransport(handle), clock) as client:
        assert client.get_file(f"{CDN}/flaky.pdf").content == b"x"
        assert client.stats.retries == 2
        with pytest.raises(FetchError) as error:
            client.get_file(f"{CDN}/missing.pdf")
    assert error.value.status == 404
    assert 1.0 in clock.sleeps and 2.0 in clock.sleeps  # exponential backoff


def test_client_refuses_other_hosts_and_robots_disallow() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, text="ok")

    with _client(httpx.MockTransport(handle), FakeClock()) as client:
        with pytest.raises(FetchError):
            client.get_html("https://example.test/")
        with pytest.raises(FetchError):
            client.get_file("https://www.icai.org/x.pdf")
        with pytest.raises(FetchError, match="robots"):
            client.get_html("https://boslive.icai.org/private/page.php")
        assert client.get_html("https://boslive.icai.org/home.php").text == "ok"
        notice = client.get_file("https://boslive.icai.org/assets/notice.pdf")
        assert notice.status == "ok" and client.stats.cdn == 0
        mtp = client.get_file("https://boslive.icai.org/mock_test_paper/MTP_53_42_Q.pdf")
        assert mtp.status == "ok" and client.stats.cdn == 0
        with pytest.raises(FetchError, match="only downloaded"):
            client.get_file("https://boslive.icai.org/mock_test_paper_details.php?id=53")


def test_paper_and_group_in() -> None:
    assert paper_in("Paper-4: Direct Tax Laws & International Taxation") == 4
    assert paper_in("Paper 1 and Paper 2") is None
    assert paper_in("Corrigendum") is None
    assert group_in("Group-II") == 2
    assert group_in("Model Test Papers Group I") == 1
    assert group_in("Group I and Group II") is None
