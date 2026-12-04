"""Booklet, IBS digest and model test paper extractors on synthetic (made-up) layouts."""

from castudy.extract.checks import numbering_check
from castudy.extract.families.booklet import booklet, ibs, model_test_paper
from castudy.extract.models import ExtractionUnit
from castudy.testing.pages import docref, pages

CONTENTS = """
CONTENTS
CASE SCENARIO 1 ..................................................... 1
CASE SCENARIO 2 ..................................................... 4
"""

CASE_1 = """
CASE SCENARIO 1
Mr. Gopal runs three bakeries in Pune and sells cakes worth 10 lakh a year.
Notes:
1.   The bakeries are owned jointly with his sister.
From the information given above, choose the most appropriate answer:
MULTIPLE CHOICE QUESTIONS
1   Which bakery earns the highest margin on cakes sold?
      (a)   The first bakery
      (b)   The second bakery
      (c)   The third bakery
      (d)   None of them
2.   What is the total turnover of the three bakeries
      together for the year?
      (a)   5 lakh
      (b)   10 lakh
      (c)   15 lakh
      (d)   20 lakh
"""

ANSWERS_1 = """
ANSWERS TO MULTIPLE CHOICE QUESTIONS
1.   Option (c) The third bakery
      Reason
      The third bakery has the lowest flour cost.
2.   Option (b) 10 lakh
      Reason
      Turnover is given in the facts.
"""

CASE_2 = """
CASE SCENARIOS 2
Ms. Rani imports tea from Assam and sells it in Delhi through two shops.
      (i)   The first shop is rented
      1 year at a fixed rent agreed with the landlord.
      Answer the below questions based on the information given above:
1.   What is the treatment of the rent paid for the first shop?
      (a)   Capital expense
      (b)   Revenue expense
      (c)   Deferred expense
      (d)   Not an expense
2.   Which shop pays the higher rent for the year?
      (a)   First shop
      (b)   Second shop
      (c)   Equal rent
      (d)   No rent
ANSWERS TO MULTIPLE CHOICE QUESTIONS
1.   Option (b): Revenue expense
2.   Option (a): First shop
      Reasoning for 1 & 2:
      Rent is a revenue expense and the first shop is larger.
"""


def _unit(family: str, page_count: int) -> ExtractionUnit:
    doc = docref(1, category="case_scenario", page_count=page_count)
    return ExtractionUnit(key="x/1", family=family, primary=doc)  # type: ignore[arg-type]


def test_booklet_case_scenarios_with_mcq_children() -> None:
    texts = (CONTENTS, CASE_1, ANSWERS_1, CASE_2)
    result = booklet(_unit("booklet", len(texts)), {"primary": pages(*texts)})
    assert [item.number for item in result.items] == ["CS 1", "CS 2"]  # contents skipped
    cs1, cs2 = result.items
    assert cs1.kind == "case_scenario" and cs1.question.start == 2
    assert cs1.question_text.startswith("Mr. Gopal") and "1.   The bakeries" in cs1.question_text
    assert "MULTIPLE CHOICE" not in cs1.question_text
    first, second = cs1.children
    assert first.number == "MCQ 1" and first.kind == "mcq"
    assert first.question_text == "Which bakery earns the highest margin on cakes sold?"
    assert first.mcq_options == (
        "The first bakery",
        "The second bakery",
        "The third bakery",
        "None of them",
    )
    assert first.mcq_key == "C"
    assert first.answer is not None and first.answer.start == 3
    assert first.answer_text is not None and first.answer_text.startswith("Option (c)")
    assert "flour cost" in first.answer_text
    assert second.question_text.endswith("together for the year?")
    assert second.mcq_key == "B" and "Turnover" in (second.answer_text or "")
    assert result.marks_required is False and result.max_marks is None
    assert not result.orphan_answers and not result.checks


def test_booklet_without_mcq_heading_and_shared_reasoning() -> None:
    result = booklet(_unit("booklet", 1), {"primary": pages(CASE_2)})
    (case,) = result.items
    assert "1 year at a fixed rent" in case.question_text  # a wrapped line, not MCQ 1
    first, second = case.children
    assert first.question_text.startswith("What is the treatment")
    assert (first.mcq_key, second.mcq_key) == ("B", "A")
    for child in (first, second):
        assert "Rent is a revenue expense" in (child.answer_text or "")
    assert "Rent is a revenue" not in (first.answer_text or "").split("Reasoning")[0]


