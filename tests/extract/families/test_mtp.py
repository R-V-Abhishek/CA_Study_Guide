"""MTP extractor on synthetic pages (made-up text that mimics the layouts; no ICAI text)."""

from decimal import Decimal

from castudy.extract.checks import blocking_failures, item_checks, numbering_check, unit_checks
from castudy.extract.families.mtp import extract
from castudy.extract.models import ExtractedItem, ExtractionResult, ExtractionUnit
from castudy.extract.pages import PageText
from castudy.testing.pages import docref, pages

HEADER = """
Mock Test Paper - Series I: Synthetic, 2099
FINAL COURSE: GROUP - II
Time Allowed - 3 Hours   Maximum Marks - 100
"""


def _options(stem: str) -> str:
    return f"""
 {stem}
     (a)   first {stem[:12]} option
     (b)   second option text
     (c)   third option text
     (d)   fourth option text
"""


def _division_a(count: int, per_line_marks: bool = True) -> str:
    """Two case scenarios with `count` MCQs in total, 2 marks each."""
    half = count // 2
    text = "Division A - Multiple Choice Questions (30 Marks)\nCase Scenario I\n"
    text += "Alpha Ltd. keeps widgets and makes a number of made-up transactions.\n"
    for n in range(1, count + 1):
        if n == half + 1:
            text += "Case Scenario II\nBeta Ltd. trades gadgets and has synthetic facts.\n"
        text += _options(f"{n}.   What is the treatment of made-up item number {n}?")
        if per_line_marks:
            text = text.rstrip("\n") + "   (2 Marks)\n"
    return text


def _failures(
    result: ExtractionResult, unit: ExtractionUnit, by_slot: dict[str, list[PageText]]
) -> list[str]:
    """Every failed blocking check, as the pipeline runs them."""
    found = [f"unit {c.name}: {c.detail}" for c in blocking_failures(unit_checks(result, unit))]
    for path, item in result.walk():
        failed = blocking_failures(item_checks(item, result, unit, by_slot))
        found += [f"{'/'.join(path)} {c.name}: {c.detail}" for c in failed]
    return found


def _run(question: str, answer: str | None = None, paper: int = 4) -> ExtractionResult:
    unit = ExtractionUnit(
        key="mtp/1",
        family="mtp",
        primary=docref(1, category="mtp", role="question", paper=paper),
        answer=(
            docref(2, category="mtp", role="answer", paper=paper) if answer is not None else None
        ),
    )
    by_slot = {"primary": pages(*question.split("\f"))}
    if answer is not None:
        by_slot["answer"] = pages(*answer.split("\f"))
    result = extract(unit, by_slot)
    assert not _failures(result, unit, by_slot), _failures(result, unit, by_slot)
    return result


def _items(result: ExtractionResult) -> dict[str, ExtractedItem]:
    return {"/".join(path): item for path, item in result.walk()}


DESCRIPTIVE = """
Division B - Descriptive Questions
Question No. 1 is compulsory. Answer any four questions from the remaining five questions.
1.   Compute the made-up income of Gamma Ltd. from the synthetic facts below.   (14 Marks)
2.   (a)   Explain the made-up treatment of a synthetic receipt for Delta.   (8 Marks)
     (b)   Discuss the made-up deduction claimed by Epsilon this year.   (6 Marks)
3.   (a)   Examine the made-up liability of Zeta for the synthetic year.   (10 Marks)
     (b)   State the made-up rule for withholding on synthetic payments.   (4 Marks)
OR
     (b)   State the made-up rule for interest on late synthetic filings.   (4 Marks)
4.   Explain the made-up valuation rules for a synthetic transfer.   (14 Marks)
5.   (a)   Discuss the made-up residence test for an individual person.   (7 Marks)
     (b)   Discuss the made-up residence test for a synthetic company.   (7 Marks)
6.   Compute the made-up tax payable by Eta for the synthetic year.   (14 Marks)
"""

ANSWERS_B = """
Division B - Descriptive Questions
1.   Made-up income of Gamma Ltd. is computed as shown in this answer.
2.   (a)   The synthetic receipt for Delta is taxable as made-up income.
     (b)   The deduction claimed by Epsilon is allowable in this made-up case.
3.   (a)   Zeta is liable for the made-up amount computed here.
     (b)   Withholding applies to synthetic payments at the made-up rate.
OR
     (b)   Interest on late synthetic filings runs at the made-up rate.
4.   The synthetic transfer is valued under the made-up rules stated here.
5.   (a)   The individual is resident under the made-up test.
     (b)   The company is resident under the made-up test as well.
6.   Made-up tax payable by Eta is computed in this answer.
"""

