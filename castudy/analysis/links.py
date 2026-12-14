"""Exam <-> practice links by 5-word shingles (lane B; analyses 8 and 9).

Method (S3): lower-case words, numbers masked to "#", 5-word shingles, Jaccard similarity,
same paper only. `item_link.item_id` is the practice item (or the later exam item) and
`other_item_id` the exam question it reproduces.

Rules:
- A link needs a score of at least `SIMILAR_MIN`; from `STRONG_MIN` it is `asked_in_exam`
  (practice item) or `repeat_of` (a later exam item repeating an earlier one).
- Strong links are all kept: one practice question may reproduce several exams.
- A weak (`similar`) link is kept only for the single best match, and only when the item has
  no strong link, so a badge never shows both.
"""

import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.orm import Session, aliased

from castudy.analysis.common import LINK_METHOD, LinkSummary, exam_papers
from castudy.db.models import Document, Item, ItemLink, SourceItem

SHINGLE_WORDS = 5
MIN_CHARS = 120  # shorter question text carries too few shingles to compare
STRONG_MIN = 0.3  # "asked in exam" / "repeat of" (precision recorded in A1-links-eval.md)
SIMILAR_MIN = 0.15
BOILERPLATE_POSTINGS = 300  # a shingle in more exam items than this is a stock phrase
MIN_SHARED = 2  # shared shingles before the exact Jaccard is computed
PRACTICE_CATEGORIES = ("rtp", "mtp", "study_material", "case_scenario", "ibs_case_digest")

_WORD = re.compile(r"[a-z]+|\d+(?:[.,]\d+)*")


def shingles(text: str) -> frozenset[str]:
    """5-word shingles of the lower-cased text, each number masked to "#"."""
    tokens = ["#" if t[0].isdigit() else t for t in _WORD.findall(text.lower())]
    if not tokens:
        return frozenset()
    return frozenset(
        " ".join(tokens[i : i + SHINGLE_WORDS])
        for i in range(max(1, len(tokens) - SHINGLE_WORDS + 1))
    )


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    union = len(a | b)
    return len(a & b) / union if union else 0.0


@dataclass(frozen=True)
class _Entry:
    item_id: int
    paper: int
    attempt: str | None
    exam: bool
    shingles: frozenset[str]


def _leaves(session: Session, category_filter: ColumnElement[bool], *, exam: bool) -> list[_Entry]:
    """Published leaves with enough text, from the documents `category_filter` selects."""
    child = aliased(Item)
    query = (
        select(Item.id, Item.question_text, SourceItem.paper, SourceItem.attempt)
        .join(Document, Document.id == Item.document_id)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .where(
            category_filter,
            Item.status == "published",
            SourceItem.paper.is_not(None),
            ~select(child.id).where(child.parent_item_id == Item.id).exists(),
        )
    )
    out = []
    for item_id, text, paper, attempt in session.execute(query):
        assert paper is not None
        if len(text) >= MIN_CHARS:
            out.append(_Entry(item_id, paper, attempt, exam, shingles(text)))
    return out


def rebuild_links(session: Session, papers: frozenset[int]) -> dict[int, LinkSummary]:
    """Replace `item_link` rows whose exam item belongs to `papers`; never commits."""
    exams = exam_papers(session, papers)
    summaries: dict[int, LinkSummary] = {paper: LinkSummary() for paper in {e.paper for e in exams}}
    if not exams:
        return summaries
    exam_docs = [e.document_id for e in exams]
    exam_ids = select(Item.id).where(Item.document_id.in_(exam_docs))
    session.execute(delete(ItemLink).where(ItemLink.other_item_id.in_(exam_ids)))

    exam_items = _leaves(session, Item.document_id.in_(exam_docs), exam=True)
    practice = _leaves(session, SourceItem.category.in_(PRACTICE_CATEGORIES), exam=False)
    practice = [p for p in practice if p.paper in summaries]

    index: dict[tuple[int, str], list[int]] = defaultdict(list)
    for k, entry in enumerate(exam_items):
        for shingle in entry.shingles:
            index[entry.paper, shingle].append(k)

    # candidates: (item_id, exam item_id, exam paper, score, is_exam_pair)
    scored: dict[int, list[tuple[float, int, int, bool]]] = defaultdict(list)
    for entry in [*practice, *exam_items]:
        counts: dict[int, int] = defaultdict(int)
        for shingle in entry.shingles:
            postings = index.get((entry.paper, shingle), ())
            if len(postings) > BOILERPLATE_POSTINGS:
                continue
            for k in postings:
                counts[k] += 1
        for k, shared in counts.items():
            other = exam_items[k]
            if other.item_id == entry.item_id or shared < MIN_SHARED:
                continue
            if entry.exam and not (
                entry.attempt and other.attempt and other.attempt < entry.attempt
            ):
                continue  # only earlier exams are sources for an exam question
            score = jaccard(entry.shingles, other.shingles)
            if score >= SIMILAR_MIN:
                scored[entry.item_id].append((score, other.item_id, entry.paper, entry.exam))

    for item_id, found in scored.items():
        found.sort(reverse=True)
        strong = [f for f in found if f[0] >= STRONG_MIN]
        for score, other_id, paper, is_exam in strong if strong else found[:1]:
            kind = "similar" if score < STRONG_MIN else "repeat_of" if is_exam else "asked_in_exam"
            session.add(
                ItemLink(
                    item_id=item_id,
                    other_item_id=other_id,
                    kind=kind,
                    score=round(score, 4),
                    method=LINK_METHOD,
                )
            )
            summary = summaries[paper]
            setattr(summary, kind, getattr(summary, kind) + 1)
    session.flush()
    return summaries
