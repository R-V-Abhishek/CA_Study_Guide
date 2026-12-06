"""Weak areas: attempt results rolled up from the item's primary concept to its chapter.

Score per attempt (owner decision O5): MCQ correct 1, wrong 0; self-grade got 1, partly 0.5,
missed 0. A concept's score is the mean. Roll-up target: the nearest chapter at or above the
concept, else the nearest unit, else the concept itself.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Aggregate:
    concept_id: int
    attempts: int
    score_sum: float
    got: int  # includes correct MCQs
    partly: int
    missed: int  # includes wrong MCQs
    last_attempted: datetime


def rollup_target(concept_id: int, parents: dict[int, int | None], kinds: dict[int, str]) -> int:
    chain = [concept_id]
    while (parent := parents.get(chain[-1])) is not None:
        chain.append(parent)
    for kind in ("chapter", "unit"):
        for node in chain:
            if kinds.get(node) == kind:
                return node
    return concept_id


def weakest(
    aggregates: list[Aggregate],
    parents: dict[int, int | None],
    kinds: dict[int, str],
    papers: dict[int, int],
    paper: int | None,
    limit: int,
) -> list[Aggregate]:
    """Aggregates keyed by their roll-up target (`concept_id`), weakest first."""
    merged: dict[int, Aggregate] = {}
    for agg in aggregates:
        target = rollup_target(agg.concept_id, parents, kinds)
        if paper is not None and papers.get(target) != paper:
            continue
        old = merged.get(target)
        merged[target] = Aggregate(
            target,
            agg.attempts + (old.attempts if old else 0),
            agg.score_sum + (old.score_sum if old else 0.0),
            agg.got + (old.got if old else 0),
            agg.partly + (old.partly if old else 0),
            agg.missed + (old.missed if old else 0),
            max(agg.last_attempted, old.last_attempted) if old else agg.last_attempted,
        )
    ranked = sorted(
        merged.values(), key=lambda a: (a.score_sum / a.attempts, -a.attempts, a.concept_id)
    )
    return ranked[:limit]
