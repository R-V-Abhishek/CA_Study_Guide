from collections import defaultdict
from datetime import date

from castudy.study.planner import (
    Held,
    Missed,
    Unit,
    derive_capacity,
    draft,
    make_units,
    pass_weight,
    roll_over,
    study_days,
)
from castudy.study.rules import Done
from tests.study.helpers import KINDS, sample_tree

INTERVALS = [3, 7, 21, 60]
ALL_DAYS = list(range(7))
START = date(2026, 12, 7)  # a Monday
EXAM = date(2027, 5, 2)


def _units(shares: dict[int, float | None] | None = None) -> list[Unit]:
    return make_units(sample_tree(), KINDS, shares or {2: 60.0, 7: 40.0}, [1])


def test_units_are_leaves_with_chapter_priority() -> None:
    units = _units()
    assert [u.concept_id for u in units] == [4, 5, 6, 7]
    by_id = {u.concept_id: u for u in units}
    assert by_id[4].priority == 60.0 / 10  # C1 holds 3 + 3 + 4 pages
    assert by_id[7].priority == 40.0 / 5
    assert by_id[7].weight == 5


def test_capacity_defaults_from_hours() -> None:
    units = _units()
    assert derive_capacity(12, 20.0, 7, 45, units) == 12
    # 20 h / 7 days * 60 / 45 min = 3.81 topics a day, 3.75 pages per topic
    assert derive_capacity(None, 20.0, 7, 45, units) == round(20 / 7 * 60 / 45 * 3.75)


def test_study_days_respect_weekdays_and_exam() -> None:
    days = study_days(START, date(2026, 12, 14), [0, 2])
    assert days == [date(2026, 12, 7), date(2026, 12, 9)]
    assert study_days(date(2026, 12, 14), date(2026, 12, 14), ALL_DAYS) == []


def test_draft_orders_by_weightage_per_page_and_schedules_revisions() -> None:
    result = draft(_units(), {}, [], START, EXAM, 6, ALL_DAYS, INTERVALS)
    assert result.fits and not result.overload
    first_reads = [e for e in result.entries if e.pass_no == 1]
    assert [e.concept_id for e in first_reads] == [7, 4, 5, 6]  # C2 (8/page) before C1 (6/page)
    day = {(e.concept_id, e.pass_no): e.day for e in result.entries}
    assert len(result.entries) == 16
    assert (day[(4, 2)] - day[(4, 1)]).days >= 3
    assert (day[(4, 3)] - day[(4, 2)]).days >= 7
    assert (day[(4, 4)] - day[(4, 3)]).days >= 21
    used: defaultdict[date, int] = defaultdict(int)
    for e in result.entries:
        used[e.day] += e.weight
    assert max(used.values()) <= 6 or any(e.weight > 6 for e in result.entries)


def test_revision_passes_cost_a_share_of_a_first_read() -> None:
    assert [pass_weight(10, p) for p in (1, 2, 3, 4)] == [10, 2, 1, 1]
    assert [pass_weight(40, p) for p in (1, 2, 3, 4)] == [40, 10, 4, 4]
    assert pass_weight(1, 4) == 1  # never zero
    result = draft(_units(), {}, [], START, EXAM, 6, ALL_DAYS, INTERVALS)
    weights = {u.concept_id: u.weight for u in _units()}
    for e in result.entries:
        assert e.weight == pass_weight(weights[e.concept_id], e.pass_no)
    used: defaultdict[date, int] = defaultdict(int)
    for e in result.entries:
        used[e.day] += e.weight
    assert max(used.values()) <= 6


def test_draft_skips_done_passes_and_keeps_held_entries() -> None:
    done: Done = {1: {4: date(2026, 12, 1)}}
    held = [Held(5, 1, date(2026, 12, 20), 3)]
    result = draft(_units(), done, held, START, EXAM, 6, ALL_DAYS, INTERVALS)
    keys = {(e.concept_id, e.pass_no) for e in result.entries}
    assert (4, 1) not in keys and (5, 1) not in keys  # done and held
    assert (4, 2) in keys and (5, 2) in keys  # revision of the held entry follows its day
    pass_two_5 = next(e for e in result.entries if (e.concept_id, e.pass_no) == (5, 2))
    assert pass_two_5.day >= date(2026, 12, 23)


