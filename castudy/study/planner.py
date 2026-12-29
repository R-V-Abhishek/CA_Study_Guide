"""The auto-drafted plan and rollover, as pure functions.

Unit of planning: a leaf concept (a topic, or a chapter/unit without children), weighing
`max(pages, 1)` pages. Passes 1-4 of every leaf are planned. A revision pass costs a share of a
first read (`REVISION_SHARE`, owner decision 2026-12-10): `pass_weight`. Every capacity count (the
draft, held entries, rollover, the calendar) uses it.

Order: pass 1 goes chapter by chapter, highest `weightage share / chapter pages` first (ties:
paper, printed order); leaves keep printed order inside a chapter.

Capacity: `daily_pages` when set, else `hours_per_week / study days per week * 60 /
minutes_per_topic * average leaf pages` (topics per day times the average topic size).

Placement is a day-by-day sweep over study days from `start` to the day before the exam: each
day first takes revisions that are due (earliest first, they outrank new reading), then new pass-1
leaves in order, until capacity is used. A unit larger than a whole day still takes an empty day.
A revision is queued when its predecessor is placed (due date: `castudy.study.revision`), or from
the logged/held date of the predecessor. Whatever is left at the exam is `unplaced`; nothing is
crammed past capacity. Overload weeks are Monday weeks whose planned pages (including held manual
entries) exceed capacity times that week's study days.

Held entries (manual, or auto entries outside the replaced set) keep their day, use capacity, and
are never duplicated. A held entry on a non-leaf concept uses capacity only.
"""

import heapq
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from castudy.study.revision import due_date
from castudy.study.rules import Done
from castudy.study.tree import StudyTree

PASSES = (1, 2, 3, 4)
SEARCH_DAYS = 400
REVISION_SHARE = {1: 1.0, 2: 0.25, 3: 0.1, 4: 0.1}  # pass -> share of a first read


@dataclass(frozen=True)
class Unit:
    concept_id: int
    paper: int
    weight: int
    priority: float  # chapter share per page
    order: int  # printed order across the tree


@dataclass(frozen=True)
class Held:
    concept_id: int
    pass_no: int
    day: date
    weight: int


@dataclass(frozen=True)
class DraftEntry:
    concept_id: int
    pass_no: int
    day: date
    weight: int


@dataclass
class Draft:
    entries: list[DraftEntry] = field(default_factory=list)
    overload: list[tuple[date, int, int]] = field(default_factory=list)  # week, planned, capacity
    unplaced: list[int] = field(default_factory=list)  # concept ids, first seen order
    unplaced_by_pass: dict[int, int] = field(default_factory=dict)  # pass -> unplaced passes
    study_days: int = 0
    capacity: int = 0

    @property
    def fits(self) -> bool:
        return not self.unplaced and not self.overload


def weight_of(pages: int) -> int:
    return max(pages, 1)


def pass_weight(weight: int, pass_no: int) -> int:
    """Planned pages for one pass of a unit weighing `weight` (at least 1)."""
    return max(1, round(weight * REVISION_SHARE[pass_no]))


def make_units(
    tree: StudyTree, kinds: dict[int, str], shares: dict[int, float | None], papers: Iterable[int]
) -> list[Unit]:
    """Leaves of the selected papers; a leaf's chapter is its nearest chapter ancestor-or-self."""
    wanted = set(papers)
    order = {node_id: i for i, node_id in enumerate(tree.walk())}
    leaves = [i for i in order if tree.is_leaf(i) and tree.nodes[i].paper in wanted]
    chapter_of: dict[int, int] = {}
    pages: defaultdict[int, int] = defaultdict(int)
    for leaf in leaves:
        chapter = next(
            (a for a in (leaf, *tree.ancestors(leaf)) if kinds.get(a) == "chapter"), leaf
        )
        chapter_of[leaf] = chapter
        pages[chapter] += weight_of(tree.nodes[leaf].pages)
    return [
        Unit(
            leaf,
            tree.nodes[leaf].paper,
            weight_of(tree.nodes[leaf].pages),
            (shares.get(chapter_of[leaf]) or 0.0) / pages[chapter_of[leaf]],
            order[leaf],
        )
        for leaf in leaves
    ]


def derive_capacity(
    daily_pages: int | None,
    hours_per_week: float,
    weekdays: int,
    minutes_per_topic: int,
    units: list[Unit],
) -> int:
    if daily_pages is not None:
        return daily_pages
    average = sum(u.weight for u in units) / len(units) if units else 1.0
    topics_per_day = hours_per_week / weekdays * 60 / minutes_per_topic
    return max(1, round(topics_per_day * average))


def study_days(start: date, exam_date: date, weekdays: Iterable[int]) -> list[date]:
    wanted = set(weekdays)
    count = max((exam_date - start).days, 0)
    return [d for d in (start + timedelta(days=i) for i in range(count)) if d.weekday() in wanted]


def _fits(used: int, weight: int, capacity: int) -> bool:
    return used + weight <= capacity or used == 0


