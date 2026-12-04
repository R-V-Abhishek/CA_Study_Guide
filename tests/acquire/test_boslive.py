import pytest

from castudy.acquire.models import DiscoveredLink, ParseResult
from castudy.acquire.parsers import parser_for
from castudy.acquire.parsers.boslive import ROUTES, is_final_notice, parse_saved_mtp
from castudy.testing.icai import load_fixture

CDN = "https://resource.cdn.icai.org"
BOS = "https://boslive.icai.org"

ROUTED = {
    "sm_lang": "parse_sm_language",
    "sm_eng": "parse_sm_years",
    "sm_eng_may2027": "parse_sm_years",
    "bos_rtp": "parse_rtp_index",
    "rtp_nov2026": "parse_rtp_list",
    "rtp_may2026": "parse_rtp_list",
    "rtp_may2024": "parse_rtp_list",
    "rtp_jan2026_hi": "parse_rtp_list",
    "amend_final": "parse_amendments",
    "bos_ann": "parse_announcements",
    "ann614": "parse_announcement",
    "ann602": "parse_announcement",
    "ann576": "parse_announcement",
    "modeltp_final": "parse_model_test_papers",
    "sectionwise": "parse_sectionwise",
    "mtp": "parse_mock_test_page",
}
UNROUTED = ("sm_hi", "amend", "modeltp")


def parse(name: str) -> ParseResult:
    url, html = load_fixture(name)
    found = parser_for(url, ROUTES)
    assert found is not None, name
    return found.parser(url, html)


def by_url(result: ParseResult) -> dict[str, DiscoveredLink]:
    return {link.url: link for link in result.links}


@pytest.mark.parametrize("name", sorted(ROUTED))
def test_route_matches_fixture_and_links_validate(name: str) -> None:
    url, _ = load_fixture(name)
    found = parser_for(url, ROUTES)
    assert found is not None and found.name == ROUTED[name]
    result = parse(name)
    for link in result.links:
        assert DiscoveredLink.model_validate(link.model_dump()) == link
    assert len({link.url for link in result.links}) == len(result.links)
    assert len(set(result.follow)) == len(result.follow)


@pytest.mark.parametrize("name", UNROUTED)
def test_hindi_and_unfiltered_pages_are_not_routed(name: str) -> None:
    url, _ = load_fixture(name)
    assert parser_for(url, ROUTES) is None


# ---------------------------------------------------------------- study material


def test_sm_language_follows_english_only() -> None:
    result = parse("sm_lang")
    assert result.links == []
    assert result.follow == [f"{BOS}/study_material_new_paper_details.php?c=final&language=English"]


def test_sm_english_follows_every_year_page() -> None:
    result = parse("sm_eng")
    assert result.links == []
    assert [url.rsplit("year=", 1)[1] for url in result.follow] == [
        "Applicable%20for%20May%202027%20Exam%20Onwards",
        "Applicable%20for%20May%202026%20Exam%20Onwards",
        "Applicable%20for%20May%202025,%20September%202025%20and%20January%202026%20Exam%20Onwards",
    ]
    assert all(parser_for(url, ROUTES) is not None for url in result.follow)


def test_sm_year_page_follows_paper_indexes() -> None:
    result = parse("sm_eng_may2027")
    assert result.links == []
    assert result.follow == [
        *(f"https://www.icai.org/post/sm-final-paper{n}" for n in range(1, 6)),
        "https://www.icai.org/post/19442",
    ]


# ------------------------------------------------------------------------- RTPs


def test_rtp_index_follows_english_current_scheme_attempts() -> None:
    labels = [url.split("content_year=")[1] for url in parse("bos_rtp").follow]
    assert labels == [
        "November,%202026",
        "May,%202026",
        "January,%202026",
        "September%202025",
        "May,%202025",
        "November%202024",
        "May,%202024",
    ]


def test_rtp_index_skips_old_scheme_and_unlabelled_attempts() -> None:
    page = f"{BOS}/education_content_rtp.php?c=Final"
    html = """<html><body>
    <a href="education_content_rtp_list.php?c=Final&content_year=November, 2023"><h3>November, 2023</h3></a>
    <a href="education_content_rtp_list.php?c=Final&content_year=Archive"><h3>Archive</h3></a>
    <!-- <a href="education_content_rtp_list.php?c=Final&content_year=May, 2027">x</a> -->
    </body></html>"""  # noqa: E501
    found = parser_for(page, ROUTES)
    assert found is not None
    assert found.parser(page, html).follow == []


