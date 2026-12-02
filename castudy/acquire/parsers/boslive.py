"""Lane B: parsers for boslive.icai.org listing pages and saved (signed-in) MTP pages."""

from castudy.acquire.models import ParseResult
from castudy.acquire.parsers import Route

ROUTES: list[Route] = []


def parse_saved_mtp(url: str, html: str) -> ParseResult:
    """Links on an MTP listing page the owner saved while signed in (docs/owner/mtp-access.md)."""
    raise NotImplementedError("no owner-saved MTP sample page yet; see docs/owner/mtp-access.md")
