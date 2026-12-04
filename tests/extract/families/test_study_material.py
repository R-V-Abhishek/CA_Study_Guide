"""Study-material extractor on synthetic pages (made-up text mimicking ICAI layouts).

Lines are written as "<marks>|text": `B` bold, a number the font size (default 11),
`>` one indent step (29 pt) per character.
"""

from castudy.extract.checks import blocking_failures
from castudy.extract.families.study_material import extract
from castudy.extract.models import ExtractionResult, ExtractionUnit
from castudy.extract.pages import Line, PageText
from castudy.extract.process import run_checks
from castudy.testing.pages import docref


def _page(page_no: int, text: str) -> PageText:
    lines = []
    for i, raw in enumerate(text.strip("\n").split("\n")):
        marks, _, body = raw.rpartition("|")
        size = float("".join(c for c in marks if c.isdigit() or c == ".") or 11)
        x = 72.0 + 29.0 * marks.count(">")
        y = 80.0 + i * 14.0
        lines.append(Line(page_no, (x, y, 540.0, y + 12.0), body, size, "B" in marks))
    return PageText(page_no=page_no, source="native", lines=tuple(lines))


def _run(*texts: str, part: str = "M1/Ch3", paper: int = 1) -> ExtractionResult:
    pages = [_page(i, text) for i, text in enumerate(texts, start=1)]
    doc = docref(category="study_material", role=None, paper=paper, part=part)
    unit = ExtractionUnit(key="sm/1", family="study_material", primary=doc)
    return extract(unit, {"primary": pages})


def _outcome(result: ExtractionResult, paper: int = 1) -> str:
    doc = docref(category="study_material", role=None, paper=paper, part="M1/Ch3")
    unit = ExtractionUnit(key="sm/1", family="study_material", primary=doc)
    _, per_item, outcome, _ = run_checks(unit, result, {"primary": []})
    assert all(not blocking_failures(c) for c in per_item.values()) or outcome == "attention"
    return outcome


P1_CHAPTER = """
B14|3.1 Scope of the standard
|The standard applies to every reporting entity in the land of Zed.
B|Example 1
|An entity buys a widget for 10 florins and keeps it for a while.
B|Illustration 1: Widget costs
|Zeta Ltd. buys 40 widgets at 5 florins each. Compute the cost of inventory.
B|Solution
|Cost of inventory = 40 x 5 = 200 florins.
|*****
B|Illustration 2
|Omega Ltd. sells half of the widgets bought in Illustration 1. What remains?
B|Solution
|Twenty widgets costing 100 florins remain in inventory.
|*****
B14|3.2 Disclosure
|Entities disclose the widgets they hold at the year end.
"""

P1_TYK = """
B16|TEST YOUR KNOWLEDGE
B14|Questions
|1.   Explain how Zeta Ltd. measures the widgets it holds at year end?
>|Give reasons for your answer.
|2.   State whether Omega Ltd. may reverse a write-down of widgets.
B14|Answers
|1.   At the lower of cost and net realisable value.
|2.   Yes, when the circumstances that caused it no longer exist.
"""


def test_p1_illustrations_end_at_stars_and_tyk_pairs_answers() -> None:
    result = _run(P1_CHAPTER, P1_TYK)
    numbers = [item.number for item in result.items]
    assert numbers == ["ILL 1", "ILL 2", "TYK 1", "TYK 2"]
    ill1, ill2, tyk1, tyk2 = result.items
    assert ill1.kind == "illustration" and ill1.meta["title"] == "Widget costs"
    assert (
        ill1.question_text == "Widget costs\nZeta Ltd. buys 40 widgets at 5 florins each. "
        "Compute the cost of inventory."
    )
    assert ill1.answer_text == "Cost of inventory = 40 x 5 = 200 florins."
    assert ill2.answer_text == "Twenty widgets costing 100 florins remain in inventory."
    assert tyk1.question_text.endswith("Give reasons for your answer.")
    assert not tyk1.question_text.startswith("1.")
    assert tyk1.answer is not None and tyk1.answer.start == 2
    assert tyk2.answer_text == "Yes, when the circumstances that caused it no longer exist."
    assert [c.name for c in result.checks] == ["examples"]  # Example 1 counted, not itemised
    assert _outcome(result) == "ok"


def test_p2_sections_restarting_numbering_continue_labels() -> None:
    tyk = """
B16|TEST YOUR KNOWLEDGE
B14|Theoretical Questions
|1.   Write a short note on widget hedging strategies.
B14|Practical Questions
|1.   Compute the hedged cost of 100 widgets at 3 florins each.
|2.   Compute the unhedged cost of 100 widgets at 4 florins each.
B16|ANSWERS/ SOLUTIONS
B14|Answers to Theoretical Questions
|1.   Please refer paragraph 2.
B12|Answers to the Practical Questions
|1.   Hedged cost = 300 florins.
|2.   Unhedged cost = 400 florins.
"""
    result = _run(tyk, paper=2, part="Ch3")
    assert [i.number for i in result.items] == ["TYK 1", "TYK 2", "TYK 3"]
    second = result.items[1]
    assert second.meta == {"section": "Practical Questions", "source_number": "1"}
    assert second.answer_text == "Hedged cost = 300 florins."
    assert result.items[2].answer_text == "Unhedged cost = 400 florins."
    assert _outcome(result, paper=2) == "ok"