def test_rtp_list_metadata_from_row_not_slug() -> None:
    result = parse("rtp_nov2026")
    assert len(result.links) == 9
    links = by_url(result)
    first = links[f"{CDN}/93963bos-aps6169-rtp-nov2026-ch1.pdf"]
    assert first == DiscoveredLink(
        url=f"{CDN}/93963bos-aps6169-rtp-nov2026-ch1.pdf",
        category="rtp",
        title="Paper-1: Financial Reporting",
        context=("Revision Test Papers", "November, 2026"),
        paper=1,
        attempt="2026-11",
        language="en",
        role="combined",
        upload_id=93963,
    )
    corrigendum = links[f"{CDN}/94274bos-aps6169-rtp-nov2026-ch2-corrign.pdf"]
    assert (corrigendum.paper, corrigendum.group_no, corrigendum.role) == (2, None, "corrigendum")
    assert corrigendum.title == "Corrigendum (Paper-2: Advanced Financial Management)"
    group2 = links[f"{CDN}/93932bos-aps6169-rtp-nov2026-g2.pdf"]
    assert (group2.paper, group2.group_no, group2.title) == (None, 2, "Group-II")
    roles = [link.role for link in result.links]
    assert roles.count("corrigendum") == 1 and roles.count("combined") == 8


def test_rtp_list_older_layouts() -> None:
    may2026 = parse("rtp_may2026")
    assert len(may2026.links) == 8
    assert {link.attempt for link in may2026.links} == {"2026-05"}
    assert sorted(link.paper for link in may2026.links if link.paper) == [1, 2, 3, 4, 5, 6]

    may2024 = by_url(parse("rtp_may2024"))
    assert len(may2024) == 8
    group1 = may2024[f"{CDN}/79035bos63229-1.pdf"]
    assert (group1.group_no, group1.paper, group1.attempt) == (1, None, "2024-05")
    assert may2024[f"{CDN}/78898bos63053a.pdf"].paper == 3


def test_rtp_list_hindi() -> None:
    result = parse("rtp_jan2026_hi")
    assert len(result.links) == 8
    assert {(link.language, link.attempt) for link in result.links} == {("hi", "2026-01")}
    p4 = by_url(result)[f"{CDN}/89731bos-aps3202-jan2026-hindi-p4.pdf"]
    assert p4.paper == 4


def test_rtp_role_comes_from_page_text() -> None:
    page = f"{BOS}/education_content_rtp_list.php?c=Final&content_year=May, 2027"
    html = """<html><body><div class="inner-title"><h3>Revision Test Papers</h3></div>
    <table><thead><tr><th>Paper</th><th>Details</th></tr></thead><tbody>
    <tr><td>Paper-1: Financial Reporting - Suggested Answers</td>
        <td><a href="https://resource.cdn.icai.org/1a.pdf">Click Here</a></td></tr>
    <tr><td>Paper-2: AFM - Questions and Answers</td>
        <td><a href="https://resource.cdn.icai.org/2a.pdf">Click Here</a></td></tr>
    <tr><td>Group-I</td><td><a href="https://resource.cdn.icai.org/3a.pdf">Click Here</a></td></tr>
    <tr><td>Corrigendum</td><td><a href="https://resource.cdn.icai.org/4a.pdf">Click</a></td></tr>
    <tr><td>Paper-3: Audit</td><td><a href="https://resource.cdn.icai.org/1a.pdf">dup</a></td></tr>
    </tbody></table></body></html>"""
    found = parser_for(page, ROUTES)
    assert found is not None
    links = found.parser(page, html).links
    assert [(link.paper, link.group_no, link.role) for link in links] == [
        (1, None, "answer"),
        (2, None, "combined"),
        (None, 1, "combined"),
        (None, 1, "corrigendum"),
    ]
    assert {link.attempt for link in links} == {"2027-05"}


# ------------------------------------------------------------------- amendments


def test_amendments_final() -> None:
    result = parse("amend_final")
    assert result.follow == []
    links = by_url(result)
    assert len(links) == 3
    # The slug says May 2026; the row says November 2026.
    judicial = links[f"{CDN}/90669bos-aps4077-ju-may2026.pdf"]
    assert (judicial.category, judicial.paper, judicial.attempt, judicial.role) == (
        "judicial_update",
        4,
        "2026-11",
        "reference",
    )
    assert judicial.upload_id == 90669
    statutory = links[f"{CDN}/86345bos-aps947-statutory-fnl-sep2025.pdf"]
    assert (statutory.category, statutory.paper, statutory.attempt) == (
        "statutory_update",
        4,
        "2025-09",
    )
    gst = links[f"{CDN}/90104bos-aps3735.pdf"]
    assert (gst.category, gst.paper, gst.attempt) == ("statutory_update", 5, "2026-11")


