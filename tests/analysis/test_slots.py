"""Slots and mark attribution (A1 contracts 1 and 2) on a small synthetic paper."""

from decimal import Decimal

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.analysis.attribution import Node, build_trees, leaf_marks
from castudy.analysis.slots import choice_labels, rebuild_slots
from castudy.db.models import ExamMark, ExamSlot, Item
from tests.analysis.exam_seed import Q, add_concepts, add_exam, standard_paper

CHOICE = [{"pick": 1, "numbers": ["Q2", "Q3"]}]


def _marks(session: Session, document_id: int) -> dict[tuple[str, str], ExamMark]:
    rows = session.execute(
        select(Item.number, ExamSlot.number, ExamMark)
        .join(ExamMark, ExamMark.item_id == Item.id)
        .join(ExamSlot, ExamSlot.id == ExamMark.slot_id)
        .where(Item.document_id == document_id)
    ).tuples()
    return {(slot, number): mark for number, slot, mark in rows}


def test_rebuild_attributes_marks(engine: Engine) -> None:
    with Session(engine) as session:
        ids = add_concepts(session)
        doc = add_exam(
            session,
            ids,
            attempt="2025-05",
            items=[
                *standard_paper("2025-05"),
                Q("CS I", kind="case_scenario", children=[Q("MCQ 1", "2", "C1T1", kind="mcq")]),
                Q("MCQ 2", "2", "C2", kind="mcq"),
                Q("Q4", children=[Q("(a)", "5", status="attention", tag="C1")]),
                Q("Q5", children=[Q("(a)", None, "C1")]),
            ],
            choices=CHOICE,
        )
        summary = rebuild_slots(session, frozenset({1}))[1]
        slots = {s.number: s for s in session.scalars(select(ExamSlot))}
        marks = _marks(session, doc)

        assert list(slots) == ["Q1", "Q2", "Q3", "CS I", "MCQ 2", "Q4", "Q5"]
        assert slots["Q1"].marks == Decimal(10) and slots["Q2"].marks is None
        assert slots["Q2"].choice_group == "1 of Q2, Q3" and slots["Q1"].choice_group is None
        assert [slots[n].kind for n in ("CS I", "MCQ 2", "Q1")] == [
            "case_scenario",
            "mcq",
            "descriptive",
        ]

        # a parent with printed marks and unmarked children passes them on evenly
        assert marks[("Q1", "(a)")].marks == Decimal(5) == marks[("Q1", "(b)")].marks
        # the leaf's chapter is the chapter above its topic tag; chapter tags map to themselves
        assert marks[("Q1", "(a)")].chapter_id == ids["C1"]
        assert marks[("Q1", "(a)")].concept_id == ids["C1T1"]
        assert marks[("Q2", "(a)")].chapter_id == ids["C1"]
        # OR alternatives share an alt set; everything else has none
        either = {marks[("Q2", "(c)")].alt_set, marks[("Q2", "(c) alt")].alt_set}
        assert len(either) == 1 and None not in either
        assert marks[("Q2", "(a)")].alt_set is None
        # an unmarked leaf is kept with null marks; an attention leaf is not marked at all
        assert marks[("Q5", "(a)")].marks is None
        assert ("Q4", "(a)") not in marks
        assert marks[("CS I", "MCQ 1")].marks == Decimal(2)

        assert summary.slots == 7 and summary.not_counted == 1 and summary.attempts == 1
        # Q1 10 + Q2 (6+4+4 once) 14 + Q3 14 + CS 2 + MCQ 2 + Q5 0
        assert summary.marks == Decimal(42)
        assert summary.attributed_marks == Decimal(42)
        assert summary.attributed_pct == 100.0


def test_unattributed_marks_and_idempotence(engine: Engine) -> None:
    with Session(engine) as session:
        ids = add_concepts(session)
        add_exam(
            session,
            ids,
            attempt="2025-05",
            items=[Q("Q1", children=[Q("(a)", "6", "C1"), Q("(b)", "4")])],
        )
        first = rebuild_slots(session, frozenset({1}))[1]
        again = rebuild_slots(session, frozenset({1}))[1]
        assert first == again
        assert first.marks == Decimal(10) and first.attributed_marks == Decimal(6)
        assert first.attributed_pct == 60.0
        assert len(session.scalars(select(ExamMark)).all()) == 2
        # other papers are left alone and a paper without files reports nothing
        assert rebuild_slots(session, frozenset({3})) == {}
        assert len(session.scalars(select(ExamSlot)).all()) == 1


def test_choice_labels() -> None:
    labels = choice_labels([{"pick": 4, "numbers": ["Q2", "Q3", "Q4", "Q5", "Q6"]}])
    assert labels["Q4"] == "4 of Q2-Q6"
    assert choice_labels([{"pick": 1, "numbers": ["Q2", "Q3"]}])["Q3"] == "1 of Q2, Q3"
    assert choice_labels([]) == {}


def _tree(*rows: tuple[int, int | None, str, str | None, str | None]) -> Node:
    nodes = [Node(i, n, "question", Decimal(m) if m else None, True, g) for i, _, n, m, g in rows]
    return build_trees(nodes, {i: p for i, p, *_ in rows})[0]


def test_even_split_counts_or_sets_once() -> None:
    root = _tree(
        (1, None, "Q", "9", None),
        (2, 1, "(a)", None, None),
        (3, 1, "(b)", None, "x"),
        (4, 1, "(b) alt", None, "x"),
    )
    got = {leaf.item_id: leaf for leaf in leaf_marks(root)}
    assert got[2].marks == got[3].marks == got[4].marks == Decimal("4.50")
    assert got[2].alt_set is None and got[3].alt_set == got[4].alt_set == "1:x"


def test_choice_group_in_a_parent_counts_its_pick() -> None:
    root = _tree(
        (1, None, "Q", "10", None),
        (2, 1, "(i)", None, None),
        (3, 1, "(ii)", None, None),
        (4, 1, "(iii)", None, None),
    )
    root.choices = [{"pick": 2, "numbers": ["(i)", "(ii)", "(iii)"]}]
    assert {leaf.marks for leaf in leaf_marks(root)} == {Decimal(5)}


def test_children_that_carry_marks_keep_them() -> None:
    root = _tree((1, None, "Q", "10", None), (2, 1, "(a)", "6", None), (3, 1, "(b)", None, None))
    got = {leaf.item_id: leaf.marks for leaf in leaf_marks(root)}
    assert got == {2: Decimal(6), 3: None}


def test_parts_sort_in_paper_order() -> None:
    from castudy.analysis.views import _part_order

    labels = ["(c) alt", "(b)", "(c)", "(a)", "(b) alt"]
    assert sorted(labels, key=_part_order) == ["(a)", "(b)", "(b) alt", "(c)", "(c) alt"]