def test_p3_case_study_with_questions_and_mcq_keys() -> None:
    case = """
B12|Case Study 1
|Widget Audit LLP audits Zeta Ltd., a maker of widgets with three plants.
B14|Theoretical Questions
|1.   Which procedures verify the existence of the widgets in each plant?
B14|Multiple Choice Questions
|1.   The objectivity of an expert is lower when the expert:
>|(a)   is competent
>|(b)   is capable
>|(c)   is experienced
>|(d)   is employed by the entity
|2.   External confirmations are least reliable when:
>|(a)   received directly
>|(b)   sent by the auditor
>|(c)   signed by the plant manager
>|(d)   positive
B14|Answers to Theoretical Questions
|1.   Attend the physical count and inspect the widgets.
B14|MCQ answers
|1.   (d)   2.   (c)
B14|4.1 Next topic
|Theory resumes here.
"""
    result = _run(case, paper=3)
    (cs,) = result.items
    assert cs.kind == "case_scenario" and cs.number == "CS 1"
    assert [c.number for c in cs.children] == ["Q1", "MCQ 1", "MCQ 2"]
    q1, mcq1, mcq2 = cs.children
    assert q1.answer_text == "Attend the physical count and inspect the widgets."
    assert mcq1.mcq_options == (
        "is competent",
        "is capable",
        "is experienced",
        "is employed by the entity",
    )
    assert (mcq1.mcq_key, mcq2.mcq_key) == ("D", "C")
    # Keys link to the key line's page; the shared key list is not anyone's answer text.
    assert mcq1.answer is not None and mcq1.answer.start == 1 and mcq1.answer_text is None
    assert mcq1.question_text == "The objectivity of an expert is lower when the expert:"
    assert _outcome(result, paper=3) == "ok"


def test_p5_answer_heading_and_theory_heading_end_the_solution() -> None:
    text = """
B|Illustration 1
|Mr. Zed imports widgets worth 100 florins. Is duty payable?
B|Answer
|Yes, duty is payable on the transaction value of the widgets.
B|RULE 3 – DETERMINATION OF THE VALUE OF WIDGETS
|Theory text that must not join the answer.
"""
    result = _run(text, paper=5, part="M4/Ch4")
    (ill,) = result.items
    assert ill.answer_text == "Yes, duty is payable on the transaction value of the widgets."


def test_illustration_without_solution_has_no_answer() -> None:
    text = """
B|Illustration 1
|The following shows how a widget report is laid out for a listed entity.
B14|4.1 Next topic
|Theory.
"""
    result = _run(text, paper=3)
    assert result.items[0].answer_text is None
    assert _outcome(result, paper=3) == "attention"


def test_front_matter_and_marker_free_chapters_are_excluded() -> None:
    front = _run("|Foreword to the widget study material, with thanks.", part="M1/IP")
    assert front.outcome == "excluded" and "initial pages" in (front.note or "")
    plain = _run("|A chapter of theory only, with no questions at all.", part="M4/Ch11/U6")
    assert plain.outcome == "excluded" and "no markers" in (plain.note or "")


def test_chapter_with_markers_but_no_items_fails_empty() -> None:
    result = _run("B16|TEST YOUR KNOWLEDGE", part="M1/Ch2")
    assert result.outcome is None and not result.items
    assert _outcome(result) == "attention"


def test_case_scenario_without_section_headings_takes_its_mcq_key() -> None:
    case = """
B12|Case Scenario 1
|CA Zed audits Widget Ltd. and signs the audit report after a fire at the widget plant.
B|1.   When should the new audit report be signed?
>|(a)   Before the fire
>|(b)   On the day of the fire
>|(c)   After the amended statements are approved
>|(d)   Never
B14|Answers to Integrated Case Scenario 1
|1.   (c)
"""
    result = _run(case, paper=3)
    (cs,) = result.items
    assert cs.number == "CS 1" and [c.number for c in cs.children] == ["MCQ 1"]
    assert cs.children[0].mcq_key == "C"
    assert _outcome(result, paper=3) == "ok"


def test_numbered_working_table_rows_stay_in_their_answer() -> None:
    """A slipped bold "5.   Total loan   2,00,000" row is not answer 5 (B2 audit)."""
    tyk = """
B16|TEST YOUR KNOWLEDGE
B14|Questions
|1.   Compute the borrowing cost Zeta Ltd. capitalises on its widget plant.
|2.   State when Omega Ltd. starts capitalising borrowing costs on widgets.
B14|Answers
|1.   Particulars   Florins
B>|2.   Total cost of the widget plant   98,000
B>|3.   Total loan   2,00,000
|Borrowing cost capitalised is the share of the loan used for the plant.
|2.   When it first incurs expenditure on the widgets.
"""
    first, second = _run(tyk).items
    assert first.answer_text is not None and "Total loan" in first.answer_text
    assert first.answer_text.endswith("the share of the loan used for the plant.")
    assert second.answer_text == "When it first incurs expenditure on the widgets."


def test_large_numbered_heading_ends_a_solution_without_bold() -> None:
    chapter = """
B|Illustration 1: Widget exemption
|Zeta Ltd. imports 40 widgets free of duty. Compute the duty saved.
B|Solution
|Duty saved = 40 x 5 = 200 florins.
16|4.10 WITHDRAWAL   OF   WIDGET   EXEMPTION
|The exemption is withdrawn when the widgets are sold within a year.
"""
    (ill,) = _run(chapter, paper=4).items
    assert ill.answer_text == "Duty saved = 40 x 5 = 200 florins."
