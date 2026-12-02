from collections import Counter

import pytest

from castudy.acquire.models import CATEGORIES, DiscoveredLink, ParseResult
from castudy.acquire.parsers import SEEDS, parser_for
from castudy.acquire.parsers.icai_post import ROUTES, parse_question_papers, parse_sm_index
from castudy.testing.icai import load_fixture

CDN = "https://resource.cdn.icai.org"
POST = "https://www.icai.org/post"

# fixture → route name; every www.icai.org fixture lane A parses.
ROUTED = {
    "sm_p1": "parse_sm_index",
    "sm_p2": "parse_sm_index",
    "sm_p3": "parse_sm_index",
    "sm_p4": "parse_sm_index",
    "sm_p5": "parse_sm_index",
    "sm_p6": "parse_ibs",
    "sm_p4_arch": "parse_sm_archives",
    "sm_p1_may2027": "parse_sm_edition",
    "sm_p3_may2027": "parse_sm_edition",
    "sm_p4_mn2027": "parse_sm_edition",
    "sm_p5_mn2027": "parse_sm_edition",
    "qp": "parse_question_papers",
    "sugg_final": "parse_sa_index",
    "sugg_may2026": "parse_sa_attempt",
    "csb_final": "parse_csb_index",
    "csb_final_may2026": "parse_csb_edition",
    "syl_final": "parse_syllabus",
}


def parse(name: str) -> ParseResult:
    url, html = load_fixture(name)
    found = parser_for(url, ROUTES)
    assert found is not None, url
    return found.parser(url, html)


def by_url(result: ParseResult) -> dict[str, DiscoveredLink]:
    return {link.url: link for link in result.links}


@pytest.mark.parametrize(("name", "parser"), sorted(ROUTED.items()))
def test_every_fixture_routes_to_its_parser(name: str, parser: str) -> None:
    url, _ = load_fixture(name)
    found = parser_for(url, ROUTES)
    assert found is not None and found.name == parser


def test_unrelated_pages_are_not_routed() -> None:
    for url in (
        f"{POST}/case-scenarios-booklet",  # course chooser, not a Final page
        f"{POST}/hm-sm-final-p4-may-nov2026",
        f"{POST}/sm-final-p3-may2026-hindi-version",
        f"{POST}/sugg-ans-final-jan2026-hindi",
        f"{POST}/19167",  # an archived edition page
        "https://boslive.icai.org/education_content_rtp.php?c=Final",
    ):
        assert parser_for(url, ROUTES) is None, url


def test_icai_seeds_are_routed() -> None:
    for seed in SEEDS:
        if seed.startswith("https://www.icai.org/"):
            assert parser_for(seed, ROUTES) is not None, seed


@pytest.mark.parametrize("name", sorted(ROUTED))
def test_every_link_is_complete(name: str) -> None:
    result = parse(name)
    urls = [link.url for link in result.links]
    assert len(urls) == len(set(urls))
    for link in result.links:
        DiscoveredLink.model_validate(link.model_dump())
        assert link.category in CATEGORIES
        assert link.role is not None
        assert link.url.startswith(CDN + "/")
        assert link.upload_id is not None and link.url.startswith(f"{CDN}/{link.upload_id}")
        assert link.context and link.context[0]
    for target in result.follow:
        assert parser_for(target, ROUTES) is not None, target


# ------------------------------------------------------------------ study-material index


def test_sm_index_follows_editions_and_archives() -> None:
    assert parse("sm_p1").follow == [
        f"{POST}/sm-final-p1-may2027",
        f"{POST}/sm-final-p1-may2026",
        f"{POST}/sm-final-p1-may2025",
        f"{POST}/sm-final-paper1-archives",
    ]
    assert parse("sm_p1").links == []
    assert len(parse("sm_p2").follow) == 3


