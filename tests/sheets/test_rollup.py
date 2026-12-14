"""The unit-level exam rollup (R1 S4, O2): each resolution rung, the fallback, the strip."""

from decimal import Decimal

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.sheets.rollup import build_strip, load_rollup, resolution_report
from tests.sheets.seed import ATTEMPTS, seed_world

D = Decimal
FIRST, SECOND = ATTEMPTS


def test_every_rung_resolves_its_mark(engine: Engine) -> None:
    with Session(engine) as session:
        world = seed_world(session)
        rollup = load_rollup(session, 1)
        label_of = {item: key for key, item in world.items.items()}
        rung = {label_of[m.fact.item_id]: (m.rung, m.anchor_id) for m in rollup.marks}
        c = world.concepts
        assert rung[(FIRST, "Q1(a)")] == ("tag", c["C1U1"])  # a topic: its unit
        assert rung[(FIRST, "Q1(b)")] == ("tag", c["C1U2"])  # the unit itself
        assert rung[(FIRST, "Q2(a)")] == ("citation", c["C1U2"])  # INDAS:8; AS:2 is no unit
        assert rung[(FIRST, "Q2(b)")] == ("comment", c["C1U1"])  # examiner's topic phrase
        assert rung[(FIRST, "Q2(c)")] == ("manual", c["C1U3"])  # a non-primary manual tag
        assert rung[(FIRST, "Q2(d)")] == ("unresolved", None)
        # two units cited: the citation is not unique, so the comment phrase decides
        assert rung[(FIRST, "Q3(a)")] == ("comment", c["C1U2"])
        assert rung[(FIRST, "Q3(b)")] == ("unresolved", None)
        assert rung[(FIRST, "Q4(a)")] == ("sole_unit", c["C3U1"])  # a chapter with one unit
        assert rung[(FIRST, "Q4(b)")] == ("tag", c["C2"])  # a unit-less chapter is its own unit
        assert rung[(SECOND, "Q1(b)")] == ("sole_unit", c["C2"])
        report = resolution_report(rollup)
        assert report["unresolved"] == D(10)
        assert report["tag"] == D(4 + 3 + 6 + 2) and report["comment"] == D(15)
        assert report["citation"] == D(5) and report["manual"] == D(7)


def test_a_unit_counts_its_own_marks_and_strip(engine: Engine) -> None:
    with Session(engine) as session:
        world = seed_world(session)
        rollup = load_rollup(session, 1)
        unit = rollup.for_concept(rollup.rows[world.concepts["C1U1"]])
        assert unit.resolved_to_unit
        strip = build_strip(rollup, unit.marks)
        # first attempt: Q1(a) 4 and Q2(b) 6; second attempt: Q1(a) 6
        assert (strip.attempts, strip.of_attempts, strip.marks) == (2, 2, D(16))
        assert [(q.attempt, q.label, q.marks) for q in strip.questions] == [
            (SECOND, "Q1(a)", D(6)),
            (FIRST, "Q1(a)", D(4)),
            (FIRST, "Q2(b)", D(6)),
        ]


def test_a_unit_without_marks_falls_back_to_its_chapter(engine: Engine) -> None:
    with Session(engine) as session:
        world = seed_world(session)
        rollup = load_rollup(session, 1)
        unit = rollup.for_concept(rollup.rows[world.concepts["C1U4"]])  # none resolves here
        assert not unit.resolved_to_unit
        assert build_strip(rollup, unit.marks).marks == D(50)  # every mark of chapter one
        # a unit with marks of its own stays at unit level although the chapter has loose marks
        assert rollup.for_concept(rollup.rows[world.concepts["C1U3"]]).resolved_to_unit


def test_a_chapter_sheet_takes_the_whole_chapter(engine: Engine) -> None:
    with Session(engine) as session:
        world = seed_world(session)
        rollup = load_rollup(session, 1)
        unit = rollup.for_concept(rollup.rows[world.concepts["C2"]])
        assert unit.resolved_to_unit
        assert build_strip(rollup, unit.marks).marks == D(4)  # Q4(b) 2 and the second Q1(b) 2


def test_weightage_shows_the_declared_range_beside_the_observed_share(engine: Engine) -> None:
    with Session(engine) as session:
        world = seed_world(session)
        rollup = load_rollup(session, 1)
        weight = rollup.weightage(rollup.rows[world.concepts["C1"]])
        assert weight is not None
        assert (weight.section, weight.low, weight.high, weight.n) == ("P1-I", 20, 30, 2)
        # chapter one held 44 of 47 marks in the first attempt and 6 of 8 in the second
        assert weight.observed_share == D("84.31")
