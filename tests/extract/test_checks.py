from decimal import Decimal

import pytest

from castudy.extract.checks import attemptable_total, item_checks, numbering_check, unit_checks
from castudy.extract.models import (
    ChoiceGroup,
    ExtractedItem,
    ExtractionResult,
    ExtractionUnit,
    PageSpan,
)
from castudy.testing.pages import docref, page

UNIT = ExtractionUnit(key="rtp/1", family="rtp", primary=docref(1, page_count=5))
SPAN = PageSpan(start=1, end=1)


def q(
    number: str, marks: int | None = None, answer: str | None = "An answer.", **kw: object
) -> ExtractedItem:
    return ExtractedItem(
        kind="question",
        number=number,
        question=SPAN,
        answer=SPAN if answer else None,
        marks=Decimal(marks) if marks is not None else None,
        question_text=f"A long enough question {number}",
        answer_text=answer,
        **kw,  # type: ignore[arg-type]
    )


def mcq(number: str, key: str | None = "B", options: int = 4) -> ExtractedItem:
    return ExtractedItem(
        kind="mcq",
        number=number,
        question=SPAN,
        marks=Decimal(2),
        question_text=f"Which option is right for {number}?",
        mcq_options=tuple(f"option {i}" for i in range(options)),
        mcq_key=key,
    )


def result(*items: ExtractedItem, **kw: object) -> ExtractionResult:
    return ExtractionResult(unit_key="rtp/1", extractor="t", version="1", items=items, **kw)  # type: ignore[arg-type]


def failed(checks: list) -> set[str]:  # type: ignore[type-arg]
    return {c.name for c in checks if not c.ok and c.severity == "blocking"}


def test_numbering_accepts_restart_across_divisions_and_mcq_through_cases() -> None:
    cs = ExtractedItem(
        kind="case_scenario",
        number="CS I",
        question=SPAN,
        question_text="Facts of the case scenario.",
        children=(mcq("MCQ 1"), mcq("MCQ 2")),
    )
    r = result(cs, mcq("MCQ 3"), q("Q1"), q("Q2", children=(q("(a)"), q("(b)"))))
    assert numbering_check(r).ok


def test_numbering_reports_gaps_and_bad_labels() -> None:
    assert not numbering_check(result(q("Q1"), q("Q3"))).ok
    assert not numbering_check(result(mcq("MCQ 1"), mcq("MCQ 3"))).ok
    assert "bad top-level" in numbering_check(result(q("3"))).detail
    assert not numbering_check(result(q("Q1", children=(q("(a)"), q("(c)"))))).ok


def test_roman_children_read_as_roman() -> None:
    parts = tuple(q(f"({r})") for r in ("i", "ii", "iii", "iv", "v"))
    assert numbering_check(result(q("Q1", children=parts))).ok


def test_attemptable_marks_with_choices_and_or_alternatives() -> None:
    r = result(
        q("Q1", 14),
        *(q(f"Q{n}", 14) for n in range(2, 7)),
        q("Q7", children=(q("(a)", 4, or_group="x"), q("(b)", 6, or_group="x"))),
        max_marks=Decimal(76),
        choices=(ChoiceGroup(numbers=("Q2", "Q3", "Q4", "Q5", "Q6"), pick=4),),
    )
    assert attemptable_total(r) == Decimal(76)
    assert all(c.ok for c in unit_checks(r, UNIT) if c.name == "marks_total")


def test_mcq_and_pairing_checks_block_publication() -> None:
    pages = {"primary": [page(1, "text")]}
    r = result(mcq("MCQ 1", key=None), q("Q1", answer=None), mcq("MCQ 2", options=3))
    assert failed(item_checks(r.items[0], r, UNIT, pages)) == {"mcq"}
    assert failed(item_checks(r.items[1], r, UNIT, pages)) == {"pairing"}
    assert failed(item_checks(r.items[2], r, UNIT, pages)) == {"mcq"}
    no_answers = result(q("Q1", answer=None), expects_answers=False)
    assert failed(item_checks(no_answers.items[0], no_answers, UNIT, pages)) == set()


def test_pages_beyond_the_document_block() -> None:
    item = q("Q1").model_copy(update={"question": PageSpan(start=4, end=9)})
    assert failed(item_checks(item, result(item), UNIT, {})) == {"pages"}


def test_low_ocr_score_and_tables_only_warn() -> None:
    low = page(1, "garbled", source="ocr", ocr_confidence=0.5)
    checks = item_checks(q("Q1"), result(q("Q1")), UNIT, {"primary": [low]})
    assert not failed(checks)
    assert {c.name for c in checks if not c.ok} == {"ocr_quality"}


def test_or_alternatives_with_alt_labels_pass_numbering_and_count_once() -> None:
    parts = (
        q("(a)", 6),
        q("(b)", 4, or_group="b"),
        q("(b) alt", 4, or_group="b"),
        q("(c)", 4),
    )
    r = result(q("Q1", children=parts), max_marks=Decimal(14))
    assert numbering_check(r).ok
    assert attemptable_total(r) == Decimal(14)


def test_mcq_numbering_may_restart_per_case_but_not_skip() -> None:
    def case(label: str, *numbers: int) -> ExtractedItem:
        return ExtractedItem(
            kind="case_scenario",
            number=label,
            question=SPAN,
            question_text="Facts of the case scenario.",
            children=tuple(mcq(f"MCQ {n}") for n in numbers),
        )

    assert numbering_check(result(case("CS 1", 1, 2, 3), case("CS 2", 1, 2))).ok
    assert not numbering_check(result(case("CS 1", 1, 2, 3), case("CS 2", 1, 3))).ok


def test_choice_among_sub_parts_counts_best_picks() -> None:
    from castudy.extract.models import ChoiceGroup

    parts = (q("(i)", 4), q("(ii)", 4), q("(iii)", 4))
    a = ExtractedItem(
        kind="question",
        number="(a)",
        question=SPAN,
        question_text="Answer any two of the following three sub-parts.",
        children=parts,
        choices=(ChoiceGroup(numbers=("(i)", "(ii)", "(iii)"), pick=2),),
    )
    r = result(q("Q5", children=(a, q("(b)", 6))), max_marks=Decimal(14))
    assert attemptable_total(r) == Decimal(14)
    with pytest.raises(ValueError, match="does not fit"):
        ExtractedItem.model_validate(
            a.model_dump() | {"choices": [{"numbers": ["(iv)"], "pick": 1}]}
        )


def test_extractor_problems_block_the_item() -> None:
    item = mcq("MCQ 1").model_copy(update={"problems": ("answer rows merged",)})
    found = item_checks(item, result(item), UNIT, {})
    assert [c.name for c in found if not c.ok and c.severity == "blocking"] == ["extractor"]


def test_mcq_option_holding_another_option_list_fails() -> None:
    from castudy.extract.checks import _holds_options

    assert _holds_options("the amount required\n3.   The sale price is\n(a) ₹ 40\n(b) ₹ 55")
    assert _holds_options("It started value packages.\nOptions:\n(a)   (i) & (ii)")
    assert not _holds_options("No, due to reasons stated in\n(a) and (b) above")
    assert not _holds_options("Either (a) or (b), whichever is earlier.")
