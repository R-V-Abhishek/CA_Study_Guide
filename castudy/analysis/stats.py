"""Exam-pattern statistics (analyses 2-4, 6, 7) as pure functions over attributed marks.

Inputs are `MarkFact`s (one per published exam leaf, from `exam_mark`) and the paper's
attempts. Nothing here touches the database, so each rule is testable on a small seed.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from castudy.analysis.common import DESCRIPTIVE_ONLY_ATTEMPTS
from castudy.api.schemas import (
    AbcClass,
    ChapterAttempt,
    ChapterStats,
    ConceptRef,
    SectionShare,
    SkipRisk,
    Trend,
    TypeMix,
    Weightage,
)
from castudy.practice.blueprint import Blueprint, totals

ZERO = Decimal(0)
TREND_MIN_N = 4  # contract 4
TREND_STEP = Decimal(2)  # marks
ABC_A = Decimal("0.5")
ABC_B = Decimal("0.8")
ABC_RULE = (
    "Chapters are sorted by mean marks per attempt, largest first. A: the chapters making up "
    "the first 50% of cumulative mean marks; B: the next 30%; C: the rest, including chapters "
    "never asked. A chapter that crosses a boundary takes the earlier class."
)


def money(value: Decimal, places: str = "0.01") -> Decimal:
    return value.quantize(Decimal(places))


@dataclass(frozen=True)
class MarkFact:
    """One published exam leaf: its attributed marks, chapter and OR set."""

    attempt: str
    slot_id: int
    item_id: int
    chapter_id: int | None
    marks: Decimal
    alt_set: str | None
    mcq: bool
    concept_id: int | None = None  # the leaf's primary concept


@dataclass(frozen=True)
class ChapterInput:
    ref: ConceptRef
    section: str | None
    low: Decimal | None
    high: Decimal | None
    share: Decimal | None
    pages: int | None  # study-material page span


@dataclass
class Cell:
    """What one chapter earned in one attempt (OR sets credited once to each chapter)."""

    marks: Decimal = ZERO
    either: Decimal = ZERO
    items: int = 0
    mcq: Decimal = ZERO
    descriptive: Decimal = ZERO


def _or_sets(facts: list[MarkFact]) -> dict[tuple[int, str], list[MarkFact]]:
    sets: dict[tuple[int, str], list[MarkFact]] = defaultdict(list)
    for fact in facts:
        if fact.alt_set is not None:
            sets[(fact.slot_id, fact.alt_set)].append(fact)
    return sets


def cells(facts: list[MarkFact]) -> dict[tuple[int, str], Cell]:
    """(chapter id, attempt) -> credited marks. Attributed facts only."""
    out: dict[tuple[int, str], Cell] = defaultdict(Cell)

    def add(chapter: int, attempt: str, marks: Decimal, mcq: bool, either: bool) -> None:
        cell = out[(chapter, attempt)]
        cell.marks += marks
        if either:
            cell.either += marks
        if mcq:
            cell.mcq += marks
        else:
            cell.descriptive += marks

    for fact in facts:
        if fact.alt_set is None and fact.chapter_id is not None:
            add(fact.chapter_id, fact.attempt, fact.marks, fact.mcq, False)
            out[(fact.chapter_id, fact.attempt)].items += 1
    for members in _or_sets(facts).values():
        value = max(m.marks for m in members)
        best = max(members, key=lambda m: m.marks)
        for chapter in {m.chapter_id for m in members if m.chapter_id is not None}:
            add(chapter, best.attempt, value, best.mcq, True)
        for member in members:
            if member.chapter_id is not None:
                out[(member.chapter_id, member.attempt)].items += 1
    return out


def attempt_shares(facts: list[MarkFact]) -> dict[str, dict[int, Decimal]]:
    """attempt -> chapter -> marks, each OR set split evenly across its chapters (for shares)."""
    out: dict[str, dict[int, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for fact in facts:
        if fact.alt_set is None and fact.chapter_id is not None:
            out[fact.attempt][fact.chapter_id] += fact.marks
    for members in _or_sets(facts).values():
        value = max(m.marks for m in members)
        chapters = {m.chapter_id for m in members if m.chapter_id is not None}
        for chapter in chapters:
            out[members[0].attempt][chapter] += value / len(chapters)
    return out


def unattributed(facts: list[MarkFact]) -> Decimal:
    """Marks of leaves without a chapter, OR sets counted once."""
    total = sum((f.marks for f in facts if f.alt_set is None and f.chapter_id is None), ZERO)
    for members in _or_sets(facts).values():
        if all(m.chapter_id is None for m in members):
            total += max(m.marks for m in members)
    return total


def abc_classes(means: dict[int, Decimal]) -> dict[int, AbcClass]:
    """O5: 50 / 30 / 20 of cumulative mean marks."""
    total = sum(means.values(), ZERO)
    ranked = sorted(means, key=lambda c: (-means[c], c))
    classes: dict[int, AbcClass] = {}
    before = ZERO
    for chapter in ranked:
        if total == 0 or means[chapter] == 0:
            classes[chapter] = "C"
        elif before < total * ABC_A:
            classes[chapter] = "A"
        elif before < total * ABC_B:
            classes[chapter] = "B"
        else:
            classes[chapter] = "C"
        before += means[chapter]
    return classes


def trend(values: list[Decimal]) -> Trend | None:
    """Mean of the last 3 attempts against the earlier ones; only when n >= 4."""
    if len(values) < TREND_MIN_N:
        return None
    recent, earlier = values[-3:], values[:-3]
    delta = sum(recent, ZERO) / len(recent) - sum(earlier, ZERO) / len(earlier)
    if delta >= TREND_STEP:
        return "up"
    if delta <= -TREND_STEP:
        return "down"
    return "flat"


def chapter_stats(
    chapters: list[ChapterInput],
    facts: list[MarkFact],
    attempts: list[str],
    skip: dict[tuple[int, str], Decimal],
    comments: dict[int, int],
) -> list[ChapterStats]:
    """Analyses 2, 3 (per chapter), 4, 6 and 7, largest mean first."""
    credit = cells(facts)
    sizes: dict[int, set[Decimal]] = defaultdict(set)
    for fact in facts:
        if fact.chapter_id is not None and fact.marks > 0:
            sizes[fact.chapter_id].add(fact.marks)
    rows: list[tuple[ChapterInput, list[str], list[Decimal]]] = []
    for chapter in chapters:
        cid = chapter.ref.id
        mcq = sum((credit[(cid, a)].mcq for a in attempts if (cid, a) in credit), ZERO)
        descriptive = sum(
            (credit[(cid, a)].descriptive for a in attempts if (cid, a) in credit), ZERO
        )
        mcq_only = mcq > 0 and descriptive == 0
        used = [a for a in attempts if not (mcq_only and a in DESCRIPTIVE_ONLY_ATTEMPTS)]
        values = [credit[(cid, a)].marks if (cid, a) in credit else ZERO for a in used]
        rows.append((chapter, used, values))
    means = {c.ref.id: sum(v, ZERO) / len(v) if v else ZERO for c, _, v in rows}
    classes = abc_classes(means)
    out: list[ChapterStats] = []
    for chapter, used, values in rows:
        cid = chapter.ref.id
        asked_at = [a for a, v in zip(used, values, strict=True) if v > 0]
        last = asked_at[-1] if asked_at else None
        mean = money(means[cid])
        pages = chapter.pages
        out.append(
            ChapterStats(
                chapter=chapter.ref,
                asked=len(asked_at),
                n=len(used),
                mean_marks=mean,
                min_marks=min(values, default=ZERO),
                max_marks=max(values, default=ZERO),
                last_asked=last,
                attempts_since=len(attempts) - 1 - attempts.index(last) if last else None,
                trend=trend(values),
                per_attempt=[
                    ChapterAttempt(
                        attempt=a,
                        marks=credit[(cid, a)].marks if (cid, a) in credit else ZERO,
                        either_marks=credit[(cid, a)].either if (cid, a) in credit else ZERO,
                        items=credit[(cid, a)].items if (cid, a) in credit else 0,
                    )
                    for a in attempts
                ],
                declared=Weightage(
                    section=chapter.section,
                    low=chapter.low,
                    high=chapter.high,
                    share=chapter.share,
                ),
                abc=classes[cid],
                study_pages=pages,
                marks_per_page=money(means[cid] / pages, "0.001") if pages else None,
                type_mix=TypeMix(
                    mcq_marks=sum(
                        (credit[(cid, a)].mcq for a in attempts if (cid, a) in credit), ZERO
                    ),
                    descriptive_marks=sum(
                        (credit[(cid, a)].descriptive for a in attempts if (cid, a) in credit),
                        ZERO,
                    ),
                    part_sizes=sorted(sizes[cid]),
                ),
                skip_risk=[
                    SkipRisk(attempt=a, marks_lost=skip.get((cid, a), ZERO)) for a in attempts
                ],
                comments=comments.get(cid, 0),
            )
        )
    out.sort(key=lambda s: (-s.mean_marks, -s.asked, s.chapter.path))
    return out


def section_shares(
    chapters: list[ChapterInput], facts: list[MarkFact], attempts: list[str]
) -> list[SectionShare]:
    """Analysis 3: observed share per ICAI section against its declared range."""
    shares = attempt_shares(facts)
    sections: dict[str, list[ChapterInput]] = {}
    for chapter in chapters:
        if chapter.section is not None and chapter.low is not None and chapter.high is not None:
            sections.setdefault(chapter.section, []).append(chapter)
    out: list[SectionShare] = []
    for section, members in sections.items():
        ids = {c.ref.id for c in members}
        per_attempt = []
        for attempt in attempts:
            by_chapter = shares.get(attempt, {})
            total = sum(by_chapter.values(), ZERO)
            if total > 0:
                per_attempt.append(100 * sum((by_chapter.get(i, ZERO) for i in ids), ZERO) / total)
        observed = sum(per_attempt, ZERO) / len(per_attempt) if per_attempt else ZERO
        low, high = members[0].low, members[0].high
        assert low is not None and high is not None
        out.append(
            SectionShare(
                section=section,
                low=low,
                high=high,
                observed=money(observed),
                outside=bool(per_attempt) and not (low <= observed <= high),
                chapter_ids=sorted(ids),
            )
        )
    return out


def skip_risk(
    papers: dict[str, tuple[Blueprint, dict[int, Decimal], dict[int, int | None]]],
) -> dict[tuple[int, str], Decimal]:
    """Analysis 7: per (chapter, attempt), the best attainable marks lost without that chapter.

    `papers[attempt] = (blueprint, leaf marks by item id, chapter by item id)`. The blueprint's
    choice groups and OR alternatives are applied optimally, so a chapter a student can route
    around loses nothing.
    """
    out: dict[tuple[int, str], Decimal] = {}
    for attempt, (blueprint, marks, chapter_of) in papers.items():
        best = totals(blueprint, marks)[0]
        for chapter in {c for c in chapter_of.values() if c is not None}:
            without = {i: ZERO if chapter_of.get(i) == chapter else m for i, m in marks.items()}
            lost = best - totals(blueprint, without)[0]
            if lost:
                out[(chapter, attempt)] = lost
    return out
