"""RTP extractor on synthetic pages (made-up text that mimics the layouts; no ICAI text)."""

from castudy.extract.checks import numbering_check
from castudy.extract.families.rtp import extract_rtp
from castudy.extract.models import ExtractedItem, ExtractionResult, ExtractionUnit
from castudy.extract.pages import PageText, mark_furniture
from castudy.testing.pages import docref, page


def _page(page_no: int, text: str) -> PageText:
    """Lines starting with "**" are bold (headings), as in the real files."""
    raw = text.strip("\n").split("\n")
    bold = frozenset(i for i, line in enumerate(raw) if line.lstrip().startswith("**"))
    return page(page_no, "\n".join(line.replace("**", "", 1) for line in raw), bold=bold)


def _run(*texts: str, paper: int = 4) -> ExtractionResult:
    pages = mark_furniture([_page(i, t) for i, t in enumerate(texts, start=1)])
    unit = ExtractionUnit(
        key="rtp/1", family="rtp", primary=docref(paper=paper, page_count=len(texts))
    )
    return extract_rtp(unit, {"primary": pages})


def _paths(result: ExtractionResult) -> list[str]:
    return ["/".join(path) for path, _ in result.walk()]


def _get(result: ExtractionResult, path: str) -> ExtractedItem:
    return dict(("/".join(p), i) for p, i in result.walk())[path]


OPTIONS = """
      (A) first option text here
      (B) second option text here
      (C) third option that wraps
            onto a second line
      (D) fourth option text here
"""

CASE_PAPER = (
    """
Applicability note for the examination in some words.
**QUESTIONS
**Case Scenario I
Zeta Ltd. runs a widget plant and reports the following facts for the year.
(i) Widget sales of 40 units during the year.
(ii) Expenses of 12 units booked in the accounts.
**Based on the facts above, choose the most appropriate answer to MCQs 1 to 2.
1.   What is the total amount of widget sales for the year?"""
    + OPTIONS
    + """
2.   What is the amount of expenses for the year in question?"""
    + OPTIONS
    + """
3.   Omega Ltd. holds stock as inventory; which treatment applies to it?"""
    + OPTIONS
    + """
4.   Explain the treatment of the following items for Omega Ltd.:
      (a) Sale of land held as investment by the company.
      (b) Rent received from a sub-let office building.
5.   Discuss the provisions about deduction of tax on interest paid.
""",
    """
**SUGGESTED ANSWERS
**MCQ No.   Most Appropriate Answer
**1.   (C) third option that wraps
**2.   (A) first option text here
**3.   (D) fourth option text here
**4.   (a) The sale of land gives a capital gain taxable as such.
      (b) Rent from sub-letting is income from other sources.
5.   Tax is deductible on interest paid to residents at the rates in force.
""",
)


def test_case_scenario_mcqs_standalone_mcq_and_parts() -> None:
    result = _run(*CASE_PAPER)
    assert result.outcome is None and not result.marks_required
    assert _paths(result) == [
        "CS I",
        "CS I/MCQ 1",
        "CS I/MCQ 2",
        "MCQ 3",
        "Q4",
        "Q4/(a)",
        "Q4/(b)",
        "Q5",
    ]
    cs = _get(result, "CS I")
    assert cs.kind == "case_scenario" and cs.question_text.startswith("Zeta Ltd.")
    assert cs.question_text.endswith("MCQs 1 to 2.")
    mcq = _get(result, "CS I/MCQ 1")
    assert mcq.kind == "mcq" and mcq.mcq_key == "C"
    assert mcq.question_text == "What is the total amount of widget sales for the year?"
    assert mcq.mcq_options == (
        "first option text here",
        "second option text here",
        "third option that wraps onto a second line",
        "fourth option text here",
    )
    assert mcq.answer_text == "(C) third option that wraps"
    assert mcq.answer is not None and mcq.answer.start == 2
    assert _get(result, "MCQ 3").mcq_key == "D"
    q4 = _get(result, "Q4")
    assert q4.answer_text is None and "(b) Rent received" in q4.question_text
    rent = "Rent from sub-letting is income from other sources."
    assert _get(result, "Q4/(b)").answer_text == rent
    assert (_get(result, "Q5").answer_text or "").startswith("Tax is deductible")
    assert numbering_check(result).ok


def test_two_column_key_table_and_or_alternative() -> None:
    result = _run(
        """
**QUESTIONS
1.   Which of these widgets is the most suitable for the plant?"""
        + OPTIONS
        + """
2.   Which of these gadgets is the most suitable for the plant?"""
        + OPTIONS
        + """
3.   Explain the role of a widget officer in the post-gadget era.
**OR
      Explain the term gadget risk and its forms in some detail.
""",
        """
**SUGGESTED ANSWERS
**1.   (B)   2.   (D)
3.   A widget officer now advises on widgets and on gadgets.
**OR
      Gadget risk is the risk that gadgets fail when needed.
""",
    )
    assert _paths(result) == ["MCQ 1", "MCQ 2", "Q3", "Q3 alt"]
    assert [_get(result, n).mcq_key for n in ("MCQ 1", "MCQ 2")] == ["B", "D"]
    keyed = _get(result, "MCQ 1")  # linked to the key table's page, with no answer text
    assert keyed.answer is not None and keyed.answer.start == 2 and keyed.answer_text is None
    alt = _get(result, "Q3 alt")
    assert alt.or_group == "Q3" and _get(result, "Q3").or_group == "Q3"
    assert alt.answer_text == "Gadget risk is the risk that gadgets fail when needed."
    assert numbering_check(result).ok


