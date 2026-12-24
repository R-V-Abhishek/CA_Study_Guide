"""Study-tracking rules: pure functions over a `StudyTree` and the logged (pass, concept) rows.

`Done` maps pass -> concept id -> the day it was logged. Invariant kept by every write: a parent
has pass p logged exactly when all its children do, so marking and unmarking keep it.

Mark (concept c, pass p, day d):
- p > 1 needs every leaf under c logged for p-1, else `PassOrderError`.
- c and every descendant without a p row are logged (c `direct`, descendants `cascade` rooted at c).
- Then ancestors complete bottom-up while all their children have p. These rows are stored as
  `cascade` rooted at c (the table requires a root); the API shows them as `auto`. They take day d,
  the day of the last child completed.
- Marking a concept that already has p changes nothing (`already_done`).

Unmark (concept c, pass p) removes, in one confirmed step:
- c's own p row and the p rows of all its descendants, whatever their origin (so a child that was
  marked directly earlier goes too: the invariant would otherwise break);
- the p rows of ancestors, which lose their completion (`reopened`).
`removed` counts the first group and is the `confirm` value. Unmarking is refused
(`PassOrderError`) while pass p+1 is logged on any concept it would touch; unmark p+1 first.
"""

from dataclasses import dataclass
from datetime import date

from castudy.study.tree import StudyTree

Done = dict[int, dict[int, date]]


class PassOrderError(Exception):
    """A pass was marked before its predecessor, or unmarked while its successor stands."""


@dataclass(frozen=True)
class MarkPlan:
    already_done: bool
    cascaded: list[int]  # descendants newly logged, printed order
    auto: list[int]  # ancestors that complete, nearest first


@dataclass(frozen=True)
class UnmarkPlan:
    removed: list[int]  # concepts whose p row goes: c itself and its descendants
    reopened: list[int]  # ancestors losing their p row, nearest first


def plan_mark(tree: StudyTree, done: Done, concept_id: int, pass_no: int) -> MarkPlan:
    logged = done.get(pass_no, {})
    if concept_id in logged:
        return MarkPlan(True, [], [])
    if pass_no > 1:
        before = done.get(pass_no - 1, {})
        if any(leaf not in before for leaf in tree.leaves(concept_id)):
            raise PassOrderError(f"pass {pass_no - 1} is not complete on every topic under it")
    cascaded = [i for i in tree.descendants(concept_id) if i not in logged]
    complete = set(logged) | set(cascaded) | {concept_id}
    auto: list[int] = []
    for ancestor in tree.ancestors(concept_id):
        if not all(child in complete for child in tree.children[ancestor]):
            break
        complete.add(ancestor)
        auto.append(ancestor)
    return MarkPlan(False, cascaded, auto)


def plan_unmark(tree: StudyTree, done: Done, concept_id: int, pass_no: int) -> UnmarkPlan:
    logged = done.get(pass_no, {})
    removed = [i for i in tree.subtree(concept_id) if i in logged]
    reopened = [i for i in tree.ancestors(concept_id) if i in logged]
    later = done.get(pass_no + 1, {})
    if any(i in later for i in (*removed, *reopened)):
        raise PassOrderError(f"pass {pass_no + 1} is logged; unmark it first")
    return UnmarkPlan(removed, reopened)


@dataclass(frozen=True)
class LogChange:
    """One study-log row that a batch adds or removes."""

    concept_id: int
    pass_no: int
    root_id: int | None  # None: marked directly; else the concept whose mark logged it


def _copy(done: Done) -> Done:
    return {pass_no: dict(rows) for pass_no, rows in done.items()}


def plan_mark_many(
    tree: StudyTree, done: Done, targets: list[tuple[int, int]], day: date, include_earlier: bool
) -> list[LogChange]:
    """Mark several (concept, pass) targets as one step, each by the rules of `plan_mark`.

    With `include_earlier`, a target's missing earlier passes are logged first.
    """
    state = _copy(done)
    changes: list[LogChange] = []
    for concept_id, target_pass in sorted(targets, key=lambda target: target[1]):
        for pass_no in range(1 if include_earlier else target_pass, target_pass + 1):
            step = plan_mark(tree, state, concept_id, pass_no)
            if step.already_done:
                continue
            rows = [LogChange(concept_id, pass_no, None)]
            rows += [LogChange(i, pass_no, concept_id) for i in (*step.cascaded, *step.auto)]
            state.setdefault(pass_no, {}).update({row.concept_id: day for row in rows})
            changes += rows
    return changes


def plan_unmark_many(
    tree: StudyTree, done: Done, targets: list[tuple[int, int]], day: date, include_earlier: bool
) -> list[LogChange]:
    """Unmark several (concept, pass) targets as one step, each by the rules of `plan_unmark`.

    With `include_earlier`, a target's earlier passes go too when they were logged on `day`.
    """
    state = _copy(done)
    changes: list[LogChange] = []
    for concept_id, target_pass in sorted(targets, key=lambda target: -target[1]):
        for pass_no in range(target_pass, 0 if include_earlier else target_pass - 1, -1):
            logged = state.get(pass_no, {})
            if concept_id not in logged:
                continue
            if pass_no < target_pass and logged[concept_id] != day:
                break
            step = plan_unmark(tree, state, concept_id, pass_no)
            for i in (*step.removed, *step.reopened):
                del logged[i]
                changes.append(LogChange(i, pass_no, None if i == concept_id else concept_id))
    return changes
