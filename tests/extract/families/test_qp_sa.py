"""qp_sa extractor on synthetic SA/QP pages (made-up text mimicking the ICAI layout)."""

from decimal import Decimal

from castudy.extract.checks import attemptable_total, numbering_check
from castudy.extract.families.qp_sa import extract
from castudy.extract.models import ChoiceGroup, ExtractedItem, ExtractionResult, ExtractionUnit
from castudy.extract.pages import PageText
from castudy.testing.pages import docref, page

PART_ONE = """\
PART - I Multiple Choice Questions
Integrated Case Study - I
Ravi runs a small bakery and buys flour worth seventy lakh rupees in the year
from a single miller in the same town under a written contract.
From the facts given above, choose the most appropriate answer (MCQs No 1 to 2):
1. Which statement about the bakery purchase is correct for the year?
    (A) Tax is to be deducted on the whole amount paid
    (B) Tax is to be deducted on the excess over fifty lakh
    (C) Tax is to be collected by the miller
    (D) Neither deduction nor collection applies   (2 Marks)
2. What amount of tax should the bakery deduct on the purchases?
    (A) Twenty thousand
    (B) Two thousand
    (C) Nil
    (D) Seventy thousand   (2 Marks)
3. A standalone question about the filing date of an updated return is:
    A. Within one year
    B. Within two years
    C. Within four years
    D. Within six years   (2 Marks)
Answer Key
MCQ No.   Correct Option
1.   (B)
2.   (A)
3 No correct option
"""

PART_TWO = """\
PART - II Descriptive Questions
Question No.1 is compulsory.
Answer any one question out of the remaining two questions.
Question 1
A company reports the following items for the year under review:
(a) Professional fees paid in cash for an earlier year.
(b) Interest payable to a finance company after the due date.
Compute the total income of the company for the year.   (10 Marks)
Answer
Computation of total income of the company for the year.
Question 2
(a) Explain the rules for advance tax payment by a resident person.   (6 Marks)
(b) EITHER
    Explain the conditions for the exemption of agricultural income.
                    OR
    Explain the rules for set off of business losses in later years.   (4 Marks)
Answer
(a) Advance tax is payable in four instalments during the year.
(b) Either
    Agricultural income is exempt when the land is in India.
(b) Or
    Business losses may be carried forward for eight years.
Question 3
(a) (i) Describe the tax on winnings from online games played.   (5 Marks)
    (ii) Describe the tax on gifts received from relatives.   (5 Marks)
(b) State the due date for filing the return of a company.   (4 Marks)
Answer
(a) (i) Winnings are taxed at a flat rate without any deduction.
    (ii) Gifts from relatives are exempt without any limit.
(b) The due date is the thirty-first of October.
"""

COMMENTS = """\
EXAMINERS' COMMENTS ON THE PERFORMANCE OF EXAMINEES
Question 1 Many examinees did not compute the income correctly.
"""

QP = """\
Instructions to candidates on the use of the answer book and the hall.
Ravi runs a small bakery and buys flour worth seventy lakh rupees in the year
Which statement about the bakery purchase is correct for the year
(A) Tax is to be deducted on the whole amount paid
(B) Tax is to be deducted on the excess over fifty lakh
(C) Tax is to be collected by the miller (D) Neither deduction nor collection applies
What amount of tax should the bakery deduct on the purchases
A standalone question about the filing date of an updated return is
A company reports the following items for the year under review
Professional fees paid in cash for an earlier year
Explain the rules for advance tax payment by a resident person
"""


def run(primary: list[PageText], qp: list[PageText] | None = None) -> ExtractionResult:
    unit = ExtractionUnit(
        key="suggested_answer/1",
        family="qp_sa",
        primary=docref(1, category="suggested_answer", role="answer", page_count=len(primary)),
        qp=docref(2, category="question_paper", role=None, page_count=3) if qp else None,
    )
    slots: dict[str, list[PageText]] = {"primary": primary}
    if qp:
        slots["qp"] = qp
    return extract(unit, slots)


def by_path(result: ExtractionResult) -> dict[str, ExtractedItem]:
    return {"/".join(path): item for path, item in result.walk()}


def test_part_one_cases_mcqs_and_key_table() -> None:
    result = run([page(1, PART_ONE), page(2, PART_TWO)])
    items = by_path(result)
    assert [item.number for item in result.items] == ["CS I", "MCQ 3", "Q1", "Q2", "Q3"]
    case = result.items[0]
    assert case.kind == "case_scenario" and case.question_text.startswith("Ravi runs")
    assert [c.number for c in case.children] == ["MCQ 1", "MCQ 2"]
    first = case.children[0]
    assert (
        first.question_text == "Which statement about the bakery purchase is correct for the year?"
    )
    assert first.mcq_options is not None and first.mcq_options[3] == (
        "Neither deduction nor collection applies"
    )
    assert (first.mcq_key, first.marks) == ("B", Decimal(2))
    standalone = items["MCQ 3"]
    assert standalone.mcq_key is None
    assert standalone.mcq_options is not None and standalone.mcq_options[0] == "Within one year"
    assert any("no option" in w for w in standalone.warnings)


