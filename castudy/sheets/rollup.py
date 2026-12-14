"""Unit-level exam rollup (R1 S4, O2): which exam marks belong to which study unit.

A1 attributes marks to a leaf's primary concept and its chapter. A sheet is per unit, so a
mark must be resolved to a unit. A mark whose leaf is tagged at or below a unit belongs to that
unit. A leaf tagged only at chapter level is resolved, in order, by:

1. the chapter itself, when it has no units or exactly one (the chapter is the sheet's unit);
2. a unique `INDAS:<n>` citation key of the question (or a parent) naming exactly one unit;
3. the examiner's-comment topic phrase of the question (or a parent) naming exactly one unit;
4. a manual tag (`item_concept.method = 'manual'`, also non-primary) below the chapter.

A mark no rung resolves stays at chapter level: a unit whose chapter holds such marks and that
has none of its own reports `resolved_to_unit = False` and shows the chapter's strip (O2b).
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis import stats
from castudy.analysis.stats import ZERO, MarkFact
from castudy.analysis.views import PaperData, load_paper, set_marks_total
from castudy.api.schemas import ExamQuestionRef, ExamStrip, SheetWeightage
from castudy.db.models import Concept, ExaminerComment, ItemCitation, ItemConcept

INDAS = re.compile(r"\bind\s*as\s*(\d+)\b", re.IGNORECASE)
INDAS_KEY = re.compile(r"^INDAS:(\d+)$")
RUNGS = ("tag", "sole_unit", "citation", "comment", "manual", "unresolved")


@dataclass(frozen=True)
class ResolvedMark:
    fact: MarkFact
    anchor_id: int | None  # the unit (or a unit-less chapter) the mark belongs to
    tag_id: int | None  # the leaf's own tag when it sits below the chapter, for sections
    rung: str  # one of RUNGS


def _ind_as_number(title: str) -> int | None:
    found = INDAS.search(title)
    return int(found.group(1)) if found else None


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


@dataclass
class PaperRollup:
    paper: int
    data: PaperData
    rows: dict[int, Concept]
    marks: list[ResolvedMark]
    slot_numbers: dict[int, str]  # slot id -> "Q4"
    n: int = field(init=False)

    def __post_init__(self) -> None:
        self.n = len(self.data.exams)

    def under(self, concept: Concept) -> set[int]:
        """The concept ids at or below `concept`."""
        prefix = concept.path + "/"
        return {c.id for c in self.rows.values() if c.id == concept.id or c.path.startswith(prefix)}

    def chapter_of(self, concept: Concept) -> Concept | None:
        current: Concept | None = concept
        while current is not None and current.kind != "chapter":
            current = self.rows.get(current.parent_id) if current.parent_id else None
        return current

    def for_concept(self, concept: Concept) -> "UnitRollup":
        """The marks behind one sheet concept (a unit, or a chapter sheet)."""
        chapter = self.chapter_of(concept)
        if concept.kind == "chapter":
            own = [m for m in self.marks if m.fact.chapter_id == concept.id]
            return UnitRollup(concept, chapter, own, own, True)
        inside = self.under(concept)
        own = [m for m in self.marks if m.anchor_id == concept.id or m.tag_id in inside]
        in_chapter = [m for m in self.marks if chapter and m.fact.chapter_id == chapter.id]
        loose = [m for m in in_chapter if m.rung == "unresolved"]
        if own or not loose:
            return UnitRollup(concept, chapter, own, in_chapter, True)
        return UnitRollup(concept, chapter, in_chapter, in_chapter, False)  # O2b fallback

    def weightage(self, chapter: Concept | None) -> SheetWeightage | None:
        if chapter is None or chapter.weightage_section is None:
            return None
        shares = stats.attempt_shares(self.data.facts)
        observed = [
            100 * by_chapter.get(chapter.id, ZERO) / total
            for by_chapter in shares.values()
            if (total := sum(by_chapter.values(), ZERO)) > 0
        ]
        mean = stats.money(sum(observed, ZERO) / len(observed)) if observed else None
        return SheetWeightage(
            section=chapter.weightage_section,
            low=chapter.weightage_low,
            high=chapter.weightage_high,
            observed_share=mean,
            n=self.n,
        )


@dataclass
class UnitRollup:
    concept: Concept
    chapter: Concept | None
    marks: list[ResolvedMark]  # what the strip counts
    chapter_marks: list[ResolvedMark]
    resolved_to_unit: bool

    @property
    def facts(self) -> list[MarkFact]:
        return [m.fact for m in self.marks]


def load_rollup(db: Session, paper: int) -> PaperRollup:
    data = load_paper(db, paper)
    rows = {c.id: c for c in db.scalars(select(Concept).where(Concept.paper == paper))}
    units: dict[int, list[Concept]] = defaultdict(list)  # chapter id -> its units
    for c in rows.values():
        if c.kind == "unit" and c.parent_id is not None:
            units[c.parent_id].append(c)

    leaves = {f.item_id for f in data.facts}
    ancestry: dict[int, list[int]] = {}  # leaf item -> itself and its parents
    for leaf in leaves:
        chain, current = [], data.items.get(leaf)
        while current is not None:
            chain.append(current.id)
            current = data.items.get(current.parent_item_id) if current.parent_item_id else None
        ancestry[leaf] = chain
    every = {i for chain in ancestry.values() for i in chain}
    keys: dict[int, set[str]] = defaultdict(set)
    for item_id, key in db.execute(
        select(ItemCitation.item_id, ItemCitation.key).where(ItemCitation.item_id.in_(every))
    ):
        keys[item_id].add(key)
    phrases: dict[int, set[str]] = defaultdict(set)
    for commented, phrase in db.execute(
        select(ExaminerComment.item_id, ExaminerComment.topic_phrase).where(
            ExaminerComment.item_id.in_(every), ExaminerComment.topic_phrase.is_not(None)
        )
    ):
        if commented is not None and phrase:
            phrases[commented].add(phrase)
    manual: dict[int, set[int]] = defaultdict(set)
    for item_id, concept_id in db.execute(
        select(ItemConcept.item_id, ItemConcept.concept_id).where(
            ItemConcept.item_id.in_(leaves), ItemConcept.method == "manual"
        )
    ):
        manual[item_id].add(concept_id)

    def unit_of(concept_id: int, chapter: Concept) -> int | None:
        """The unit of `chapter` containing a concept (itself if it is that unit)."""
        current: Concept | None = rows.get(concept_id)
        while current is not None and current.id != chapter.id:
            if current.kind == "unit" and current.parent_id == chapter.id:
                return current.id
            current = rows.get(current.parent_id) if current.parent_id else None
        return None

    def sole(found: set[int | None]) -> int | None:
        real = {u for u in found if u is not None}
        return next(iter(real)) if len(real) == 1 else None

    def resolve(fact: MarkFact) -> ResolvedMark:
        tag = rows.get(fact.concept_id) if fact.concept_id else None
        chapter = rows.get(fact.chapter_id) if fact.chapter_id else None
        if chapter is None:
            return ResolvedMark(fact, None, None, "unresolved")
        chapter_units = units.get(chapter.id, [])
        if tag is not None and tag.id != chapter.id:  # rung 1: tagged below the chapter
            unit = unit_of(tag.id, chapter)
            return ResolvedMark(fact, unit or chapter.id, tag.id, "tag")
        if len(chapter_units) <= 1:  # the chapter is its own unit, or holds just one
            return ResolvedMark(
                fact, chapter_units[0].id if chapter_units else chapter.id, None, "sole_unit"
            )
        chain = ancestry.get(fact.item_id, [fact.item_id])
        by_number = {n: u.id for u in chapter_units if (n := _ind_as_number(u.title)) is not None}
        cited = {
            by_number.get(int(m.group(1)))
            for item_id in chain
            for key in keys.get(item_id, ())
            if (m := INDAS_KEY.match(key)) and int(m.group(1)) in by_number
        }
        if (unit := sole(cited)) is not None:
            return ResolvedMark(fact, unit, None, "citation")
        named: set[int | None] = set()
        for item_id in chain:
            for phrase in phrases.get(item_id, ()):
                if (number := _ind_as_number(phrase)) is not None:
                    named.add(by_number.get(number))
                else:
                    wanted = _norm(phrase)
                    named |= {u.id for u in chapter_units if wanted and wanted in _norm(u.title)}
        if (unit := sole(named)) is not None:
            return ResolvedMark(fact, unit, None, "comment")
        tagged = {unit_of(c, chapter) for c in manual.get(fact.item_id, ())}
        if (unit := sole(tagged)) is not None:
            return ResolvedMark(fact, unit, None, "manual")
        return ResolvedMark(fact, None, None, "unresolved")

    return PaperRollup(
        paper=paper,
        data=data,
        rows=rows,
        marks=[resolve(f) for f in data.facts],
        slot_numbers={s.id: s.number for s in data.slots},
    )


def question_labels(data: PaperData, slot_numbers: dict[int, str]) -> dict[int, str]:
    """Item id -> printed label with its parents ("Q4(b)", "Q5(c) alt")."""
    slot_of = {f.item_id: f.slot_id for f in data.facts}
    labels: dict[int, str] = {}
    for item_id, slot_id in slot_of.items():
        parts: list[str] = []
        current = data.items.get(item_id)
        while current is not None and current.parent_item_id is not None:
            parts.append(current.number)
            current = data.items.get(current.parent_item_id)
        head = slot_numbers.get(slot_id) or (current.number if current else "")
        labels[item_id] = head + "".join(
            (p if p.startswith("(") else f" {p}") for p in reversed(parts)
        )
    return labels


def build_strip(rollup: PaperRollup, marks: list[ResolvedMark]) -> ExamStrip:
    """The exam strip of a set of marks: attempts asking, marks (OR sets once), questions."""
    facts = [m.fact for m in marks]
    labels = question_labels(rollup.data, rollup.slot_numbers)
    ordered = sorted(sorted(facts, key=lambda f: f.item_id), key=lambda f: f.attempt, reverse=True)
    return ExamStrip(
        attempts=len({f.attempt for f in facts}),
        of_attempts=rollup.n,
        marks=set_marks_total(facts) if facts else Decimal(0),
        questions=[
            ExamQuestionRef(
                item_id=f.item_id, attempt=f.attempt, label=labels[f.item_id], marks=f.marks
            )
            for f in ordered
        ],
    )


def resolution_report(rollup: PaperRollup) -> dict[str, Decimal]:
    """Marks per resolution rung (OR sets counted by their facts), for the exit-criterion check."""
    out: dict[str, Decimal] = {rung: ZERO for rung in RUNGS}
    for m in rollup.marks:
        out[m.rung] += m.fact.marks
    return out