def draft(
    units: list[Unit],
    done: Done,
    held: list[Held],
    start: date,
    exam_date: date,
    capacity: int,
    weekdays: Iterable[int],
    intervals: list[int],
) -> Draft:
    days = study_days(start, exam_date, weekdays)
    result = Draft(study_days=len(days), capacity=capacity)
    used: defaultdict[date, int] = defaultdict(int)
    held_day: dict[tuple[int, int], date] = {}
    for h in held:
        used[h.day] += h.weight
        held_day[(h.concept_id, h.pass_no)] = h.day

    pending: list[tuple[date, int, int, int]] = []  # due, pass, order, concept
    first_pass: list[Unit] = []
    for unit in units:
        base: date | None = None
        for pass_no in PASSES:
            logged = done.get(pass_no, {}).get(unit.concept_id)
            if logged is not None:
                base = logged
            elif (unit.concept_id, pass_no) in held_day:
                base = held_day[(unit.concept_id, pass_no)]
            elif pass_no == 1:
                first_pass.append(unit)
                break
            else:
                assert base is not None  # pass p-1 was logged or held, or the loop broke
                due, _ = due_date(base, pass_no, intervals, exam_date)
                heapq.heappush(pending, (due, pass_no, unit.order, unit.concept_id))
                break
    first_pass.sort(key=lambda u: (-u.priority, u.paper, u.order))
    weights = {u.concept_id: u.weight for u in units}
    orders = {u.concept_id: u.order for u in units}
    queue = iter(first_pass)
    waiting = next(queue, None)

    def place(concept_id: int, pass_no: int, day: date, weight: int) -> None:
        used[day] += weight
        result.entries.append(DraftEntry(concept_id, pass_no, day, weight))
        base = day
        for later in range(pass_no + 1, PASSES[-1] + 1):
            fixed = done.get(later, {}).get(concept_id) or held_day.get((concept_id, later))
            if fixed is not None:  # logged or held: never planned again; the next pass follows it
                base = max(base, fixed)
                continue
            due, _ = due_date(base, later, intervals, exam_date)
            due = max(due, base + timedelta(days=1))
            heapq.heappush(pending, (due, later, orders[concept_id], concept_id))
            break

    for day in days:
        deferred = []
        while pending and pending[0][0] <= day and used[day] < capacity:
            item = heapq.heappop(pending)
            weight = pass_weight(weights[item[3]], item[1])
            if _fits(used[day], weight, capacity):
                place(item[3], item[1], day, weight)
            else:
                deferred.append(item)
        for item in deferred:
            heapq.heappush(pending, item)
        while waiting is not None and _fits(used[day], waiting.weight, capacity):
            place(waiting.concept_id, 1, day, waiting.weight)
            waiting = next(queue, None)

    seen: dict[int, None] = {}
    by_pass: defaultdict[int, int] = defaultdict(int)

    def left_from(concept_id: int, first: int) -> None:
        """Passes `first`..4 of a concept are unplaced, except those held or logged."""
        seen.setdefault(concept_id)
        for pass_no in PASSES:
            if pass_no < first or (concept_id, pass_no) in held_day:
                continue
            if done.get(pass_no, {}).get(concept_id) is None:
                by_pass[pass_no] += 1

    while waiting is not None:
        left_from(waiting.concept_id, 1)
        waiting = next(queue, None)
    for item in sorted(pending):
        left_from(item[3], item[1])
    result.unplaced = list(seen)
    result.unplaced_by_pass = {p: by_pass[p] for p in PASSES if by_pass[p]}
    result.entries.sort(key=lambda e: (e.day, e.pass_no, orders.get(e.concept_id, 0)))
    result.overload = overload_weeks(used, days, start, capacity)
    return result


def overload_weeks(
    used: dict[date, int], days: list[date], start: date, capacity: int
) -> list[tuple[date, int, int]]:
    planned: defaultdict[date, int] = defaultdict(int)
    for day, pages in used.items():
        if day >= start and pages:
            planned[day - timedelta(days=day.weekday())] += pages
    study: defaultdict[date, int] = defaultdict(int)
    for day in days:
        study[day - timedelta(days=day.weekday())] += 1
    return [
        (week, pages, capacity * study[week])
        for week, pages in sorted(planned.items())
        if pages > capacity * study[week]
    ]


@dataclass(frozen=True)
class Missed:
    entry_id: int
    day: date
    weight: int


def roll_over(
    missed: list[Missed],
    used: defaultdict[date, int],
    today: date,
    capacity: int,
    weekdays: Iterable[int],
) -> dict[int, date]:
    """entry id -> the next study day (from today) with spare capacity; `used` is updated."""
    wanted = set(weekdays)
    moved: dict[int, date] = {}
    for entry in sorted(missed, key=lambda m: (m.day, m.entry_id)):
        candidates = (
            d
            for d in (today + timedelta(days=i) for i in range(SEARCH_DAYS))
            if d.weekday() in wanted
        )
        first = None
        for day in candidates:
            first = first or day
            if _fits(used[day], entry.weight, capacity):
                break
        else:
            day = first or today
        used[day] += entry.weight
        moved[entry.entry_id] = day
    return moved
