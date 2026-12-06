from datetime import date, timedelta

from castudy.study.revision import due_date, revision_queue
from tests.study.helpers import sample_tree

INTERVALS = [3, 7, 21, 60]


def test_due_date_uses_the_interval() -> None:
    assert due_date(date(2026, 12, 1), 2, INTERVALS, date(2027, 5, 2)) == (date(2026, 12, 4), False)
    assert due_date(date(2026, 12, 1), 4, INTERVALS, None) == (date(2026, 12, 22), False)


def test_due_date_compresses_proportionally_before_the_exam() -> None:
    exam = date(2027, 5, 2)
    previous = date(2027, 4, 1)  # 30 days available, chain of passes 2-4 needs 3+7+21 = 31
    due, compressed = due_date(previous, 2, INTERVALS, exam)
    assert compressed and due == date(2027, 4, 3)  # floor(3 * 30 / 31) = 2
    due, compressed = due_date(previous, 4, INTERVALS, exam)  # 21 <= 30: untouched
    assert (due, compressed) == (date(2027, 4, 22), False)
    due, compressed = due_date(date(2027, 4, 25), 3, INTERVALS, exam)  # 6 days for 7 + 21
    assert compressed and due < exam and due == date(2027, 4, 26)  # max(floor(7 * 6 / 28), 1)


def test_due_date_never_passes_the_last_exam_eve() -> None:
    exam = date(2027, 5, 2)
    for offset in range(0, 40):
        previous = date(2027, 5, 1) - timedelta(days=offset)
        for pass_no in (2, 3, 4):
            due, _ = due_date(previous, pass_no, INTERVALS, exam)
            assert due <= max(previous, date(2027, 5, 1))


def test_queue_is_topmost_nodes_sorted_by_due() -> None:
    tree = sample_tree()
    done = {
        1: {3: date(2026, 12, 1), 4: date(2026, 12, 1), 5: date(2026, 12, 1), 7: date(2026, 12, 5)},
        2: {4: date(2026, 12, 4)},
    }
    queue = revision_queue(tree, done, INTERVALS, None, date(2026, 12, 10))
    # U1 waits for pass 2 as a unit (T1 alone has it); T2 hides under it
    assert [(d.concept_id, d.pass_no) for d in queue] == [(3, 2), (7, 2), (4, 3)]
    first = queue[0]
    assert first.concept_id == 3 and first.overdue_days == 6 and not first.compressed
