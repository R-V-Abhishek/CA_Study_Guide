"""Marks at risk (analysis 11, contract 4): mastery and the ranked "next" list."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.analysis.risk import first_pass_chapters, item_score, marks_at_risk, mastery
from castudy.analysis.slots import rebuild_slots
from castudy.db.models import Account, Attempt, Item, StudyLog
from tests.analysis.exam_seed import add_concepts, add_exam, standard_paper

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def test_item_scores() -> None:
    assert item_score("got", None) == 1.0 and item_score("partly", None) == 0.5
    assert item_score("missed", None) == 0.0
    assert item_score(None, True) == 1.0 and item_score(None, False) == 0.0


def test_mastery_is_shrunk_by_k_over_k_plus_5() -> None:
    assert mastery([], False) == 0.0
    assert mastery([1.0], False) == 1 / 6  # one perfect item is far from mastery
    assert round(mastery([1.0] * 10, False), 4) == round(10 / 15, 4)
    assert mastery([0.5, 0.5], False) == 0.5 * 2 / 7


def test_first_pass_floors_mastery_at_0_3() -> None:
    assert mastery([], True) == 0.3
    assert mastery([1.0] * 20, True) == 20 / 25  # above the floor it changes nothing
    assert mastery([0.0, 0.0], True) == 0.3


def test_marks_at_risk_ranks_by_expected_times_unmastered(engine: Engine) -> None:
    with Session(engine) as session:
        ids = add_concepts(session)
        docs = [
            add_exam(session, ids, attempt=attempt, items=standard_paper(attempt))
            for attempt in ("2025-05", "2025-09")
        ]
        rebuild_slots(session, frozenset({1}))
        account = Account(auth_subject="dev|risk", display_name="Risk")
        session.add(account)
        session.flush()
        parents = {i.id: i.number for i in session.scalars(select(Item))}
        leaves = {
            (parents[i.parent_item_id], i.number): i.id
            for i in session.scalars(select(Item).where(Item.document_id == docs[0]))
            if i.parent_item_id is not None
        }
        # Q2(a) was missed, then got (the latest grade counts); Q1(a) was missed
        for item, grade, age in [
            (leaves[("Q2", "(a)")], "missed", 3),
            (leaves[("Q2", "(a)")], "got", 1),
            (leaves[("Q1", "(a)")], "missed", 2),
        ]:
            session.add(
                Attempt(
                    account_id=account.id,
                    item_id=item,
                    grade=grade,
                    attempted_at=NOW - timedelta(days=age),
                )
            )
        # C3's first pass: its only leaf (the topic) is logged
        session.add(
            StudyLog(
                account_id=account.id,
                concept_id=ids["C3T1"],
                pass_no=1,
                day=date(2026, 11, 1),
                via="direct",
            )
        )
        session.flush()
        assert first_pass_chapters(session, account.id) == {ids["C3"]}

        result = marks_at_risk(session, account.id)
        assert result.n == 2 and result.rule_version == 1
        rows = {r.chapter.id: r for r in result.next}
        # C1: expected 15 (5 + 6 + the OR set's 4), mastery mean(1, 0) * 2/7
        assert rows[ids["C1"]].expected_marks == Decimal("15.00")
        assert rows[ids["C1"]].attempts == 2 and rows[ids["C1"]].mastery == 0.1429
        assert rows[ids["C1"]].marks_at_risk == Decimal("12.86")
        # C3: expected 18, no attempts, first pass logged -> mastery 0.3
        assert rows[ids["C3"]].mastery == 0.3 and rows[ids["C3"]].first_pass
        assert rows[ids["C3"]].marks_at_risk == Decimal("12.60")
        # C2: expected 9, untouched
        assert rows[ids["C2"]].mastery == 0 and rows[ids["C2"]].marks_at_risk == Decimal("9.00")
        assert [r.chapter.id for r in result.next] == [ids["C1"], ids["C3"], ids["C2"]]
        paper = next(p for p in result.papers if p.paper == 1)
        assert paper.expected_marks == Decimal("42.00")
        assert paper.covered_marks == Decimal("7.54")  # 15 x 0.1429 + 9 x 0 + 18 x 0.3
        assert [p.paper for p in result.papers] == [1, 2, 3, 4, 5]  # P6 has no chapter level
