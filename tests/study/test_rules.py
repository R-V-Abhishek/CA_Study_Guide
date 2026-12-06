from datetime import date

import pytest

from castudy.study.rules import Done, PassOrderError, plan_mark, plan_unmark
from castudy.study.tree import leaf_progress
from tests.study.helpers import sample_tree

D1 = date(2026, 12, 1)


def _apply(done: Done, concept: int, pass_no: int, day: date) -> None:
    tree = sample_tree()
    plan = plan_mark(tree, done, concept, pass_no)
    for i in (concept, *plan.cascaded, *plan.auto):
        done.setdefault(pass_no, {})[i] = day


def test_mark_cascades_down_and_completes_up() -> None:
    tree = sample_tree()
    done: Done = {}
    plan = plan_mark(tree, done, 3, 1)  # unit U1
    assert plan.cascaded == [4, 5] and plan.auto == []  # C1 still waits for U2
    _apply(done, 3, 1, D1)
    assert leaf_progress(tree, [(c, 1) for c in done[1]])[2][1] == (2, 3)
    plan = plan_mark(tree, done, 6, 1)  # U2 completes C1, but not the paper (C2 open)
    assert plan.cascaded == [] and plan.auto == [2]
    _apply(done, 6, 1, D1)
    plan = plan_mark(tree, done, 7, 1)  # C2 completes the paper
    assert plan.auto == [1]


def test_mark_leaf_completes_ancestors_through_topic_and_unit_levels() -> None:
    tree = sample_tree()
    done: Done = {}
    _apply(done, 4, 1, D1)
    assert plan_mark(tree, done, 5, 1).auto == [3]  # U1 completes, C1 not yet
    _apply(done, 5, 1, D1)
    assert done[1][3] == D1
    assert 2 not in done[1]
    progress = leaf_progress(tree, [(c, 1) for c in done[1]])
    assert progress[2][1] == (2, 3) and progress[1][1] == (2, 4)


def test_mark_keeps_existing_rows_and_reports_already_done() -> None:
    tree = sample_tree()
    done: Done = {1: {4: D1}}
    plan = plan_mark(tree, done, 3, 1)
    assert plan.cascaded == [5] and not plan.already_done
    assert plan_mark(tree, done, 4, 1).already_done


def test_pass_order() -> None:
    tree = sample_tree()
    with pytest.raises(PassOrderError):
        plan_mark(tree, {}, 4, 2)
    done: Done = {1: {4: D1, 5: D1}}
    with pytest.raises(PassOrderError):  # U1 has no row but its leaves do: fine for 2
        plan_mark(tree, {1: {4: D1}}, 3, 2)
    assert plan_mark(tree, done, 3, 2).cascaded == [4, 5]


def test_unmark_removes_subtree_and_reopens_ancestors() -> None:
    tree = sample_tree()
    done: Done = {1: {4: D1, 5: D1, 3: D1}}
    plan = plan_unmark(tree, done, 4, 1)
    assert plan.removed == [4] and plan.reopened == [3]
    plan = plan_unmark(tree, done, 3, 1)
    assert plan.removed == [3, 4, 5] and plan.reopened == []


def test_unmark_refused_while_next_pass_stands() -> None:
    tree = sample_tree()
    done: Done = {1: {4: D1, 5: D1, 3: D1}, 2: {4: D1}}
    with pytest.raises(PassOrderError):
        plan_unmark(tree, done, 3, 1)
    with pytest.raises(PassOrderError):
        plan_unmark(tree, done, 4, 1)
    assert plan_unmark(tree, done, 5, 1).removed == [5]  # pass 2 is on T1 only
    assert plan_unmark(tree, done, 4, 2).removed == [4]