def test_sm_index_updates_take_edition_from_bullet_and_attempt_from_text() -> None:
    result = parse("sm_p4")
    assert result.follow == [
        f"{POST}/sm-final-p4-may-nov2027",
        f"{POST}/sm-final-p4-may-nov2026",
        f"{POST}/sm-final-paper4-archives",
    ]
    links = by_url(result)
    assert len(links) == 2
    corrigendum = links[f"{CDN}/90008sm-final-p4-corrigendum.pdf"]
    assert (corrigendum.category, corrigendum.role) == ("sm_corrigendum", "corrigendum")
    assert (corrigendum.paper, corrigendum.edition, corrigendum.attempt) == (4, "2026-05", None)
    # The slug says may2026; the visible text says November 2026.
    judicial = links[f"{CDN}/90669bos-aps4077-ju-may2026.pdf"]
    assert (judicial.category, judicial.role) == ("judicial_update", "reference")
    assert (judicial.paper, judicial.edition, judicial.attempt) == (4, "2026-05", "2026-11")
    assert judicial.upload_id == 90669 and judicial.language == "en"


def test_sm_index_ignores_comment_hidden_blocks() -> None:
    result = parse("sm_p4")
    titles = [link.title for link in result.links]
    assert "Judicial Update for May, 2026 Examination" not in titles
    hidden_2025 = {
        f"{CDN}/87436bos-aps1873-corrigendum.pdf",
        f"{CDN}/86345bos-aps947-statutory-fnl-sep2025.pdf",
        f"{CDN}/84599bos68185.pdf",
    }
    assert not hidden_2025 & set(by_url(result))
    assert f"{POST}/sm-final-p4-may-nov2025" not in result.follow
    hidden_p5 = by_url(parse("sm_p5"))
    assert f"{CDN}/84374bos67982.pdf" not in hidden_p5
    assert f"{POST}/sm-final-p5-may-nov-2025" not in parse("sm_p5").follow


def test_sm_index_shared_year_and_misleading_slug() -> None:
    # "(Applicable for May/September 2025 & January 2026 Exams)" is the May 2025 edition.
    (corrigendum,) = parse("sm_p3").links
    assert corrigendum.category == "sm_corrigendum"
    assert (corrigendum.paper, corrigendum.edition) == (3, "2025-05")
    # `sm-final-p5-may-aug-2025` is the May/Nov 2026 edition: its updates say so.
    result = parse("sm_p5")
    assert f"{POST}/sm-final-p5-may-aug-2025" in result.follow
    links = by_url(result)
    statutory = links[f"{CDN}/90104bos-aps3735.pdf"]
    assert (statutory.category, statutory.paper) == ("statutory_update", 5)
    assert (statutory.edition, statutory.attempt) == ("2026-05", "2026-11")
    assert links[f"{CDN}/91152bos-aps3735-corrigendum.pdf"].edition == "2026-05"


def test_archives_record_pdfs_but_follow_nothing() -> None:
    result = parse("sm_p4_arch")
    assert result.follow == []
    assert Counter(link.category for link in result.links) == {
        "sm_corrigendum": 1,
        "judicial_update": 1,
        "statutory_update": 1,
    }
    assert {link.edition for link in result.links} == {"2024-11"}
    statutory = by_url(result)[f"{CDN}/80554bos64747.pdf"]
    assert (statutory.paper, statutory.attempt) == (4, "2024-11")


def test_ibs_page_lists_case_digests() -> None:
    result = parse("sm_p6")
    assert result.follow == []
    assert [(link.upload_id, link.category, link.paper) for link in result.links] == [
        (86797, "ibs_case_digest", 6),
        (80945, "ibs_case_digest", 6),
    ]
    # Fifteen case studies and the dated weekly ones are commented out.
    assert all(not link.title.startswith("Case Study") for link in result.links)


# ------------------------------------------------------------------ edition pages


@pytest.mark.parametrize(
    ("name", "paper", "count"),
    [("sm_p1_may2027", 1, 70), ("sm_p3_may2027", 3, 24), ("sm_p4_mn2027", 4, 37),
     ("sm_p5_mn2027", 5, 36)],
)  # fmt: skip
def test_edition_pages(name: str, paper: int, count: int) -> None:
    links = parse(name).links
    assert len(links) == count
    assert {(link.category, link.paper, link.edition, link.role) for link in links} == {
        ("study_material", paper, "2027-05", "reference")
    }
    parts = [link.part for link in links]
    assert None not in parts and len(parts) == len(set(parts))


