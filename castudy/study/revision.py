"""Revision schedule: due dates and the queue of passes waiting to be revised.

Due date for pass p (2-4): `done(p-1) + intervals[p-2]`. The remaining passes p..4 need
`T = sum(intervals[p-2:3])` days after `done(p-1)`. When `done(p-1) + T` would pass the last day
before the exam (`exam - 1`), every interval shrinks by `f = available / T`
(`available = exam - 1 - done(p-1)` days) so the whole chain still lands before the exam:
`due = done(p-1) + max(1, floor(interval * f))` (0 days when `available < 1`), flagged
`compressed`.

Queue granularity: for pass p, the topmost nodes that have p-1 logged and p not logged (a unit or
chapter done together is one row, not hundreds). A node's p-1 day is its own row's day.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from castudy.study.rules import Done
from castudy.study.tree import StudyTree

REVISION_PASSES = (2, 3, 4)


def due_date(
    previous: date, pass_no: int, intervals: list[int], exam_date: date | None
) -> tuple[date, bool]:
    interval = intervals[pass_no - 2]
    if exam_date is None:
        return previous + timedelta(days=interval), False
    chain = sum(intervals[pass_no - 2 : 3])
    available = (exam_date - timedelta(days=1) - previous).days
    if chain <= available:
        return previous + timedelta(days=interval), False
    days = int(interval * max(available, 0) / chain)
    if available >= 1:
        days = max(days, 1)
    return previous + timedelta(days=days), True


@dataclass(frozen=True)
class Due:
    concept_id: int
    pass_no: int
    due: date
    previous_done: date
    overdue_days: int
    compressed: bool


def revision_queue(
    tree: StudyTree, done: Done, intervals: list[int], exam_date: date | None, today: date
) -> list[Due]:
    queue: list[Due] = []
    for pass_no in REVISION_PASSES:
        before, current = done.get(pass_no - 1, {}), done.get(pass_no, {})
        waiting = {i for i in before if i in tree.nodes and i not in current}
        for node_id in sorted(waiting):
            if tree.nodes[node_id].parent_id in waiting:
                continue
            due, compressed = due_date(before[node_id], pass_no, intervals, exam_date)
            queue.append(
                Due(node_id, pass_no, due, before[node_id], max((today - due).days, 0), compressed)
            )
    queue.sort(key=lambda d: (d.due, d.pass_no, d.concept_id))
    return queue