def test_booklet_answers_collected_at_the_end() -> None:
    case = """
CASE SCENARIO 1
A fund holds four listed shares worth 420 lakh at the close of the year.
MULTIPLE CHOICE QUESTIONS
1.   The net asset value of the fund is ....................
      (a)   400 lakh
      (b)   410 lakh
      (c)   415 lakh
      (d)   420 lakh
"""
    answers = """
ANSWERS TO CASE SCENARIO 1
Question Answer
No.
      1.   (c) 420 lakh - 5 lakh = 415 lakh
"""
    result = booklet(_unit("booklet", 2), {"primary": pages(case, answers)})
    (mcq,) = result.items[0].children
    assert mcq.mcq_key == "C"
    assert mcq.answer is not None and mcq.answer.start == 2
    assert mcq.answer_text == "(c) 420 lakh - 5 lakh = 415 lakh"


def test_booklet_mcq_numbering_restarts_per_case() -> None:
    """MCQ numbers restart per case scenario; the shared check accepts per-parent sequences."""
    result = booklet(_unit("booklet", 3), {"primary": pages(CASE_1, ANSWERS_1, CASE_2)})
    assert [c.number for item in result.items for c in item.children] == [
        "MCQ 1",
        "MCQ 2",
        "MCQ 1",
        "MCQ 2",
    ]
    assert numbering_check(result).ok


IBS = """
CASE STUDY 1
Caber runs an online cab service in many cities and plans to add luxury rides soon.
I.   Multiple Choice Questions
1.   Which classification best describes Caber's growth stage?
      (a)   Startup
      (b)   Scale-up
      (c)   Unicorn
      (d)   Incumbent
II.   Descriptive Questions
2.   DRAW a business model canvas for Caber.
3.   (i)   Comment on the depreciation claim on leased cars.
      (ii)   Advise Caber on the GST payable on rides.
"""

IBS_ANSWERS = """
ANSWERS TO THE CASE STUDY 1
I.   Answers to the Multiple Choice Questions
1.   (i)   Unicorn
      Reason: its valuation exceeds one billion dollars.
II.   Answers to the Descriptive Questions
2.
      Key partners   Key activities   Value proposition
3.   (i)   Depreciation is allowed to the owner of the cars.
      (ii)   GST is paid by the operator on rides it arranges.
"""


def test_ibs_case_study_with_mcqs_and_descriptive_questions() -> None:
    result = ibs(_unit("ibs", 2), {"primary": pages(IBS, IBS_ANSWERS)})
    (case,) = result.items
    assert case.number == "CS 1" and case.question_text.startswith("Caber runs")
    mcq, canvas, parts = case.children
    assert (mcq.number, canvas.number, parts.number) == ("MCQ 1", "Q2", "Q3")
    assert mcq.mcq_key == "C"  # misprinted "(i)", matched by the option text
    assert any("matched by the option text" in w for w in mcq.warnings)
    assert canvas.kind == "question" and canvas.question_text.startswith("DRAW")
    assert canvas.answer_text is not None and "Key partners" in canvas.answer_text
    assert parts.question_text.startswith("(i)") and "(ii)" in parts.question_text
    assert parts.answer is not None and parts.answer.start == 2
    assert not result.orphan_answers


def test_ibs_misnumbered_answers_are_not_paired() -> None:
    answers = IBS_ANSWERS.replace("2.\n", "4.\n").replace("3.   (i)   Dep", "5.   (i)   Dep")
    result = ibs(_unit("ibs", 2), {"primary": pages(IBS, answers)})
    questions = [c for c in result.items[0].children if c.kind == "question"]
    assert all(q.answer_text is None for q in questions)
    assert result.orphan_answers == ("CS 1/Q4", "CS 1/Q5")


def test_model_test_paper_compilation_needs_a_contract_change() -> None:
    # Each page differs, as real ones do (identical page tops would count as furniture).
    paper = """
MODEL TEST PAPER {n}
PAPER – {p}: {title}
{text}
"""
    texts = (
        paper.format(n=1, p=1, title="FINANCIAL REPORTING", text="Time Allowed – 3 Hours"),
        paper.format(n=2, p=1, title="FINANCIAL REPORTING", text="Part I has case MCQs."),
        "ANSWERS",
        "ANSWERS OF MODEL TEST PAPER 1\nPAPER 1: FINANCIAL REPORTING\n1.   Option (b) : 38%",
    )
    result = model_test_paper(_unit("model_test_paper", 4), {"primary": pages(*texts)})
    assert result.outcome == "attention" and not result.items
    assert result.note is not None
    assert "2 model test papers with 1 answer sections" in result.note
    assert "P1 MTP1 p1, P1 MTP2 p2" in result.note
