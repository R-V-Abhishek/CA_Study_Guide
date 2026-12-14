"""Examiners' comments parser on synthetic pages (made-up wording; no ICAI text)."""

from castudy.extract.families.examiner import parse_comment_file, topic_phrase

TITLE = "EXAMINERS’ COMMENTS ON THE PERFORMANCE OF EXAMINEES"

GROUP_ONE = [
    (
        1,
        f"""{TITLE}
PAPER – 1 : WIDGET REPORTING
Specific Comments
Question 1. Candidates did well on the widget consolidation but mislaid
the closing balance. Several skipped the schedule layout.
Question 2.(a) The question is on Ind AS 99 ‘Widgets’. Many candidates mixed
up the two-
part treatment and lost marks.
(b) This question was based on Ind AS 7 ‘Cash Flows’. Few candidates erred.
Question 3.(a) Candidates were not clear about the point and wrote (b) of the
answer first.
(b) Answers on the second part were short.
(c) Either This question is based on widget hedging. Answers varied.
12
""",
    ),
    (
        2,
        """SUGGESTED ANSWER   EXAMINERS’ COMMENTS
(c) Or This question is based on the widget roadmap. Answers varied.
PAPER − 2: FAKE FINANCE
Specific Comments
Question 1.(a) In this question on Option Pricing, candidates did well.
SUGGESTED ANSWER FINAL EXAMINATION: MAY 2099
(b) Candidates misread the requirement.
PAPER – 3 : FAKE AUDIT AND
ASSURANCE
General
The paper was fairly handled overall.
Specific Comments
Question 1.(a) Quality Review Basics: Candidates described SA 220 loosely.
Question 4(b) Candidates ignored section 143(3) in their reports.
7
""",
    ),
]


def test_group_one_keys_papers_and_pages() -> None:
    parsed = parse_comment_file(GROUP_ONE, (1, 2, 3))
    assert parsed.papers_found == [1, 2, 3] and parsed.notes == []
    keys = [(c.paper, c.number) for c in parsed.comments]
    assert keys == [
        (1, "Q1"),
        (1, "Q2(a)"),
        (1, "Q2(b)"),
        (1, "Q3(a)"),
        (1, "Q3(b)"),
        (1, "Q3(c)"),
        (1, "Q3(c) alt"),
        (2, "Q1(a)"),
        (2, "Q1(b)"),
        (3, None),
        (3, "Q1(a)"),
        (3, "Q4(b)"),
    ]
    by = {(c.paper, c.number): c for c in parsed.comments}
    assert by[(1, "Q3(c)")].page_start == 1 and by[(1, "Q3(c)")].page_end == 1
    assert by[(1, "Q3(c) alt")].page_start == 2
    assert by[(3, None)].text == "The paper was fairly handled overall."


def test_noise_is_removed_and_lines_are_joined() -> None:
    parsed = parse_comment_file(GROUP_ONE, (1, 2, 3))
    by = {(c.paper, c.number): c for c in parsed.comments}
    assert "two-part treatment" in by[(1, "Q2(a)")].text
    assert "SUGGESTED" not in by[(2, "Q1(a)")].text and "FINAL EXAMINATION" not in str(
        [c.text for c in parsed.comments]
    )
    assert not by[(1, "Q3(c)")].text.endswith("12")  # the page number
    # an inline "(b)" at a line start that is not the next part stays in the text
    assert "wrote (b) of the answer first" in by[(1, "Q3(a)")].text


def test_topic_phrases() -> None:
    parsed = parse_comment_file(GROUP_ONE, (1, 2, 3))
    topics = {(c.paper, c.number): c.topic_phrase for c in parsed.comments}
    assert topics[(1, "Q2(a)")] == "Ind AS 99"
    assert topics[(1, "Q2(b)")] == "Ind AS 7"
    assert topics[(1, "Q3(c)")] == "widget hedging"
    assert topics[(2, "Q1(a)")] == "Option Pricing"
    assert topics[(3, "Q1(a)")] == "SA 220"
    assert topics[(3, "Q4(b)")] == "section 143(3)"
    assert topics[(1, "Q1")] is None


def test_topic_phrase_shapes() -> None:
    assert topic_phrase("Quality Control: many erred.") == "Quality Control"
    assert topic_phrase("Dealing with SA-550 needs care") == "SA 550"
    assert topic_phrase("Under Section 80C(2) the claim fails") == "section 80C(2)"
    assert topic_phrase("Candidates did their best.") is None


GROUP_TWO = [
    (1, "CONTENTS\nEXAMINERS’ COMMENTS ON THE PERFORMANCE OF EXAMINEES ........ 3\n"),
    (
        2,
        f"""{TITLE}
PAPER – 4 : FAKE TAX
Specific Comments
Question 2.(a)(i) Candidates mislaid the first limb.
(ii) The second limb was worse.
(b) Few knew the due date.
Question 3.(c) Question 3 was left unanswered by many.
Question 4(a)(ii) Missing space after the number.
PAPER – 5 : FAKE INDIRECT
Specific Comments
Question 1. In this question the following slips were seen:
(a) Wrong rate used.
(b) No cross-check made.
Question-wise Performance in the Descriptive Questions
PAPER – 6 : FAKE BUSINESS
General
Case work was average.
Specific Comments
Question 1.6   Candidates handled the first case well, the sum (i) was easy.
(iii) of the working was the weak point.
Question 1.7   Performance was good.
Question 5.6(i) A part of the case.
(ii) Another part of the case.
""",
    ),
]


def test_group_two_levels_and_other_content() -> None:
    parsed = parse_comment_file(GROUP_TWO, (4, 5, 6))
    assert parsed.first_page == 2 and parsed.ignored_pages == 1
    keys = [(c.paper, c.number) for c in parsed.comments]
    assert keys == [
        (4, "Q2(a)(i)"),
        (4, "Q2(a)(ii)"),
        (4, "Q2(b)"),
        (4, "Q3(c)"),
        (4, "Q4(a)(ii)"),
        (5, "Q1"),
        (5, "Q1(a)"),
        (5, "Q1(b)"),
        (6, None),
        (6, "Q1.6"),
        (6, "Q1.7"),
        (6, "Q5.6(i)"),
        (6, "Q5.6(ii)"),
    ]
    by = {(c.paper, c.number): c for c in parsed.comments}
    assert "(iii) of the working" in by[(6, "Q1.6")].text  # paper 6 lists are not parts
    assert "Question 3 was left unanswered" in by[(4, "Q3(c)")].text


def test_missing_header_is_noted() -> None:
    pages = [(1, f"{TITLE}\nPAPER – 1 : X\nSpecific Comments\nQuestion 1. Fine work was seen.\n")]
    parsed = parse_comment_file(pages, (1, 2, 3))
    assert parsed.papers_found == [1]
    assert parsed.notes == ["paper 2: no header found", "paper 3: no header found"]


def test_no_title_parses_everything_with_a_note() -> None:
    pages = [(1, "PAPER – 1 : X\nSpecific Comments\nQuestion 1. Fine work was seen.\n")]
    parsed = parse_comment_file(pages, (1,))
    assert len(parsed.comments) == 1 and parsed.notes == [
        "no comments title page: parsed the whole file"
    ]