KEY_TABLE = (
    """
SOLUTIONS
Division A - Multiple Choice Questions
MCQ No.   Most Appropriate Answer   MCQ No.   Most Appropriate Answer
1.   (B)   9.   (C)
2.   (D)   10.   (A)
3.   (A)   11.   (B)
4.   (C)   12.   (D)
5.   (A)   13.   (A)
6.   (B)   14.   (B)
7.   (C)   15.   (C)
8.   (D)
"""
    + ANSWERS_B
)


def test_key_table_or_alternatives_and_choice() -> None:
    result = _run(HEADER + _division_a(15) + DESCRIPTIVE, KEY_TABLE)
    items = _items(result)
    assert [i.number for i in result.items] == [
        "CS I", "CS II", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6",
    ]  # fmt: skip
    assert [items[f"CS I/MCQ {n}"].mcq_key for n in (1, 2, 3)] == ["B", "D", "A"]
    assert [items[f"CS II/MCQ {n}"].mcq_key for n in (8, 15)] == ["D", "C"]
    mcq = items["CS I/MCQ 1"]
    assert mcq.marks == Decimal(2) and len(mcq.mcq_options) == 4
    assert mcq.question_text.startswith("What is the treatment")
    assert items["Q3/(b)"].or_group == items["Q3/(b) alt"].or_group is not None
    assert "late synthetic filings" in (items["Q3/(b) alt"].answer_text or "")
    assert items["Q1"].marks == Decimal(14) and items["Q1"].answer_text
    assert result.choices[0].pick == 4 and "Q1" not in result.choices[0].numbers
    assert result.max_marks == Decimal(100)
    assert numbering_check(result).ok


INLINE_KEYS = """
PART I - Case Scenario based MCQs
1.   Option (b): second option text
2.   Option (d): fourth option text
3.   Option (a): first option text
4.   Option (c): third option text
     Reason: a made-up explanation for the fourth answer is given here.
5.   Option (a): first option text
6.   Option (b): second option text
7.   Option (c): third option text
8.   Option (d): fourth option text
9.   Option (a): first option text
10.   Option (b): second option text
11.   Option (c): third option text
12.   Option (d): fourth option text
13.   Option (a): first option text
14.   Option (b): second option text
15.   Option (c): third option text
""" + ANSWERS_B.replace("Division B - Descriptive Questions", "PART II - Descriptive Questions")


def test_inline_keys_with_group_marks_and_no_solutions_heading() -> None:
    question = (
        HEADER
        + _division_a(15, per_line_marks=False)
        .replace("(30 Marks)\n", "(30 Marks)\n", 1)
        .rstrip("\n")
        + "   (15 x 2 = 30 Marks)\n"
        + DESCRIPTIVE
    )
    result = _run(question, INLINE_KEYS)
    items = _items(result)
    assert [items[f"CS I/MCQ {n}"].mcq_key for n in (4, 5, 6)] == ["C", "A", "B"]
    assert "made-up explanation" in (items["CS I/MCQ 4"].answer_text or "")
    assert all(items[p].marks == Decimal(2) for p in items if "MCQ" in p)


NESTED = """
Division B - Descriptive Questions
Question No. 1 is compulsory. Answer any four questions from the remaining five questions.
1.   Compute the made-up income of Gamma Ltd. from the synthetic facts below.   (14 Marks)
2.   Answer any two of the following three sub-parts.
     (a)   Explain the first made-up concept for synthetic entities.   (7 Marks)
     (b)   Explain the second made-up concept for synthetic entities.   (7 Marks)
     (c)   Explain the third made-up concept for synthetic entities.   (7 Marks)
3.   Explain the made-up rule three for a synthetic transfer.   (14 Marks)
4.   Explain the made-up rule four for a synthetic transfer.   (14 Marks)
5.   Explain the made-up rule five for a synthetic transfer.   (14 Marks)
6.   Explain the made-up rule six for a synthetic transfer.   (14 Marks)
"""