def test_draft_reports_unplaced_and_overload_instead_of_cramming() -> None:
    short_exam = date(2026, 12, 10)  # three study days, 6 pages each
    result = draft(_units(), {}, [], START, short_exam, 6, ALL_DAYS, INTERVALS)
    assert not result.fits and result.unplaced
    placed = defaultdict(int)
    for e in result.entries:
        placed[e.day] += e.weight
    assert all(pages <= 6 for pages in placed.values())
    # a manual entry on a thin week overloads it
    held = [Held(99, 1, date(2026, 12, 8), 40)]  # 40 + the 15-page first reads > 6 * 7
    result = draft(_units(), {}, held, START, EXAM, 6, ALL_DAYS, INTERVALS)
    assert result.overload and result.overload[0][0] == START
    assert result.overload[0][1] > result.overload[0][2]


def test_draft_with_exam_before_start_places_nothing() -> None:
    result = draft(_units(), {}, [], START, START, 6, ALL_DAYS, INTERVALS)
    assert not result.entries and len(result.unplaced) == 4
    assert result.unplaced_by_pass == {1: 4, 2: 4, 3: 4, 4: 4}


def test_a_held_or_logged_revision_is_not_planned_again_after_its_first_read() -> None:
    held_on, logged_on = date(2026, 12, 20), date(2026, 12, 6)
    held = [Held(4, 2, held_on, 1)]  # its first read is still to be placed
    done = {2: {5: logged_on}}  # a revision logged before the first read
    result = draft(_units(), done, held, START, EXAM, 6, ALL_DAYS, INTERVALS)
    keys = [(e.concept_id, e.pass_no) for e in result.entries]
    assert len(keys) == len(set(keys))
    assert (4, 1) in keys and (4, 2) not in keys
    assert (5, 1) in keys and (5, 2) not in keys
    days = {(e.concept_id, e.pass_no): e.day for e in result.entries}
    assert days[(4, 3)] > held_on  # the next revision follows the held day
    assert days[(5, 3)] > days[(5, 1)]


def test_unplaced_by_pass_excludes_done_and_held_passes() -> None:
    done: Done = {1: {4: date(2026, 12, 1)}}
    held = [Held(5, 1, date(2026, 12, 7), 3)]
    result = draft(_units(), done, held, START, START, 6, ALL_DAYS, INTERVALS)
    assert result.unplaced_by_pass == {1: 2, 2: 4, 3: 4, 4: 4}  # 4 is done, 5 is held at pass 1
    short = draft(_units(), {}, [], START, date(2026, 12, 10), 6, ALL_DAYS, INTERVALS)
    assert sum(short.unplaced_by_pass.values()) + len(short.entries) == 16 > len(short.entries)


def test_revisions_compress_near_the_exam() -> None:
    exam = date(2027, 4, 12)  # 11 days: the 3 + 7 + 21 chain cannot fit uncompressed
    result = draft(_units(), {}, [], date(2027, 4, 1), exam, 100, ALL_DAYS, INTERVALS)
    assert result.fits
    assert all(e.day < exam for e in result.entries)
    assert {e.pass_no for e in result.entries} == {1, 2, 3, 4}
    day = {(e.concept_id, e.pass_no): e.day for e in result.entries}
    assert (day[(4, 4)] - day[(4, 1)]).days < 3 + 7 + 21


def test_rollover_moves_to_next_study_day_with_room() -> None:
    today = date(2026, 12, 9)  # a Wednesday
    used: defaultdict[date, int] = defaultdict(int)
    used[today] = 5
    moved = roll_over(
        [Missed(1, date(2026, 12, 7), 3), Missed(2, date(2026, 12, 8), 3)],
        used,
        today,
        6,
        [0, 1, 2, 4],  # no Thursday
    )
    assert moved == {1: date(2026, 12, 11), 2: date(2026, 12, 11)}  # Friday has room for both