# ---------------------------------------------------------------- announcements


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("BOS Study Material Applicable for Foundation, Intermediate and Final Course, "
         "May 2027 Exam", True),
        ("Mock Test Papers Series - I & Series II for CA. Final students appearing in "
         "November 2026 Examinations. - (10-08-2026)", True),
        ("BoS Study Material Applicable for Final Course, November 2026 Examination", True),
        ("Applicability of Standards/Guidance Notes/Legislative Amendments etc. for Final "
         "May, 2025 Examination - (12-03-2025)", True),
        ("Final Paper 6: Integrated Business Solutions MCQ Weightage and Duration of "
         "Examination - (14-01-2024)", True),
        ("Mock Test Papers Series - II for CA Final & Intermediate May 2024 Examinations", True),
        # Foundation / Intermediate only
        ("BOS Study Material Applicable for Foundation and Intermediate Course, January 2027 "
         "Exam", False),
        ("Mock Test Papers Series - I & Series II for students appearing in CA Intermediate for "
         "January 2027 Examinations. - (14-10-2026)", False),
        # Final, but not a notice
        ("Commencement of Live Virtual Classes for the students of CA. Final Course appearing "
         "in May 2027 and November 2027 Examinations. - (09-06-2026)", False),
        ("Success at CA. Exam - Series I starting from 6th October 2026 for CA. Final students "
         "appearing in November 2026 Examinations - (10-08-2026)", False),
        ("Results of the Chartered Accountants Final Examination (Old Course & New Course) and "
         "Foundation Examination held in December 2021 declared", False),
        ("Register Now: Induction Programme for CA Foundation Students – 23rd November 2026",
         False),
        ("Expression of Interest for empanelment of reviewers /subject experts at the "
         "Foundation, Intermediate and Final levels of the CA course for development / review "
         "of Study Material - (22-07-2025)", False),
        ("Grand Finale of the CA Students National Talent Search, 2023-24", False),
        # Final, but before the current scheme
        ("Mock Test Papers Series - I for CA Final & Intermediate November 2023 Examinations",
         False),
        ("Applicable Study Material for May/ June 2023 Exams Foundation, Intermediate and Final "
         "Course - (23-12-2022)", False),
    ],
)  # fmt: skip
def test_final_notice_title_filter(title: str, expected: bool) -> None:
    assert is_final_notice(title) is expected


def test_announcement_list_follows_final_notices() -> None:
    result = parse("bos_ann")
    assert result.links == []
    ids = [int(url.rsplit("=", 1)[1]) for url in result.follow]
    assert ids == [614, 602, 592, 579, 571, 569, 533, 522, 512, 509, 462, 444, 387, 367,
                   319, 315, 314, 311, 307]  # fmt: skip
    assert all(parser_for(url, ROUTES) is not None for url in result.follow)


def test_announcement_details() -> None:
    (sm,) = parse("ann614").links
    assert sm == DiscoveredLink(
        url=f"{BOS}/assets/BOS_StudyMaterial_applicable_for_May2027_Examination_11226.pdf",
        category="applicability_notice",
        title="BOS Study Material Applicable for Foundation, Intermediate and Final Course, "
        "May 2027 Exam",
        context=("BoS Announcements",),
        attempt="2027-05",
        role="notice",
        upload_id=None,
    )
    (mtp,) = parse("ann602").links
    assert (mtp.url, mtp.attempt, mtp.upload_id, mtp.role) == (
        f"{CDN}/93707bos-aps6055-mtp-nov2026.pdf",
        "2026-11",
        93707,
        "notice",
    )
    (pronouncements,) = parse("ann576").links
    assert pronouncements.attempt == "2026-05"
    assert pronouncements.url.endswith("/assets/List_of_Pronouncement_May2026_Exam.pdf")


def test_announcement_detail_direct_links_and_first_attempt() -> None:
    page = f"{BOS}/announcement_details.php?id=999"
    html = """<html><body><div class="blog-details-content">
    <h2>Applicable BOS Publication for Final Course November 2024 and May 2025 Examination</h2>
    <iframe src="https://resource.cdn.icai.org/5a.pdf"></iframe>
    <a href="https://resource.cdn.icai.org/5a.pdf">same file</a>
    <a href="https://resource.cdn.icai.org/6b annex.pdf">Annexure</a>
    <a href="https://www.icai.org/post/x">not a file</a>
    <!-- <a href="https://resource.cdn.icai.org/7c.pdf">old</a> -->
    </div></body></html>"""
    found = parser_for(page, ROUTES)
    assert found is not None
    links = found.parser(page, html).links
    assert [link.url for link in links] == [f"{CDN}/5a.pdf", f"{CDN}/6b%20annex.pdf"]
    assert {link.attempt for link in links} == {"2024-11"}  # first attempt named