def test_edition_parts_from_headings_not_slugs() -> None:
    p1 = by_url(parse("sm_p1_may2027"))
    unit = p1[f"{CDN}/94778bos-aps6581-ch3u1.pdf"]
    assert unit.part == "M1/Ch3/U1"
    assert unit.title == 'Unit 1: Ind AS 1 "Presentation of Financial Statements"'
    assert unit.context[1:] == (
        "MODULE 1",
        "Chapter 3: Ind AS on Presentation of General Purpose Financial Statements",
    )
    assert unit.context[0].startswith("Final Course - Paper -1 - Financial Reporting")
    assert p1[f"{CDN}/94766bos-aps6581-ip-m1.pdf"].part == "M1/IP"
    assert p1[f"{CDN}/94765bos-aps6581-annex-m1.pdf"].part == "M1/Annex"
    assert p1[f"{CDN}/94767bos-aps6581-pq-m1.pdf"].part == "practice-questions-M1"
    assert p1[f"{CDN}/94807bos-aps6581-ch9.pdf"].part == "M4/Ch9"
    assert p1[f"{CDN}/94806bos-aps6581-tyk-m4.pdf"].part == "M4/Ch11/test-your-knowledge"
    assert p1[f"{CDN}/94889bos-aps6581-cross-a-m1.pdf"].part == "M1/crossword-answers"

    p3 = by_url(parse("sm_p3_may2027"))
    # Module 2's initial pages are named `ip-m3`; the heading wins.
    assert p3[f"{CDN}/94744bos-aps6580-ip-m3.pdf"].part == "M2/IP"
    assert p3[f"{CDN}/94758bos-aps6580-ch14u1.pdf"].part == "M2/Ch14/U1"
    # The copyright page is listed under two modules; the first listing wins.
    assert p3[f"{CDN}/95082bos-aps6580-copy-right.pdf"].part == "M1/copyright"

    p4 = by_url(parse("sm_p4_mn2027"))
    assert p4[f"{CDN}/94849bos-aps5939-annex1-m1.pdf"].part == "M1/Annex1"
    assert p4[f"{CDN}/94680bos-aps5939-annex-m3.pdf"].part == "M3/Annex"
    assert p4[f"{CDN}/94851bos-aps5939-notification.pdf"].part == "M1/notifications"
    spaced = p4[f"{CDN}/94202CHP-8%20Deduction%20from%20Gross%20Total%20Income.pdf"]
    assert (spaced.part, spaced.upload_id) == ("M1/Ch8", 94202)


def test_edition_page_labels_closed_before_their_lists() -> None:
    # Module-4 of Paper 5 is an `<li>` closed before its `<ul>`; chapters restart at 1.
    p5 = by_url(parse("sm_p5_mn2027"))
    customs = p5[f"{CDN}/94733bos-aps6312-p5-m4ch1.pdf"]
    assert customs.part == "M4/Ch1"
    assert customs.context[1:] == ("Part-II: Customs & FTP", "Module-4")
    assert p5[f"{CDN}/94276bos-aps6312-p5ch1.pdf"].part == "M1/Ch1"


def test_edition_pages_ignore_commented_hindi_medium() -> None:
    for name in ("sm_p1_may2027", "sm_p3_may2027", "sm_p4_mn2027", "sm_p5_mn2027"):
        result = parse(name)
        assert result.follow == []
        assert all(link.language == "en" for link in result.links)
        assert all("hindi" not in link.url.lower() for link in result.links)


# ------------------------------------------------------------------ exam papers


def test_question_papers() -> None:
    links = parse("qp").links
    assert len(links) == 42
    assert {(link.category, link.role, link.language) for link in links} == {
        ("question_paper", "question", "en")
    }
    per_attempt = Counter(link.attempt for link in links)
    assert per_attempt == {
        attempt: 6
        for attempt in ("2026-11", "2026-05", "2026-01", "2025-09", "2025-05", "2024-11",
                        "2024-05")
    }  # fmt: skip
    for attempt in per_attempt:
        assert sorted(link.paper for link in links if link.attempt == attempt) == [1, 2, 3, 4, 5, 6]
    paper5 = by_url(parse("qp"))[f"{CDN}/88300bos-final160925-p5.pdf"]
    assert (paper5.paper, paper5.attempt, paper5.group_no) == (5, "2025-09", None)


def test_suggested_answer_index_follows_english_attempts() -> None:
    result = parse("sugg_final")
    assert result.links == []
    assert result.follow == [
        f"{POST}/sugg-ans-final-{slug}"
        for slug in ("may2026", "jan2026", "sep2025", "may2025", "nov2024", "may2024")
    ]