def test_nested_choice_counts_best_sub_parts() -> None:
    result = _run(HEADER + _division_a(15) + NESTED)
    items = _items(result)
    assert [c.number for c in items["Q2"].children] == ["(a)", "(b)", "(c)"]
    assert [(g.numbers, g.pick) for g in items["Q2"].choices] == [(("(a)", "(b)", "(c)"), 2)]
    assert result.max_marks == Decimal(100)  # the shared marks_total check counts the best two


P6 = """
Mock Test Paper - Series I: Synthetic, 2099
PAPER - 6: INTEGRATED BUSINESS SOLUTIONS
Time Allowed - 4 Hours   Maximum Marks - 100
The question paper comprises five case studies. Answer any four out of five case studies.
"""


def _case_study(n: int) -> str:
    text = f"CASE STUDY - {n}\nTheta Ltd. number {n} has a long list of made-up facts here.\n"
    text += "Multiple Choice Questions\n"
    for q in range(1, 6):
        text += _options(f"{n}.{q}   Which made-up treatment applies to item {q}?")
    text = text.rstrip("\n") + "   (5 x 2 = 10 Marks)\n"
    text += "Descriptive Questions\n"
    text += f"{n}.6   Explain the made-up position of Theta number {n} first.   (5 Marks)\n"
    text += f"{n}.7   Explain the made-up position of Theta number {n} second.   (5 Marks)\n"
    text += f"{n}.8   Explain the made-up position of Theta number {n} third.   (5 Marks)\n"
    return text


def _case_answer(n: int) -> str:
    text = f"ANSWERS TO THE CASE STUDY {n}\nI.   Answers to the Multiple Choice Questions\n"
    for q in range(1, 6):
        text += f"{n}.{q}   The correct answer is ({'abcda'[q - 1]}) some option text\n"
        text += "     Reason: a made-up reason for the answer.\n"
    text += "II.   Answers to the Descriptive Questions\n"
    for q in range(6, 9):
        text += f"{n}.{q}.   The made-up position of Theta is explained here.\n"
    return text


def test_paper_6_case_studies_restart_mcq_numbers() -> None:
    question = P6 + "".join(_case_study(n) for n in range(1, 6))
    answer = "".join(_case_answer(n) for n in range(1, 6))
    result = _run(question, answer, paper=6)
    items = _items(result)
    assert [i.number for i in result.items] == [f"CS {n}" for n in range(1, 6)]
    assert [c.number for c in items["CS 3"].children] == [
        "MCQ 1", "MCQ 2", "MCQ 3", "MCQ 4", "MCQ 5", "Q6", "Q7", "Q8",
    ]  # fmt: skip
    assert items["CS 3/MCQ 4"].mcq_key == "D" and items["CS 3/MCQ 4"].marks == Decimal(2)
    assert "made-up position" in (items["CS 5/Q8"].answer_text or "")
    assert result.choices[0].pick == 4
    assert numbering_check(result).ok


def test_section_total_line_is_not_part_of_the_last_option() -> None:
    from castudy.extract.families.mtp import SECTION_TOTAL

    assert SECTION_TOTAL.match("Total = 5 Marks")
    assert SECTION_TOTAL.match("Total = 10 Marks")
    assert not SECTION_TOTAL.match("Total income = 5,00,000")


def test_stem_table_rows_and_a_note_are_not_options() -> None:
    """Lettered rows of a stem table restart at (a) before the options; a note under the
    options belongs to the question (B2 audit)."""
    division = _division_a(15, per_line_marks=False)
    stem2 = "2.   What is the treatment of made-up item number 2?"
    division = division.replace(
        stem2,
        stem2 + "\n     (a)   Revenue expenditure on widget research   3,00,000"
        "\n     (b)   Capital expenditure on widget research   9,50,000",
    )
    after3 = division.index("(d)   fourth option text", division.index("3.   What is"))
    after3 = division.index("\n", after3)
    division = (
        division[:after3]
        + "\n     Note: Consider all made-up amounts in florins."
        + division[after3:]
    )
    question = HEADER + division.rstrip("\n") + "   (15 x 2 = 30 Marks)\n" + DESCRIPTIVE
    items = _items(_run(question, INLINE_KEYS))
    two, three = items["CS I/MCQ 2"], items["CS I/MCQ 3"]
    assert two.mcq_options is not None and two.mcq_options[0].startswith("first")
    assert "(b) Capital expenditure on widget research" in two.question_text
    assert three.mcq_options is not None and three.mcq_options[3] == "fourth option text"
    assert three.question_text.endswith("Note: Consider all made-up amounts in florins.")
