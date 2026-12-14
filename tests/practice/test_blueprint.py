"""Mock blueprints: B2's attemptable-marks rule over item rows (S6) and scoring."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from castudy.db.models import Document
from castudy.practice import blueprint as bp

# Structure only (numbers, marks, choices): the shape of a real reconciling MTP (P2, 2025-09)
# and the same paper with its per-question alternatives ("Q6/(b)" is an either/or).
REAL = json.loads((Path(__file__).parent / "fixtures" / "mtp_blueprint.json").read_text())["385"]


def _real() -> bp.Blueprint:
    rows = [
        (r["id"], r["parent"], r["number"], r["kind"], Decimal(r["marks"]) if r["marks"] else None,
         False, r["status"], r["or_group"], r["choices"])
        for r in REAL["items"]
    ]  # fmt: skip
    return bp.from_rows(rows, REAL["choices"])


def test_a_real_mtp_reconciles_to_its_maximum() -> None:
    blueprint = _real()
    assert REAL["max_marks"] == "100.00" and REAL["choices"][0]["pick"] == 4
    assert bp.attemptable_marks(blueprint) == Decimal(100)
    assert {"Q1", "Q2", "CS I"} <= {q.number for q in blueprint.roots}
    assert any(q.or_group for q in blueprint.questions)  # an either/or inside a question
    groups = bp.group_models(blueprint)
    assert groups[0].numbers == ["Q2", "Q3", "Q4", "Q5", "Q6"] and groups[0].pick == 4
    assert any(g.pick == 1 and g.numbers[0].startswith("Q6/") for g in groups)


def test_a_real_mtp_scores_every_leaf_at_full_marks() -> None:
    blueprint = _real()
    leaves = {q.item_id: q.marks or Decimal(0) for q in blueprint.questions if not q.children}
    total, counted = bp.score(blueprint, leaves)
    assert total == Decimal(100)
    # exactly four of Q2-Q6 count, and only one alternative of the either/or
    for q in blueprint.roots:
        leaf_ids = {q.item_id} if not q.children else {
            x.item_id for x in blueprint.questions if not x.children and _under(blueprint, x, q)
        }  # fmt: skip
        if q.number in {"Q2", "Q3", "Q4", "Q5", "Q6"}:
            continue
        assert leaf_ids <= counted
    choice_roots = [q for q in blueprint.roots if q.number in {"Q2", "Q3", "Q4", "Q5", "Q6"}]
    chosen = [
        q
        for q in choice_roots
        if any(x.item_id in counted for x in blueprint.questions if _under(blueprint, x, q))
    ]
    assert len(chosen) == 4


def _under(blueprint: bp.Blueprint, item: bp.Q, root: bp.Q) -> bool:
    current: bp.Q | None = item
    while current is not None:
        if current.item_id == root.item_id:
            return True
        current = blueprint.by_id.get(current.parent_item_id) if current.parent_item_id else None
    return False


def test_choice_group_and_alternatives() -> None:
    def rows(*items: Any) -> list[Any]:
        return [
            (i, p, n, "question", Decimal(m), False, "published", o, None)
            for i, p, n, m, o in items
        ]

    blueprint = bp.from_rows(
        rows((1, None, "1", 10, None), (2, None, "2", 6, None), (3, None, "3", 8, None),
             (4, 3, "(a)", 4, "x"), (5, 3, "(b)", 4, "x")),
        [{"numbers": ["2", "3"], "pick": 1}],
    )  # fmt: skip
    # Q3's parts are either/or: 4. Best of Q2 (6) and Q3 (4) counts: 10 + 6.
    assert bp.attemptable_marks(blueprint) == Decimal(16)
    total, counted = bp.score(
        blueprint, {1: Decimal(5), 2: Decimal(1), 4: Decimal(4), 5: Decimal(2)}
    )
    assert total == Decimal(9) and counted == {1, 4}  # Q3's better alternative beats Q2's 1
    # the composition survives freezing
    assert bp.attemptable_marks(bp.thaw(bp.freeze(blueprint))) == Decimal(16)


@pytest.mark.parametrize("marks,max_marks,ok", [("20", "20", True), ("20", "25", False)])
def test_reconciles_needs_the_declared_maximum(marks: str, max_marks: str, ok: bool) -> None:
    blueprint = bp.from_rows(
        [(1, None, "1", "question", Decimal(marks), False, "published", None, None)], []
    )
    document = Document(max_marks=Decimal(max_marks), choices=[])
    assert bp.reconciles(blueprint, document) is ok
    blueprint.questions[0].published = False
    assert not bp.reconciles(blueprint, document)
    assert not bp.reconciles(bp.from_rows([], []), document)


def test_building_twice_on_one_list_keeps_the_tree() -> None:
    blueprint = _real()
    again = bp.build(blueprint.questions, blueprint.groups)
    assert bp.attemptable_marks(again) == bp.attemptable_marks(_real())
    assert all(len({c.item_id for c in q.children}) == len(q.children) for q in again.questions)