def test_suggested_answers_per_paper_and_group_wise() -> None:
    result = parse("sugg_may2026")
    assert result.follow == []
    assert len(result.links) == 8
    assert {(link.category, link.role, link.attempt) for link in result.links} == {
        ("suggested_answer", "answer", "2026-05")
    }
    links = by_url(result)
    assert links[f"{CDN}/92768bos-sa-final-may2026-p4.pdf"].paper == 4
    group = links[f"{CDN}/93640bos-sa-final-may2026-sa2.pdf"]
    assert (group.paper, group.group_no) == (None, 2)
    assert "Examiner" not in " ".join(link.title for link in result.links)


# ------------------------------------------------------------------ case scenarios, syllabus


def test_case_scenarios() -> None:
    index = parse("csb_final")
    assert index.links == []
    assert index.follow == [f"{POST}/bos-csb-final-may2026", f"{POST}/bos-csb-final-may2025"]

    result = parse("csb_final_may2026")
    assert len(result.links) == 6
    assert {(link.category, link.edition, link.attempt) for link in result.links} == {
        ("case_scenario", "2026-05", None)
    }
    links = by_url(result)
    booklet = links[f"{CDN}/90961bos-aps4227-p1.pdf"]
    assert (booklet.paper, booklet.role) == (1, "combined")
    corrigendum = links[f"{CDN}/91969bos-aps4227-corrigendum.pdf"]
    assert (corrigendum.paper, corrigendum.role) == (4, "corrigendum")
    # Paper 6 is commented out.
    assert 6 not in {link.paper for link in result.links}


def test_syllabus() -> None:
    links = parse("syl_final").links
    assert len(links) == 7
    assert {(link.category, link.role) for link in links} == {("syllabus", "reference")}
    assert [link.paper for link in links] == [1, 2, 3, 4, 5, 5, 6]
    assert [link.part for link in links if link.paper == 5] == ["Part1", "Part2"]


# ------------------------------------------------------------------ synthetic edge cases


def _page(body: str) -> str:
    return (
        '<html><body><nav aria-label="breadcrumb"><ol><li>Final Course - Paper-4: Direct Tax'
        "</li></ol></nav>"
        f'<div class="container shadow"><table><tr><td>{body}</td></tr></table></div>'
        "</body></html>"
    )


def test_hindi_pdfs_are_recorded_as_hindi_and_hindi_pages_not_followed() -> None:
    html = _page(
        "<ul><li><strong>(Applicable for May 2027 Exam Onwards)</strong><ul>"
        f'<li><a href="{POST}/sm-final-p4-may2027">Paper-4</a></li>'
        f'<li><a href="{POST}/hm-sm-final-p4-may2027">Hindi Medium</a></li>'
        f'<li><a href="{CDN}/99001bos-hindi.pdf">Corrigendum (Hindi)</a></li>'
        f'<li><a href="{CDN}/99001bos-hindi.pdf">Corrigendum (Hindi)</a></li>'
        "</ul></li></ul>"
    )
    result = parse_sm_index(f"{POST}/sm-final-paper4", html)
    assert result.follow == [f"{POST}/sm-final-p4-may2027"]
    (link,) = result.links
    assert (link.language, link.category, link.edition, link.paper) == (
        "hi",
        "sm_corrigendum",
        "2027-05",
        4,
    )


def test_page_without_content_container_yields_nothing() -> None:
    html = f'<html><body><nav><a href="{CDN}/1menu.pdf">Paper-1 May 2026</a></nav></body></html>'
    assert parse_question_papers(f"{POST}/question-papers-final-course", html) == ParseResult()


def test_examiner_comments_are_not_answers() -> None:
    # Found by the B1 independent spot-check: ec-g1/ec-g2 were recorded as answers.
    links = {link.url.rsplit("/", 1)[1]: link for link in parse("sugg_jan2026").links}
    assert len(links) == 10
    comment = links["91586bos-aps4314-final-ec-g1.pdf"]
    assert (comment.role, comment.part, comment.group_no) == ("reference", "examiner-comments", 1)
    answer = links["91588bos-aps4314-final-sa-g1.pdf"]
    assert (answer.role, answer.part, answer.group_no) == ("answer", None, 1)
    assert links["91144bos-aps4314-sa-jan2026-p4.pdf"].paper == 4
    assert {link.attempt for link in links.values()} == {"2026-01"}
