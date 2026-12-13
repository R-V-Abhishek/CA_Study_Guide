"""Exam-pattern rules (analyses 2-4, 6, 7) on hand-made mark facts: no database."""

from decimal import Decimal

from castudy.analysis import stats
from castudy.analysis.stats import ChapterInput, MarkFact
from castudy.api.schemas import ConceptRef
from castudy.practice import blueprint as bp

D = Decimal
ATTEMPTS = ["2024-05", "2024-11", "2025-05", "2025-09", "2026-01", "2026-05"]


def chapter(cid: int, section: str | None = None, low: int = 0, high: int = 100) -> ChapterInput:
    ref = ConceptRef(id=cid, path=f"P1/C{cid}", title=f"Chapter {cid}", paper=1, kind="chapter")
    return ChapterInput(
        ref, section, D(low) if section else None, D(high) if section else None, None, 10 * cid
    )


_item = iter(range(1, 10_000))


def fact(
    attempt: str,
    cid: int | None,
    marks: int,
    *,
    slot: int = 1,
    alt: str | None = None,
    mcq: bool = False,
) -> MarkFact:
    return MarkFact(attempt, slot, next(_item), cid, D(marks), alt, mcq)


def run(
    facts: list[MarkFact], chapters: list[ChapterInput], attempts: list[str] = ATTEMPTS
) -> dict[int, stats.ChapterStats]:
    return {s.chapter.id: s for s in stats.chapter_stats(chapters, facts, attempts, {}, {})}


def test_means_include_zeros_and_gaps() -> None:
    facts = [fact("2024-11", 1, 12), fact("2025-09", 1, 6)]
    row = run(facts, [chapter(1)])[1]
    assert (row.asked, row.n, row.mean_marks) == (2, 6, D("3.00"))
    assert (row.min_marks, row.max_marks) == (0, 12)
    assert row.last_asked == "2025-09" and row.attempts_since == 2
    assert [a.marks for a in row.per_attempt] == [0, 12, 0, 6, 0, 0]


def test_never_asked_chapter_is_listed_with_no_last_asked() -> None:
    row = run([], [chapter(1)])[1]
    assert (row.asked, row.mean_marks, row.last_asked, row.attempts_since) == (0, 0, None, None)
    assert row.abc == "C" and row.trend == "flat"


def test_mcq_only_chapter_skips_the_descriptive_only_attempt() -> None:
    facts = [fact("2024-11", 1, 4, mcq=True), fact("2025-05", 1, 2, mcq=True)]
    mixed = [*facts, fact("2024-11", 2, 4, mcq=True), fact("2025-05", 2, 6)]
    rows = run(mixed, [chapter(1), chapter(2)])
    assert rows[1].n == 5 and rows[1].mean_marks == D("1.20")  # 6 marks over 5 attempts
    assert rows[2].n == 6  # it also has a descriptive question: all six count
    assert [a.attempt for a in rows[1].per_attempt] == ATTEMPTS  # the grid still shows May 2024


def test_or_set_credits_every_chapter_once_and_marks_either() -> None:
    facts = [
        fact("2025-05", 1, 4, alt="s"),
        fact("2025-05", 2, 4, alt="s"),
        fact("2025-05", 3, 6, slot=2),
    ]
    rows = run(facts, [chapter(1), chapter(2), chapter(3)])
    cell = {c: next(a for a in r.per_attempt if a.attempt == "2025-05") for c, r in rows.items()}
    assert cell[1].marks == cell[2].marks == 4 and cell[1].either_marks == 4
    assert cell[3].marks == 6 and cell[3].either_marks == 0
    assert stats.cells(facts)[(1, "2025-05")].either == 4
    # shares split the set evenly, so the paper's attributed marks are 4 + 6
    shares = stats.attempt_shares(facts)["2025-05"]
    assert shares == {1: 2, 2: 2, 3: 6}


def test_trend_needs_four_attempts_and_a_two_mark_move() -> None:
    assert stats.trend([D(1), D(2), D(3)]) is None
    assert stats.trend([D(0), D(0), D(4), D(4), D(4)]) == "up"
    assert stats.trend([D(8), D(8), D(4), D(4), D(4)]) == "down"
    assert stats.trend([D(4), D(4), D(5), D(5), D(5), D(5)]) == "flat"
    assert stats.trend([D(4), D(6), D(6), D(6)]) == "up"  # exactly +2 counts