def test_part_two_parts_alternatives_and_choices() -> None:
    result = run([page(1, PART_ONE), page(2, PART_TWO)])
    items = by_path(result)
    q1 = items["Q1"]
    assert q1.children == () and q1.marks == Decimal(10)
    assert (q1.answer_text or "").startswith("Computation")
    q2 = result.items[3]
    assert [c.number for c in q2.children] == ["(a)", "(b)", "(b) alt"]
    alt, alt2 = q2.children[1], q2.children[2]
    assert alt.or_group == alt2.or_group == "Q2(b)"
    assert alt.question_text.startswith("Explain the conditions")
    assert alt2.question_text == "Explain the rules for set off of business losses in later years."
    assert (alt.marks, alt2.marks) == (Decimal(4), Decimal(4))
    assert alt.answer_text == "Agricultural income is exempt when the land is in India."
    assert alt2.answer_text == "Business losses may be carried forward for eight years."
    assert (items["Q2/(a)"].answer_text or "").startswith("Advance tax")
    q3a = items["Q3/(a)"]
    assert [c.number for c in q3a.children] == ["(i)", "(ii)"]
    assert items["Q3/(a)/(ii)"].answer_text == (
        "Gifts from relatives are exempt without any limit."
    )
    assert result.choices == (ChoiceGroup(numbers=("Q2", "Q3"), pick=1),)
    assert result.max_marks == Decimal(100)
    assert numbering_check(result).ok
    assert attemptable_total(result) == Decimal(6 + 10 + 14)


def test_examiners_comments_make_no_items() -> None:
    result = run([page(1, PART_ONE), page(2, PART_TWO), page(3, COMMENTS)])
    assert [item.number for item in result.items][-1] == "Q3"
    assert max(item.question.end for _, item in result.walk()) == 2


def test_part_two_only_paper_has_70_marks() -> None:
    result = run([page(1, PART_TWO)])
    assert result.max_marks == Decimal(70)
    assert [item.number for item in result.items] == ["Q1", "Q2", "Q3"]


def test_qp_cross_check_links_pages() -> None:
    qp = [page(1, "General instructions only, nothing else here at all today."), page(2, QP)]
    result = run([page(1, PART_ONE), page(2, PART_TWO)], qp)
    items = by_path(result)
    assert result.items[0].qp is not None and result.items[0].qp.start == 2
    mcq_qp = items["CS I/MCQ 1"].qp
    assert mcq_qp is not None and mcq_qp.start == 2
    q3 = items["Q3"]
    assert q3.qp is None and any("not found on the question paper" in w for w in q3.warnings)


P6 = """\
CASE STUDY - 1
Asha Limited makes tea in two estates and sells packets through dealers in four states.
1.1 What is the duty payable on the imported packing machine?
    (A) One lakh
    (B) Two lakh
    (C) Three lakh
    (D) Four lakh
1.2 Which risk response suits the price exposure of the estates?
    (A) Avoid
    (B) Reduce
    (C) Share
    (D) Accept   (2 x 2 = 4 Marks)
Descriptive Questions
1.3 Advise the company on the valuation of its closing stock of packets.   (6 Marks)
ANSWER TO CASE STUDY 1
1.1 Option (C): Three lakh
1.2 Option (B): Reduce
1.3 The closing stock is valued at cost or net realisable value.
CASE STUDY - 2
Bina Traders imports dates and sells them to retail chains across the country.
2.1 Which of the following is the correct import duty on dates?
    (A) Five percent
    (B) Ten percent
    (C) Fifteen percent
    (D) Twenty percent   (1 x 2 = 2 Marks)
2.2 Compute the landed cost of a container of dates for the trader.   (8 Marks)
ANSWER TO CASE STUDY 2
2.1 Option: No Correct Option
2.2 The landed cost is the sum of value, duty and charges.
The question paper comprises two case study questions. The candidates are required to
answer any one case study questions out of two.
"""


def test_paper_six_case_studies() -> None:
    result = run([page(1, P6)])
    assert [item.number for item in result.items] == ["CS 1", "CS 2"]
    cs1 = result.items[0]
    assert [(c.number, c.kind) for c in cs1.children] == [
        ("MCQ 1", "mcq"),
        ("MCQ 2", "mcq"),
        ("Q3", "question"),
    ]
    assert [c.mcq_key for c in cs1.children[:2]] == ["C", "B"]
    assert [c.marks for c in cs1.children] == [Decimal(2), Decimal(2), Decimal(6)]
    assert cs1.children[2].answer_text == (
        "The closing stock is valued at cost or net realisable value."
    )
    assert result.items[1].children[0].mcq_key is None
    assert result.choices == (ChoiceGroup(numbers=("CS 1", "CS 2"), pick=1),)


SUB_PARTS = """\
Question 1
(a) Answer any two out of the following three sub-parts, viz. (i), (ii) and (iii).
    (i) Describe the tax on winnings from online games played.   (3 Marks)
    (ii) Describe the tax on gifts received from relatives.   (3 Marks)
    (iii) Describe the tax on income from a house property.   (3 Marks)
(b) State the due date for filing the return of a company.   (5 Marks)
Answer
(a) (i) Winnings are taxed at a flat rate without any deduction.
    (ii) Gifts from relatives are exempt without any limit.
    (iii) House property income is taxed on the annual value.
(b) The due date is the thirty-first of October.
"""


def test_choice_among_sub_parts() -> None:
    result = run([page(1, SUB_PARTS)])
    items = by_path(result)
    assert items["Q1/(a)"].choices == (ChoiceGroup(numbers=("(i)", "(ii)", "(iii)"), pick=2),)
    assert items["Q1"].choices == () and items["Q1/(b)"].choices == ()
    assert attemptable_total(result) == Decimal(3 + 3 + 5)
