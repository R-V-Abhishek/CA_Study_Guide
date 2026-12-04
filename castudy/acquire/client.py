"""The one HTTP client for all ICAI traffic (frozen B1 contract).

- One shared clock: a request waits until the previous request (of any kind) is at least
  `html_interval` (HTML pages) or `cdn_interval` (CDN files) in the past. Requests are
  sequential, never concurrent.
- Honest user agent; retries with exponential backoff on 5xx, 429 and transport errors.
- Only ICAI hosts: HTML from `HTML_HOSTS`, files from `CDN_HOST` or boslive `/assets/` and
  `/mock_test_paper/` (MTP PDFs, public by URL; owner approved 2026-12-04).
- robots.txt is honoured on the HTML hosts. The CDN's robots.txt disallows everything; the
  owner explicitly accepted fetching from it for personal use (docs/2.0-plan.md, "Settled
  decisions: Acquisition", 2026-12-02), so it is not consulted there.
- File downloads are conditional GETs (If-None-Match / If-Modified-Since).

Tests inject `httpx.MockTransport` and a fake `Clock`, so nothing touches the network.
"""

import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Literal, Protocol
from urllib.parse import urlsplit

import httpx

from castudy import __version__
from castudy.acquire.models import CDN_HOST, HTML_HOSTS

USER_AGENT = f"castudy/{__version__} (personal study tool)"
ROBOTS_OVERRIDE = frozenset({CDN_HOST})
BOSLIVE_FILE_DIRS = ("/assets/", "/mock_test_paper/")


def file_kind(url: str) -> Literal["cdn", "html"] | None:
    """Where a file may be downloaded from, and so which spacing applies.

    CDN files use the CDN interval. A few public notices (e.g. study-material applicability
    lists) are served from boslive's own `/assets/`, and MTP PDFs from `/mock_test_paper/`;
    they are spaced like HTML requests and checked against robots.txt.
    """
    parts = urlsplit(url)
    if parts.netloc == CDN_HOST:
        return "cdn"
    if parts.netloc == "boslive.icai.org" and parts.path.startswith(BOSLIVE_FILE_DIRS):
        return "html"
    return None


class Clock(Protocol):
    def monotonic(self) -> float: ...
    def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class FetchError(Exception):
    """A request failed for good (after retries, or a non-retryable status)."""

    def __init__(self, url: str, reason: str, status: int | None = None) -> None:
        super().__init__(f"{url}: {reason}")
        self.url = url
        self.reason = reason
        self.status = status


@dataclass(frozen=True)
class HtmlPage:
    url: str  # final URL after redirects
    text: str


@dataclass(frozen=True)
class FileResponse:
    status: Literal["ok", "not_modified"]
    content: bytes | None  # None when not modified
    etag: str | None
    last_modified: str | None
    content_type: str | None


@dataclass
class RequestStats:
    html: int = 0
    cdn: int = 0
    not_modified: int = 0
    retries: int = 0
    bytes: int = 0
    waited_s: float = 0.0
    by_status: dict[int, int] = field(default_factory=dict)


class PoliteClient:
    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Clock | None = None,
        html_interval: float = 5.0,
        cdn_interval: float = 3.0,
        max_retries: int = 3,
        backoff: float = 10.0,
        timeout: float = 60.0,
        user_agent: str = USER_AGENT,
    ) -> None:
        self._http = httpx.Client(
            transport=transport,
            headers={"User-Agent": user_agent},
            timeout=timeout,
            follow_redirects=True,
        )
        self._clock = clock or SystemClock()
        self._user_agent = user_agent
        self._intervals = {"html": html_interval, "cdn": cdn_interval}
        self._max_retries = max_retries
        self._backoff = backoff
        self._last: float | None = None
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self.stats = RequestStats()

    def __enter__(self) -> "PoliteClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------------ public API

    def get_html(self, url: str) -> HtmlPage:
        host = urlsplit(url).netloc
        if host not in HTML_HOSTS:
            raise FetchError(url, f"host {host!r} is not an ICAI listing host")
        if not self._robots_allowed(url):
            raise FetchError(url, "disallowed by robots.txt")
        response = self._request("html", url, {})
        self.stats.html += 1
        return HtmlPage(url=str(response.url), text=response.text)

    def get_file(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FileResponse:
        kind = file_kind(url)
        if kind is None:
            dirs = ", ".join(BOSLIVE_FILE_DIRS)
            raise FetchError(url, f"files are only downloaded from {CDN_HOST} or boslive {dirs}")
        if kind == "html" and not self._robots_allowed(url):
            raise FetchError(url, "disallowed by robots.txt")
        headers: dict[str, str] = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        response = self._request(kind, url, headers)
        if kind == "cdn":
            self.stats.cdn += 1
        else:
            self.stats.html += 1
        meta = dict(
            etag=response.headers.get("etag"),
            last_modified=response.headers.get("last-modified"),
            content_type=response.headers.get("content-type"),
        )
        if response.status_code == 304:
            self.stats.not_modified += 1
            return FileResponse(status="not_modified", content=None, **meta)
        self.stats.bytes += len(response.content)
        return FileResponse(status="ok", content=response.content, **meta)

    # ------------------------------------------------------------------ internals

    def _wait(self, kind: str) -> None:
        if self._last is not None:
            remaining = self._last + self._intervals[kind] - self._clock.monotonic()
            if remaining > 0:
                self.stats.waited_s += remaining
                self._clock.sleep(remaining)
        self._last = self._clock.monotonic()

    def _request(self, kind: str, url: str, headers: dict[str, str]) -> httpx.Response:
        attempt = 0
        while True:
            self._wait(kind)
            try:
                response = self._http.get(url, headers=headers)
            except httpx.TransportError as exc:
                reason, status = f"{type(exc).__name__}: {exc}", None
            else:
                code = response.status_code
                self.stats.by_status[code] = self.stats.by_status.get(code, 0) + 1
                if code < 400:
                    return response
                reason, status = f"HTTP {code}", code
                if code < 500 and code != 429:
                    raise FetchError(url, reason, status)
            if attempt >= self._max_retries:
                raise FetchError(url, f"{reason} after {attempt + 1} tries", status)
            attempt += 1
            self.stats.retries += 1
            self._clock.sleep(self._backoff * 2 ** (attempt - 1))

    def _robots_allowed(self, url: str) -> bool:
        host = urlsplit(url).netloc
        if host in ROBOTS_OVERRIDE:
            return True
        if host not in self._robots:
            parser = urllib.robotparser.RobotFileParser()
            robots_url = f"https://{host}/robots.txt"
            try:
                response = self._request("html", robots_url, {})
                parser.parse(response.text.splitlines())
            except FetchError as exc:
                if exc.status is None or exc.status >= 500:
                    raise
                parser.parse([])  # 4xx: no robots.txt means no restrictions
            self._robots[host] = parser
        return self._robots[host].can_fetch(self._user_agent, url)