def test_abc_uses_cumulative_mean_marks() -> None:
    means = {1: D(50), 2: D(20), 3: D(15), 4: D(10), 5: D(5), 6: D(0)}
    assert stats.abc_classes(means) == {1: "A", 2: "B", 3: "B", 4: "C", 5: "C", 6: "C"}
    # the chapter that crosses a boundary takes the earlier class
    assert stats.abc_classes({1: D(30), 2: D(30), 3: D(40)}) == {3: "A", 1: "A", 2: "B"}
    assert set(stats.abc_classes({1: D(0)}).values()) == {"C"}


def test_marks_per_page_type_mix_and_part_sizes() -> None:
    facts = [fact("2025-05", 1, 6), fact("2025-05", 1, 4), fact("2025-09", 1, 2, mcq=True)]
    row = run(facts, [chapter(1)])[1]  # 10 study pages
    assert row.study_pages == 10 and row.marks_per_page == D("0.200")  # mean 12 / 6 = 2
    assert (row.type_mix.mcq_marks, row.type_mix.descriptive_marks) == (2, 10)
    assert row.type_mix.part_sizes == [2, 4, 6]


def test_sections_flag_chapters_outside_the_declared_range() -> None:
    chapters = [chapter(1, "S-I", 20, 30), chapter(2, "S-I", 20, 30), chapter(3, "S-II", 40, 60)]
    facts = [fact(a, c, m, slot=c) for a in ATTEMPTS[:2] for c, m in ((1, 30), (2, 10), (3, 60))]
    shares = {s.section: s for s in stats.section_shares(chapters, facts, ATTEMPTS[:2])}
    assert shares["S-I"].observed == D("40.00") and shares["S-I"].outside
    assert shares["S-II"].observed == D("60.00") and not shares["S-II"].outside
    assert shares["S-I"].chapter_ids == [1, 2]


def test_unattributed_counts_or_sets_once() -> None:
    facts = [
        fact("2025-05", None, 4),
        fact("2025-05", None, 3, alt="s"),
        fact("2025-05", None, 5, alt="s"),
        fact("2025-05", 1, 9, alt="t"),
        fact("2025-05", None, 9, alt="t"),
    ]
    assert stats.unattributed(facts) == D(9)  # 4 + the OR set's best; set "t" has a chapter


def _paper(top_choices: list[bp.Group]) -> tuple[bp.Blueprint, dict[int, Decimal], dict[int, int]]:
    """Q1 compulsory (C1 14); Q2..Q4 pick 2; Q2 has an OR between C2 and C3."""
    questions = [
        bp.Q(1, "Q1", "question", None, None, False),
        bp.Q(11, "(a)", "question", D(14), 1, False),
        bp.Q(2, "Q2", "question", None, None, False),
        bp.Q(21, "(a)", "question", D(10), 2, False, or_group="g"),
        bp.Q(22, "(a) alt", "question", D(10), 2, False, or_group="g"),
        bp.Q(3, "Q3", "question", None, None, False),
        bp.Q(31, "(a)", "question", D(12), 3, False),
        bp.Q(4, "Q4", "question", None, None, False),
        bp.Q(41, "(a)", "question", D(8), 4, False),
    ]
    marks = {11: D(14), 21: D(10), 22: D(10), 31: D(12), 41: D(8)}
    chapters = {11: 1, 21: 2, 22: 3, 31: 4, 41: 4}
    return bp.build(questions, top_choices), marks, chapters


def test_skip_risk_applies_choices_and_or_optimally() -> None:
    blueprint, marks, chapters = _paper([bp.Group(None, ("Q2", "Q3", "Q4"), 2)])
    risk = stats.skip_risk({"2025-05": (blueprint, marks, chapters)})
    # best: Q1 14 + Q2 10 + Q3 12 = 36 (Q4 not needed)
    assert risk[(1, "2025-05")] == 14  # compulsory
    assert (2, "2025-05") not in risk and (3, "2025-05") not in risk  # the OR covers either
    assert risk[(4, "2025-05")] == 12  # Q3 and Q4 both gone: only Q2 is left, 36 -> 24
    chapters_without_or = {**chapters, 22: 2}
    risk = stats.skip_risk({"2025-05": (blueprint, marks, chapters_without_or)})
    assert risk[(2, "2025-05")] == 10 - 8  # both alternatives gone: Q4 takes the place


def test_skip_risk_flows_into_chapter_stats() -> None:
    skip = {(1, "2025-05"): D(14)}
    row = stats.chapter_stats([chapter(1)], [], ATTEMPTS, skip, {1: 3})[0]
    assert {s.attempt: s.marks_lost for s in row.skip_risk}["2025-05"] == 14
    assert row.comments == 3
