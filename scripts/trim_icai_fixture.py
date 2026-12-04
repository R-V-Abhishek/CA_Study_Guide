"""Trim a saved ICAI listing page to a small test fixture: headings and link tables only.

The repo is public, so fixtures must never be full ICAI pages. This keeps the page title,
the breadcrumb and the content container (HTML comments included, because parsers must
prove they ignore comment-hidden links) and drops scripts, styles, images, navigation,
headers and footers.

    uv run python scripts/trim_icai_fixture.py SAVED.html URL OUT.html
"""

import sys
from pathlib import Path

from bs4 import BeautifulSoup, Tag

KEEP = [
    "nav[aria-label=breadcrumb]",  # www.icai.org breadcrumb
    "div.container.shadow",  # www.icai.org post body
    "div.inner-title",  # boslive page title
    "div.featured-area",  # boslive content area
    "div.col-md-8.offset-md-2",  # boslive study-material language/year lists
    "div.blog-details-content",  # boslive announcement details (PDF iframe)
    "div.bg-gray div.col-lg-12",  # boslive announcement list
]
# Long announcement lists keep their first entries plus every CA Final one.
LIST_ITEM = "div.announcement-section"
LIST_HEAD = 25
DROP = ["script", "style", "noscript", "img", "svg", "input", "button", "form", "link", "meta"]
# Saved MTP details pages carry the file names only in subscribe-form inputs; keep those
# (moved out of their form) and drop every other input, such as the student's reg_no.
KEEP_INPUTS = ("question_link", "answer_link")


def _keep_mtp_inputs(element: Tag) -> None:
    for form in element.find_all("form"):
        for field in form.find_all("input", attrs={"name": list(KEEP_INPUTS)}):
            form.insert_before(field.extract())
    for field in element.find_all("input"):
        if field.get("name") not in KEEP_INPUTS:
            field.decompose()


def trim(html: str, url: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    kept: list[Tag] = []
    for selector in KEEP:
        for element in soup.select(selector):
            if not any(element in parent.descendants for parent in kept):
                kept.append(element)
    if not kept:
        raise SystemExit(f"no content container found in {url}")
    for element in kept:
        _keep_mtp_inputs(element)
        for tag in element.find_all([name for name in DROP if name != "input"]):
            tag.decompose()
        for index, item in enumerate(element.select(LIST_ITEM)):
            if index >= LIST_HEAD and "final" not in item.get_text().lower():
                item.decompose()
    body = "\n".join(str(element) for element in kept)
    return (
        f"<!-- fixture source: {url} -->\n"
        "<!-- trimmed excerpt for parser tests; (c) ICAI, see scripts/trim_icai_fixture.py -->\n"
        f"<html><head><title>{title}</title></head><body>\n{body}\n</body></html>\n"
    )


def main() -> None:
    saved, url, out = sys.argv[1:4]
    html = Path(saved).read_text(encoding="utf-8", errors="replace")
    Path(out).write_text(trim(html, url), encoding="utf-8")


if __name__ == "__main__":
    main()
