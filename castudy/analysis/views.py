"""Database to response: the slot map, chapter analysis and provision analysis of one paper.

Reads `exam_slot` and `exam_mark` (rebuilt by `caf2 analyse`) and hands the numbers to the
pure rules in `stats`.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis import stats
from castudy.analysis.common import (
    DESCRIPTIVE_ONLY_ATTEMPTS,
    RULE_VERSION,
    ExamPaper,
    exam_papers,
    last_generated_at,
)
from castudy.analysis.stats import ZERO, ChapterInput, MarkFact
from castudy.api.schemas import (
    ChapterAnalysis,
    ChapterMarks,
    ConceptRef,
    ExamAttempt,
    PageSpan,
    ProvisionAnalysis,
    ProvisionStat,
    SlotCell,
    SlotMap,
    SlotRow,
    TopicStat,
)
from castudy.db.models import (
    Concept,
    Document,
    ExaminerComment,
    ExamMark,
    ExamSlot,
    Item,
    ItemCitation,
    SourceItem,
)
from castudy.library.query import concept_ref, document_ref
from castudy.practice import blueprint as bp

P6 = 6  # O4a: multidisciplinary cases, no chapter level
MAX_PROVISIONS = 50
MAX_TOPICS = 30

# O4a: where a P6 case draws from, by `item_citation` key prefix (before the colon).
CITATION_PAPER = {
    "INDAS": 1,
    "AS": 1,
    "SA": 3,
    "SQC": 3,
    "SAE": 3,
    "SRE": 3,
    "SRS": 3,
    "CA2013": 3,
    "IT1961": 4,
    "IT2025": 4,
    "ITR1961": 4,
    "ITR2025": 4,
    "GST": 5,
    "IGST": 5,
    "GSTR": 5,
    "CUS": 5,
    "CTA": 5,
}
# Generic act mentions ("ACT:GST") are not provisions; the keys with a number are.
PROVISION_LABELS = {
    "INDAS": "Ind AS {}",
    "AS": "AS {}",
    "SA": "SA {}",
    "SQC": "SQC {}",
    "SAE": "SAE {}",
    "SRE": "SRE {}",
    "SRS": "SRS {}",
    "CA2013": "Companies Act 2013 s.{}",
    "IT1961": "Income-tax Act 1961 s.{}",
    "IT2025": "Income-tax Act 2025 s.{}",
    "ITR1961": "Income-tax Rules 1962 r.{}",
    "ITR2025": "Income-tax Rules 2026 r.{}",
    "GST": "CGST Act s.{}",
    "IGST": "IGST Act s.{}",
    "GSTR": "GST Rules r.{}",
    "CUS": "Customs Act s.{}",
    "CTA": "Customs Tariff Act s.{}",
}


def provision_label(key: str) -> str:
    prefix, _, number = key.partition(":")
    template = PROVISION_LABELS.get(prefix)
    return template.format(number) if template else key


@dataclass
class PaperData:
    exams: list[ExamPaper]
    attempts: list[ExamAttempt]
    slots: list[ExamSlot]
    facts: list[MarkFact]
    items: dict[int, Item]  # every item of the paper's documents
    generated_at: object

    @property
    def names(self) -> list[str]:
        return [e.attempt for e in self.exams]


def load_paper(db: Session, paper: int) -> PaperData:
    exams = exam_papers(db, frozenset({paper}))
    attempts = []
    for exam in exams:
        document = db.get_one(Document, exam.document_id)
        source = db.get_one(SourceItem, document.source_item_id)
        attempts.append(
            ExamAttempt(
                attempt=exam.attempt,
                document=document_ref(document, source),
                # the missing May 2024 MCQ booklet is a P1-P5 matter; P6 has no MCQs (S1)
                descriptive_only=paper != P6 and exam.attempt in DESCRIPTIVE_ONLY_ATTEMPTS,
            )
        )
    slots = list(
        db.scalars(
            select(ExamSlot)
            .where(ExamSlot.paper == paper)
            .order_by(ExamSlot.attempt, ExamSlot.ordinal)
        )
    )
    facts = [
        MarkFact(
            attempt=slot.attempt,
            slot_id=slot.id,
            item_id=mark.item_id,
            chapter_id=mark.chapter_id,
            marks=mark.marks or ZERO,
            alt_set=mark.alt_set,
            mcq=kind == "mcq",
            concept_id=mark.concept_id,
        )
        for slot, mark, kind in db.execute(
            select(ExamSlot, ExamMark, Item.kind)
            .join(ExamMark, ExamMark.slot_id == ExamSlot.id)
            .join(Item, Item.id == ExamMark.item_id)
            .where(ExamSlot.paper == paper)
            .order_by(ExamSlot.attempt, ExamSlot.ordinal, Item.ordinal)
        ).tuples()
    ]
    items = {
        i.id: i
        for i in db.scalars(
            select(Item).where(Item.document_id.in_([e.document_id for e in exams]))
        )
    }
    return PaperData(exams, attempts, slots, facts, items, last_generated_at(db))


def concept_refs(db: Session, ids: set[int]) -> dict[int, ConceptRef]:
    if not ids:
        return {}
    return {c.id: concept_ref(c) for c in db.scalars(select(Concept).where(Concept.id.in_(ids)))}


# ------------------------------------------------------------------ analysis 1: slot map


def _leaf_ids(data: PaperData) -> set[int]:
    parents = {i.parent_item_id for i in data.items.values() if i.parent_item_id is not None}
    return {i for i in data.items if i not in parents}


def _descendants(data: PaperData) -> dict[int, list[int]]:
    """Slot item id -> every item id under it, itself included."""
    children: dict[int, list[int]] = defaultdict(list)
    for item in data.items.values():
        if item.parent_item_id is not None:
            children[item.parent_item_id].append(item.id)

    def walk(item_id: int) -> list[int]:
        found = [item_id]
        for child in children[item_id]:
            found.extend(walk(child))
        return found

    return {s.item_id: walk(s.item_id) for s in data.slots}


def _derived_marks(exam_bp: bp.Blueprint, leaf_marks: dict[int, Decimal]) -> Decimal | None:
    """Attemptable marks of one slot (choices and OR applied) when the paper prints none."""
    # only this slot carries marks, so a choice group among the slots still selects it
    total = bp.totals(exam_bp, leaf_marks)[0]
    return total or None


def _part_order(label: str) -> tuple[int, str, bool]:
    """Sort key for part labels: length first so "(b)" < "(aa)", then text, "alt" last."""
    base, _, alt = label.partition(" ")
    return (len(base), base, bool(alt))


def slot_map(db: Session, paper: int) -> SlotMap:
    data = load_paper(db, paper)
    under = _descendants(data)
    leaves = _leaf_ids(data)
    unmarked = set(
        db.scalars(
            select(ExamMark.item_id)
            .join(ExamSlot, ExamSlot.id == ExamMark.slot_id)
            .where(ExamSlot.paper == paper, ExamMark.marks.is_(None))
        )
    )
    facts_by_slot: dict[int, list[MarkFact]] = defaultdict(list)
    for fact in data.facts:
        facts_by_slot[fact.slot_id].append(fact)
    needed = {f.chapter_id for f in data.facts if f.chapter_id is not None}
    refs = concept_refs(db, needed)
    citations: dict[int, list[str]] = defaultdict(list)
    if paper == P6:
        for item_id, key in db.execute(
            select(ItemCitation.item_id, ItemCitation.key).where(
                ItemCitation.item_id.in_(list(data.items))
            )
        ).tuples():
            citations[item_id].append(key)
    blueprints = {
        e.attempt: bp.load_blueprint(db, db.get_one(Document, e.document_id)) for e in data.exams
    }
    rows: dict[str, list[SlotCell]] = defaultdict(list)
    ordinals: dict[str, int] = {}
    compulsory: dict[str, bool] = {}
    labels: dict[str, str | None] = {}
    leads: dict[str, Counter[str]] = defaultdict(Counter)
    lead_papers: dict[str, Counter[int]] = defaultdict(Counter)
    for slot in data.slots:
        facts = facts_by_slot[slot.id]
        item = data.items[slot.item_id]
        credited = stats.cells(facts)
        chapters = [
            ChapterMarks(chapter=refs[c], marks=cell.marks, either=cell.either > 0)
            for (c, _), cell in credited.items()
            if c in refs
        ]
        chapters.sort(key=lambda m: (-m.marks, m.chapter.path))
        sources: Counter[int] = Counter()
        for item_id in under[slot.item_id]:
            for key in citations.get(item_id, []):
                target = CITATION_PAPER.get(key.partition(":")[0])
                if target is not None:
                    sources[target] += 1
        leaf_marks = {f.item_id: f.marks for f in facts}
        marks = slot.marks
        # Derive a total only when every leaf is counted and marked: a partial sum (a leaf
        # under review, or one whose printed marks extraction missed) would understate it.
        complete = bool(facts) and not any(f.item_id in unmarked for f in facts)
        complete = complete and not any(
            data.items[c].status == "attention" for c in under[slot.item_id] if c in leaves
        )
        if marks is None and complete:
            marks = _derived_marks(blueprints[slot.attempt], leaf_marks)
        parts = sorted(  # paper order by printed label: "(a)" < "(b)" < "(c)" < "(c) alt"
            (
                data.items[c].number
                for c in under[slot.item_id]
                if data.items[c].parent_item_id == slot.item_id and data.items[c].kind != "mcq"
            ),
            key=_part_order,
        )
        cell = SlotCell(
            attempt=slot.attempt,
            item_id=slot.item_id,
            marks=marks,
            kind=slot.kind,  # type: ignore[arg-type]
            parts=parts,
            choice_group=slot.choice_group,
            has_or=any(f.alt_set is not None for f in facts) or slot.or_group is not None,
            chapters=[] if paper == P6 else chapters,
            source_papers=[p for p, _ in sources.most_common()] if paper == P6 else [],
            # O4: P6 has no chapter level, so nothing is "unattributed" there
            unattributed_marks=ZERO if paper == P6 else stats.unattributed(facts),
            pages=PageSpan(document_id=slot.document_id, start=item.page_start, end=item.page_end),
        )
        rows[slot.number].append(cell)
        ordinals.setdefault(slot.number, slot.ordinal)
        compulsory[slot.number] = compulsory.get(slot.number, True) and slot.choice_group is None
        labels.setdefault(slot.number, slot.choice_group)
        if paper == P6:
            if sources:
                lead_papers[slot.number][sources.most_common(1)[0][0]] += 1
        elif chapters:
            leads[slot.number][chapters[0].chapter.title] += 1
    n = len(data.exams)
    out_rows = [
        SlotRow(
            number=number,
            ordinal=ordinals[number],
            compulsory=compulsory[number],
            cells=cells,
            summary=_summary(
                number, compulsory[number], labels[number], n, leads[number], lead_papers[number]
            ),
        )
        for number, cells in rows.items()
    ]
    out_rows.sort(key=lambda r: (r.ordinal, r.number))
    return SlotMap(
        n=n,
        rule_version=RULE_VERSION,
        generated_at=data.generated_at,  # type: ignore[arg-type]
        paper=paper,
        attempts=data.attempts,
        rows=out_rows,
        not_counted=sum(
            1
            for i in data.items.values()
            if i.status == "attention"
            and i.id in leaves
            and i.document_id in {e.document_id for e in data.exams}
        ),
        unattributed_marks=sum((c.unattributed_marks for r in out_rows for c in r.cells), ZERO),
    )


def set_marks_total(facts: list[MarkFact]) -> Decimal:
    """All marks of `facts`, OR sets counted once."""
    total = sum((f.marks for f in facts if f.alt_set is None), ZERO)
    sets: dict[str, Decimal] = defaultdict(Decimal)
    for fact in facts:
        if fact.alt_set is not None:
            sets[fact.alt_set] = max(sets[fact.alt_set], fact.marks)
    return total + sum(sets.values(), ZERO)


def _summary(
    number: str,
    compulsory: bool,
    choice: str | None,
    n: int,
    chapters: Counter[str],
    papers: Counter[int],
) -> str:
    head = f"{number} (compulsory)" if compulsory else f"{number} ({choice or 'optional'})"
    if papers:
        paper, k = papers.most_common(1)[0]
        return f"{head}: mostly draws on Paper {paper} in {k} of {n}"
    if not chapters:
        return f"{head}: no chapter attributed"
    title, k = chapters.most_common(1)[0]
    return f"{head}: {title} in {k} of {n}"


# ------------------------------------------------------------------ analyses 2-4, 6, 7


def chapter_inputs(db: Session, paper: int, facts: list[MarkFact]) -> list[ChapterInput]:
    chapters = list(
        db.scalars(
            select(Concept)
            .where(
                (Concept.kind == "chapter")
                & (
                    (Concept.paper == paper)
                    | Concept.id.in_({f.chapter_id for f in facts if f.chapter_id})
                )
            )
            .order_by(Concept.paper, Concept.ordinal, Concept.path)
        )
    )
    return [
        ChapterInput(
            ref=concept_ref(c),
            section=c.weightage_section,
            low=c.weightage_low,
            high=c.weightage_high,
            share=c.weightage,
            pages=c.page_end - c.page_start + 1
            if c.page_start is not None and c.page_end is not None
            else None,
        )
        for c in chapters
    ]


def _comment_counts(db: Session, data: PaperData, paper: int) -> dict[int, int]:
    """Examiner's comments per chapter: those on an exam leaf of the chapter or on a question
    or part containing it."""
    commented = Counter(
        item_id
        for item_id in db.scalars(
            select(ExaminerComment.item_id).where(
                ExaminerComment.paper == paper, ExaminerComment.item_id.is_not(None)
            )
        )
    )
    if not commented:
        return {}
    covered: dict[int, set[int]] = defaultdict(set)
    for fact in data.facts:
        if fact.chapter_id is None:
            continue
        item: Item | None = data.items.get(fact.item_id)
        while item is not None:
            covered[fact.chapter_id].add(item.id)
            item = data.items.get(item.parent_item_id) if item.parent_item_id else None
    return {c: sum(commented[i] for i in ids) for c, ids in covered.items()}


def chapter_analysis(db: Session, paper: int) -> ChapterAnalysis:
    data = load_paper(db, paper)
    names = data.names
    leaves = _leaf_ids(data)
    document_ids = {e.document_id for e in data.exams}
    not_counted = sum(
        1
        for i in data.items.values()
        if i.status == "attention" and i.id in leaves and i.document_id in document_ids
    )
    unattributed = stats.unattributed(data.facts)
    common = {
        "n": len(names),
        "rule_version": RULE_VERSION,
        "generated_at": data.generated_at,
        "paper": paper,
        "attempts": data.attempts,
        "abc_rule": stats.ABC_RULE,
        "not_counted": not_counted,
    }
    if paper == P6:
        return ChapterAnalysis(
            chapter_level=False,
            chapters=[],
            sections=[],
            unattributed_marks=ZERO,  # O4: no chapter level
            **common,  # type: ignore[arg-type]
        )
    chapters = chapter_inputs(db, paper, data.facts)
    skip = stats.skip_risk(_blueprints(db, data))
    return ChapterAnalysis(
        chapter_level=True,
        chapters=stats.chapter_stats(
            chapters, data.facts, names, skip, _comment_counts(db, data, paper)
        ),
        sections=stats.section_shares(chapters, data.facts, names),
        unattributed_marks=unattributed,
        **common,  # type: ignore[arg-type]
    )


def _blueprints(
    db: Session, data: PaperData
) -> dict[str, tuple[bp.Blueprint, dict[int, Decimal], dict[int, int | None]]]:
    out: dict[str, tuple[bp.Blueprint, dict[int, Decimal], dict[int, int | None]]] = {}
    for exam in data.exams:
        facts = [f for f in data.facts if f.attempt == exam.attempt]
        out[exam.attempt] = (
            bp.load_blueprint(db, db.get_one(Document, exam.document_id)),
            {f.item_id: f.marks for f in facts},
            {f.item_id: f.chapter_id for f in facts},
        )
    return out


# ------------------------------------------------------------------ analysis 5


def provision_analysis(db: Session, paper: int) -> ProvisionAnalysis:
    data = load_paper(db, paper)
    keys: dict[int, set[str]] = defaultdict(set)
    if data.items:
        for item_id, key in db.execute(
            select(ItemCitation.item_id, ItemCitation.key).where(
                ItemCitation.item_id.in_(list(data.items))
            )
        ).tuples():
            if not key.startswith("ACT:") and key.partition(":")[0] in PROVISION_LABELS:
                keys[item_id].add(key)
    provisions: dict[str, tuple[Decimal, set[str], set[int]]] = defaultdict(
        lambda: (ZERO, set(), set())
    )
    topics: dict[int, tuple[Decimal, set[str], set[int]]] = defaultdict(
        lambda: (ZERO, set(), set())
    )
    for fact in data.facts:
        cited: set[str] = set()
        item: Item | None = data.items.get(fact.item_id)
        while item is not None:
            cited |= keys.get(item.id, set())
            item = data.items.get(item.parent_item_id) if item.parent_item_id else None
        for key in cited:
            marks, attempts, items = provisions[key]
            attempts.add(fact.attempt)
            items.add(fact.item_id)
            provisions[key] = (marks + fact.marks, attempts, items)
        if fact.concept_id is not None:
            marks, attempts, items = topics[fact.concept_id]
            attempts.add(fact.attempt)
            items.add(fact.item_id)
            topics[fact.concept_id] = (marks + fact.marks, attempts, items)
    refs = concept_refs(db, set(topics))
    topic_stats = [
        TopicStat(concept=refs[c], marks=m, attempts=len(a), items=len(i))
        for c, (m, a, i) in topics.items()
        if refs[c].kind in ("unit", "topic")
    ]
    topic_stats.sort(key=lambda t: (-t.marks, t.concept.path))
    provision_stats = [
        ProvisionStat(
            key=key,
            label=provision_label(key),
            marks=m,
            attempts=len(a),
            items=len(i),
            last_asked=max(a),
        )
        for key, (m, a, i) in provisions.items()
    ]
    provision_stats.sort(key=lambda p: (-p.marks, -p.attempts, p.key))
    return ProvisionAnalysis(
        n=len(data.exams),
        rule_version=RULE_VERSION,
        generated_at=data.generated_at,  # type: ignore[arg-type]
        paper=paper,
        provisions=provision_stats[:MAX_PROVISIONS],
        topics=topic_stats[:MAX_TOPICS],
    )
