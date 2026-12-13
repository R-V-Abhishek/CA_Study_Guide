"""Marks at risk (analysis 11): expected marks per chapter weighed against the account's mastery."""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis import stats, views
from castudy.analysis.common import RULE_VERSION, last_generated_at
from castudy.analysis.slots import chapter_lookup
from castudy.api.schemas import ChapterRisk, MarksAtRisk, PaperRisk
from castudy.db.models import Attempt, ItemConcept
from castudy.study import store

PAPERS = range(1, 6)  # P6 has no chapter level (O4a)
SHRINK_K = 5
FIRST_PASS_FLOOR = 0.3
LIMIT = 20
MASTERY_RULE = (
    "Mastery of a chapter is the mean of your latest grade on each item you attempted whose "
    "primary tag lies in the chapter (got 1, partly 0.5, missed 0; an MCQ correct 1, wrong 0), "
    f"multiplied by k / (k + {SHRINK_K}) for the k items attempted. A chapter whose first pass "
    f"is logged counts as at least {FIRST_PASS_FLOOR}. Marks at risk = expected marks (mean "
    "marks per attempt in Papers 1-5) x (1 - mastery). History, not a forecast."
)


def item_score(grade: str | None, correct: bool | None) -> float:
    if correct is not None:
        return 1.0 if correct else 0.0
    return {"got": 1.0, "partly": 0.5}.get(grade or "", 0.0)


def mastery(scores: list[float], first_pass: bool) -> float:
    """Contract 4: shrunk mean of the latest grades; a logged first pass lifts it to 0.3."""
    k = len(scores)
    value = (sum(scores) / k) * k / (k + SHRINK_K) if k else 0.0
    return max(value, FIRST_PASS_FLOOR) if first_pass else value


def chapter_scores(db: Session, account_id: int) -> dict[int, list[float]]:
    """Chapter id -> the latest score of each attempted item whose primary tag is in it."""
    rows = db.execute(
        select(Attempt.item_id, Attempt.grade, Attempt.correct)
        .where(Attempt.account_id == account_id)
        .order_by(Attempt.attempted_at, Attempt.id)
    ).all()
    latest = list({r.item_id: r for r in rows}.values())  # the last grade per item wins
    primary = dict(
        db.execute(
            select(ItemConcept.item_id, ItemConcept.concept_id).where(
                ItemConcept.item_id.in_([r.item_id for r in latest]), ItemConcept.is_primary
            )
        )
        .tuples()
        .all()
    )
    chapter_of = chapter_lookup(db)
    scores: dict[int, list[float]] = defaultdict(list)
    for row in latest:
        concept = primary.get(row.item_id)
        chapter = chapter_of.get(concept) if concept is not None else None
        if chapter is not None:
            scores[chapter].append(item_score(row.grade, row.correct))
    return scores


def first_pass_chapters(db: Session, account_id: int) -> set[int]:
    """Chapters with pass 1 logged on themselves or on every leaf beneath them."""
    ctx = store.load_context(db)
    done = {row.concept_id for row in store.load_log(db, account_id) if row.pass_no == 1}
    found: set[int] = set()
    for concept_id, row in ctx.rows.items():
        if row.kind != "chapter" or concept_id not in ctx.tree.nodes:
            continue
        leaves = ctx.tree.leaves(concept_id)
        if concept_id in done or (leaves and all(leaf in done for leaf in leaves)):
            found.add(concept_id)
    return found


def marks_at_risk(db: Session, account_id: int) -> MarksAtRisk:
    scores = chapter_scores(db, account_id)
    first_pass = first_pass_chapters(db, account_id)
    papers: list[PaperRisk] = []
    chapters: list[ChapterRisk] = []
    n = 0
    for paper in PAPERS:
        data = views.load_paper(db, paper)
        n = max(n, len(data.exams))
        inputs = views.chapter_inputs(db, paper, data.facts)
        rows = stats.chapter_stats(inputs, data.facts, data.names, {}, {})
        expected = Decimal(0)
        covered = Decimal(0)
        for row in rows:
            cid = row.chapter.id
            value = round(mastery(scores.get(cid, []), cid in first_pass), 4)
            expected += row.mean_marks
            covered += row.mean_marks * Decimal(str(value))
            chapters.append(
                ChapterRisk(
                    chapter=row.chapter,
                    expected_marks=row.mean_marks,
                    mastery=value,
                    attempts=len(scores.get(cid, [])),
                    first_pass=cid in first_pass,
                    marks_at_risk=stats.money(row.mean_marks * Decimal(str(round(1 - value, 4)))),
                )
            )
        papers.append(
            PaperRisk(
                paper=paper,
                expected_marks=expected,
                covered_marks=stats.money(covered),
                coverage=round(float(covered / expected), 4) if expected else 0.0,
            )
        )
    ranked = sorted(
        (c for c in chapters if c.expected_marks > 0),
        key=lambda c: (-c.marks_at_risk, c.chapter.path),
    )
    return MarksAtRisk(
        n=n,
        rule_version=RULE_VERSION,
        generated_at=last_generated_at(db),
        papers=papers,
        next=ranked[:LIMIT],
        mastery_rule=MASTERY_RULE,
    )