def test_paper6_case_studies_number_per_case() -> None:
    result = _run(
        """
**QUESTIONS
**Case Study 1
Kappa Airlines flies widgets between three cities and has some trouble.
**Multiple Choice Questions
1.1 Which strategy should Kappa Airlines follow for its widgets?"""
        + OPTIONS
        + """
**Descriptive Questions
1.2 ANALYSE the operations of Kappa Airlines using a framework.
**Case Study 2
Lambda Pharma makes gadgets and plans to buy a smaller rival firm.
**Multiple Choice Questions
2.1 What is the relationship between Lambda Pharma and the rival?"""
        + OPTIONS
        + """
**Descriptive Questions
2.2 EVALUATE the proposal to buy the rival with reasons.
""",
        """
**SUGGESTED ANSWERS
**1.1 The correct answer is (b): second option text here
**Reason: the second option fits the facts of the case.
1.2 The operations show a mismatch between strategy and structure.
**2.1 The correct Option is (A) - first option text here
2.2 The proposal adds value because the rival has patents.
""",
        paper=6,
    )
    assert _paths(result) == [
        "CS 1",
        "CS 1/MCQ 1",
        "CS 1/Q2",
        "CS 2",
        "CS 2/MCQ 1",
        "CS 2/Q2",
    ]
    assert _get(result, "CS 1/MCQ 1").mcq_key == "B"
    assert "Reason:" in (_get(result, "CS 1/MCQ 1").answer_text or "")
    assert _get(result, "CS 2/MCQ 1").mcq_key == "A"
    assert _get(result, "CS 2/Q2").answer_text == (
        "The proposal adds value because the rival has patents."
    )


def test_paper2_mcq_set_inside_a_question() -> None:
    mcq_options = """
            (a) netting one way
            (b) netting two ways
            (c) netting many ways
            (d) netting no way
"""
    result = _run(
        """
**QUESTIONS
1.   A parent company has four subsidiaries that pay each other often.
      From the information given, choose the correct answer:
      I.   Before netting it is necessary to apply what first?"""
        + mcq_options
        + """
      II.   Through netting the transfers reduce to which amount?"""
        + mcq_options
        + """
2.   Explain the term widget risk and its various forms in short.
""",
        """
**SUGGESTED ANSWERS
**Question No.   Answer
**1.   I   (b)
**      II   (d)
2.   Widget risk is the risk of widgets in various forms.
""",
        paper=2,
    )
    assert _paths(result) == ["Q1", "Q1/(i)", "Q1/(ii)", "Q2"]
    q1 = _get(result, "Q1")
    assert q1.kind == "case_scenario" and q1.question_text.startswith("A parent company")
    assert [(c.kind, c.mcq_key) for c in q1.children] == [("mcq", "B"), ("mcq", "D")]
    assert q1.children[0].question_text == "Before netting it is necessary to apply what first?"


def test_numbered_list_in_facts_is_not_taken_for_questions() -> None:
    result = _run(
        """
**QUESTIONS
**Case scenario - I
Theta Ltd. made the following supplies during the month of the year:
1.   Supplied widgets worth some amount to a customer abroad.
2.   Supplied gadgets worth some amount to a customer at home.
**Based on the facts above, choose the correct answer to Q. Nos 1 to 2 below:
1.   What is the value of zero-rated supplies of widgets for the month?"""
        + OPTIONS
        + """
2.   What is the value of exempt supplies of gadgets for the month?"""
        + OPTIONS,
        """
**SUGGESTED ANSWERS
1.   (A) first option text here
2.   (B) second option text here
""",
        paper=5,
    )
    assert _paths(result) == ["CS I", "CS I/MCQ 1", "CS I/MCQ 2"]
    facts = _get(result, "CS I").question_text
    assert "1.   Supplied widgets" in facts and "2.   Supplied gadgets" in facts
    assert [c.mcq_key for c in _get(result, "CS I").children] == ["A", "B"]


def test_answer_printed_twice_under_one_number_is_renumbered_with_a_warning() -> None:
    result = _run(
        """
**QUESTIONS
1.   Explain the first widget rule that applies to the company here.
2.   Explain the second widget rule that applies to the company here.
3.   Explain the third widget rule that applies to the company here.
4.   Explain the fourth widget rule that applies to the company here.
""",
        """
**SUGGESTED ANSWERS
**1.   The first rule says widgets are counted.
**1.   The second rule says gadgets are counted.
**2.   The third rule says both are counted.
**4.   The fourth rule says none are counted.
""",
    )
    answers = {n: _get(result, n).answer_text for n in ("Q1", "Q2", "Q3", "Q4")}
    assert answers == {
        "Q1": "The first rule says widgets are counted.",
        "Q2": "The second rule says gadgets are counted.",
        "Q3": "The third rule says both are counted.",
        "Q4": "The fourth rule says none are counted.",
    }
    assert _get(result, "Q2").warnings == ("answer printed under number 1",)
    assert _get(result, "Q4").warnings == ()


def test_missing_sections_fail_visibly() -> None:
    result = _run("Some text without the expected headings at all.\n")
    assert result.outcome == "failed" and "QUESTIONS" in (result.note or "")