def test_mock_test_page_keeps_final_announcement_only() -> None:
    result = parse("mtp")
    assert result.follow == []
    (link,) = result.links
    assert link.url == f"{CDN}/86545bos-aps1122-announcement-mtp-final.pdf"
    assert (link.category, link.role, link.attempt) == ("applicability_notice", "notice", "2025-09")
    # Commented-out rows (announcement ids 208, 377, 378, 411) are not seen.
    assert all("announcement_details" not in url for url in result.follow)


# -------------------------------------------------- model tests and weightages


def test_model_test_papers_final() -> None:
    result = parse("modeltp_final")
    assert [(link.group_no, link.paper, link.role, link.category) for link in result.links] == [
        (1, None, "combined", "model_test_paper"),
        (2, None, "combined", "model_test_paper"),
    ]
    assert result.links[0].url == f"{CDN}/84556bos68130-final-gp1.pdf"
    assert result.links[0].upload_id == 84556


def test_sectionwise_final_and_course_neutral_rows_only() -> None:
    result = parse("sectionwise")
    assert [(link.title, link.url) for link in result.links] == [
        ("Final", f"{CDN}/76831bos61899-final.pdf"),
        ("Skill wise weightage", f"{CDN}/84798skill-wise-weightage.pdf"),
    ]
    assert {link.category for link in result.links} == {"section_weightage"}
    urls = {link.url for link in result.links}
    # Commented rows and other courses are absent.
    assert f"{CDN}/49201bos32949.pdf" not in urls
    assert f"{CDN}/76829bos61899-foundation.pdf" not in urls
    assert result.follow == []


def test_saved_mtp_details_page() -> None:
    _, html = load_fixture("mtp_details")
    # A saved page's own URL is file://; files still resolve against boslive.
    result = parse_saved_mtp("file:///inbox/pages/ICAI%20BoS%20-%20Sep%201.html", html)
    links = by_url(result)
    assert len(links) == 14 and result.follow == []
    assert {(link.attempt, link.part, link.category) for link in links.values()} == {
        ("2025-09", "S1", "mtp")
    }
    roles = {(link.paper, link.role) for link in links.values()}
    assert roles == {(paper, role) for paper in range(1, 7) for role in ("question", "answer")} | {
        (4, "corrigendum"),
        (5, "corrigendum"),
    }
    first = links[f"{BOS}/mock_test_paper/MTP_53_42_QUESTIONS_1752990531.pdf"]
    assert (first.paper, first.role) == (1, "question")
    assert first.title.endswith("Paper-1: Financial Reporting — question")
    assert f"{BOS}/mock_test_paper/MTP_53_46_CORRIGENDUM_1755664854.pdf" in links


@pytest.mark.parametrize(
    ("heading", "part", "attempt"),
    [
        ("Mock Test Papers Series â€“ II for students appearing in CA Final for May 2026 Exams",
         "S2", "2026-05"),
        ("Mock Test Papers Series- I for students appearing in CA Final for November 2026",
         "S1", "2026-11"),
    ],
)  # fmt: skip
def test_saved_mtp_heading_variants(heading: str, part: str, attempt: str) -> None:
    html = (
        f"<div class='inner-title'><h3>{heading}</h3></div><table><thead><tr>"
        "<th>Mock Test Date</th><th>Paper Name</th><th>Question</th><th>Answer</th></tr></thead>"
        "<tbody><tr><td>1-Apr-2026</td><td>Paper-2: Advanced Financial Management</td>"
        "<td><a href='mock_test_paper/MTP_66_1_QUESTIONS_1.pdf'>Questions</a></td>"
        "<td><input type='hidden' name='answer_link' value='MTP_66_1_ANSWERS_2.pdf'/></td>"
        "</tr></tbody></table>"
    )
    links = parse_saved_mtp("file:///saved.html", html).links
    assert [(link.paper, link.part, link.attempt, link.role) for link in links] == [
        (2, part, attempt, "answer"),
        (2, part, attempt, "question"),
    ]


def test_saved_mtp_rejects_other_pages() -> None:
    _, listing = load_fixture("mtp")  # the general MTP announcement page, no series
    for html in ("<html></html>", listing):
        with pytest.raises(NotImplementedError, match="mtp-access"):
            parse_saved_mtp("file:///saved.html", html)


def test_rtp_addendum_attaches_to_the_paper_above() -> None:
    links = parse("rtp_may2025").links
    (addendum,) = [link for link in links if "Addendum" in link.url]
    assert (addendum.paper, addendum.group_no, addendum.role) == (5, None, "corrigendum")
    assert addendum.attempt == "2025-05"
    assert len(links) == 9
