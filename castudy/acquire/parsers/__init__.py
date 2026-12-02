"""Parser registry: which parser reads which listing page, and where a crawl starts.

Lane A fills `icai_post.ROUTES` (www.icai.org/post/...), lane B `boslive.ROUTES`
(boslive.icai.org). The crawl engine only uses `SEEDS` and `parser_for`.
"""

import re
from dataclasses import dataclass

from castudy.acquire.models import Parser, normalise_url


@dataclass(frozen=True)
class Route:
    """`pattern` is matched (re.fullmatch) against the normalised page URL."""

    pattern: re.Pattern[str]
    parser: Parser
    name: str


def route(pattern: str, parser: Parser) -> Route:
    return Route(re.compile(pattern), parser, parser.__name__)


# Entry listing pages, one per family in the B1 plan's scope table.
SEEDS: tuple[str, ...] = tuple(
    normalise_url(url)
    for url in (
        "https://boslive.icai.org/education_content_study_material_new_scheme_language.php?c=final",
        "https://boslive.icai.org/education_content_rtp.php?c=Final",
        "https://boslive.icai.org/education_content_AmendmentsDevelopments.php?p=Amendments/Developments&c=final",
        "https://boslive.icai.org/education_content_modelTestPapers.php?c=Final",
        "https://boslive.icai.org/education_content_sectionwise.php?p=Section-wise_Skill%20wise%20Weightages",
        "https://boslive.icai.org/bos_announcement.php",
        "https://boslive.icai.org/education_content.php?p=Mock%20Test%20Papers",
        "https://www.icai.org/post/question-papers-final-course",
        "https://www.icai.org/post/suggested-answer-final-course",
        "https://www.icai.org/post/csb-final-course",
        "https://www.icai.org/post/19442",
        "https://www.icai.org/post/syllabus-nset-final",
    )
)


def all_routes() -> list[Route]:
    from castudy.acquire.parsers import boslive, icai_post

    return [*icai_post.ROUTES, *boslive.ROUTES]


def parser_for(url: str, routes: list[Route] | None = None) -> Route | None:
    """The first route whose pattern matches `url`, or None (the page is not followed)."""
    target = normalise_url(url)
    for candidate in all_routes() if routes is None else routes:
        if candidate.pattern.fullmatch(target):
            return candidate
    return None


def saved_page_parser() -> Parser:
    """Parser for a listing page the owner saved after signing in (MTPs; lane B)."""
    from castudy.acquire.parsers import boslive

    return boslive.parse_saved_mtp
