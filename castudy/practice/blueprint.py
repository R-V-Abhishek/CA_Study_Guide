"""Mock blueprints (S6): a paper's questions, choice groups and attemptable marks.

A blueprint is built from item rows (or from the composition frozen on a mock session).
The attemptable total mirrors B2's `attemptable_total`: leaves count once, `or_group`
alternatives and `choices` groups count only their best members. A paper is *mockable* when
that total equals the declared `document.max_marks` and every item is published.

Choice groups are flat `Group(parent_item_id, numbers, pick)` rows. In the API they become
`ChoiceGroupOut`: top-level groups list plain numbers, a question's own groups list
`parent_number/child_number` paths.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.api.schemas import ChoiceGroupOut, MockQuestion
from castudy.db.models import Document, Item

ZERO = Decimal(0)
GRADE_FRACTION = {"got": Decimal(1), "partly": Decimal("0.5"), "missed": ZERO}
SECONDS_PER_MARK = 108  # a 100-mark paper in three hours


@dataclass(frozen=True)
class Group:
    parent_item_id: int | None  # None: a top-level group
    numbers: tuple[str, ...]
    pick: int


@dataclass
class Q:
    item_id: int
    number: str
    kind: str
    marks: Decimal | None
    parent_item_id: int | None
    outdated: bool
    published: bool = True
    or_group: str | None = None
    children: list["Q"] = field(default_factory=list)


@dataclass
class Blueprint:
    questions: list[Q]  # every item, parents before their parts, in paper order
    groups: list[Group]
    roots: list[Q]
    by_id: dict[int, Q]

    def selected(self, parent: Q | None, values: dict[int, Decimal]) -> list[Q]:
        """The children of `parent` (the roots when None) whose values count."""
        children = parent.children if parent else self.roots
        parent_id = parent.item_id if parent else None
        explicit = [g for g in self.groups if g.parent_item_id == parent_id]
        in_group = {n for g in explicit for n in g.numbers}
        chosen = [c for c in children if c.number not in in_group and not c.or_group]
        alternatives: dict[str, list[Q]] = defaultdict(list)
        for child in children:
            if child.number not in in_group and child.or_group:
                alternatives[child.or_group].append(child)
        by_number = {c.number: c for c in children}
        for members in alternatives.values():
            chosen.append(max(members, key=lambda c: values[c.item_id]))
        for group in explicit:
            members = [by_number[n] for n in group.numbers if n in by_number]
            chosen.extend(sorted(members, key=lambda c: -values[c.item_id])[: group.pick])
        return chosen


def build(questions: list[Q], groups: list[Group]) -> Blueprint:
    by_id = {q.item_id: q for q in questions}
    roots: list[Q] = []
    for q in questions:
        q.children.clear()  # building twice on one list must not duplicate children
    for q in questions:
        if q.parent_item_id is None:
            roots.append(q)
        else:
            by_id[q.parent_item_id].children.append(q)
    return Blueprint(questions, groups, roots, by_id)


def _tree_value(
    bp: Blueprint, q: Q, leaf: dict[int, Decimal], memo: dict[int, Decimal], declared: bool
) -> Decimal:
    """Value of `q` given each leaf's value (marks for the maximum, awarded for a score)."""
    if q.item_id in memo:
        return memo[q.item_id]
    if not q.children:
        value = leaf.get(q.item_id, ZERO)
    else:
        for child in q.children:
            _tree_value(bp, child, leaf, memo, declared)
        value = sum((memo[c.item_id] for c in bp.selected(q, memo)), ZERO)
        if declared and not value:  # B2: a parent may declare its own total
            value = q.marks or ZERO
    memo[q.item_id] = value
    return value


def totals(
    bp: Blueprint, leaf: dict[int, Decimal], declared: bool = False
) -> tuple[Decimal, set[int]]:
    """(total, ids of leaves that count) with `leaf` giving each leaf's value."""
    memo: dict[int, Decimal] = {}
    for root in bp.roots:
        _tree_value(bp, root, leaf, memo, declared)
    total = sum((memo[q.item_id] for q in bp.selected(None, memo)), ZERO)
    counted: set[int] = set()

    def collect(q: Q) -> None:
        if not q.children:
            counted.add(q.item_id)
            return
        for child in bp.selected(q, memo):
            collect(child)

    for root in bp.selected(None, memo):
        collect(root)
    return total, counted


def attemptable_marks(bp: Blueprint) -> Decimal:
    leaf = {q.item_id: q.marks or ZERO for q in bp.questions if not q.children}
    return totals(bp, leaf, declared=True)[0]


def _rows(db: Session, document_ids: list[int]) -> dict[int, list[Any]]:
    stmt = (
        select(
            Item.id,
            Item.parent_item_id,
            Item.number,
            Item.kind,
            Item.marks,
            Item.outdated,
            Item.status,
            Item.blocks.op("->>")("or_group"),
            Item.blocks.op("->")("choices"),
            Item.document_id,
        )
        .where(Item.document_id.in_(document_ids))
        .order_by(Item.parent_item_id.nulls_first(), Item.ordinal, Item.id)
    )
    found: dict[int, list[Any]] = defaultdict(list)
    for row in db.execute(stmt):
        found[row[-1]].append(row[:-1])
    return found


def load_blueprint(db: Session, document: Document) -> Blueprint:
    return from_rows(_rows(db, [document.id]).get(document.id, []), document.choices)


def mockable_ids(db: Session, documents: list[Document]) -> set[int]:
    """Ids of the documents whose blueprint reconciles to their declared maximum."""
    candidates = [d for d in documents if d.max_marks is not None]
    rows = _rows(db, [d.id for d in candidates]) if candidates else {}
    return {
        d.id for d in candidates if d.id in rows and reconciles(from_rows(rows[d.id], d.choices), d)
    }


def from_rows(rows: Any, top_choices: list[Any]) -> Blueprint:
    questions: dict[int, Q] = {}
    pending: list[tuple[int | None, Any]] = []
    for item_id, parent, number, kind, marks, outdated, status, or_group, choices in rows:
        questions[item_id] = Q(
            item_id, number, kind, marks, parent, outdated, status == "published", or_group
        )
        if choices:
            pending.append((item_id, choices))
    ordered = _paper_order(list(questions.values()))
    groups = [Group(None, tuple(g["numbers"]), g["pick"]) for g in top_choices or []]
    for item_id, choices in pending:
        groups.extend(Group(item_id, tuple(g["numbers"]), g["pick"]) for g in choices)
    return build(ordered, groups)


def _paper_order(questions: list[Q]) -> list[Q]:
    """Parents before parts; siblings keep their input (ordinal) order."""
    children: dict[int | None, list[Q]] = defaultdict(list)
    for q in questions:
        children[q.parent_item_id].append(q)
    out: list[Q] = []

    def visit(parent: int | None) -> None:
        for q in children.get(parent, ()):
            out.append(q)
            visit(q.item_id)

    visit(None)
    return out


def reconciles(bp: Blueprint, document: Document) -> bool:
    return (
        document.max_marks is not None
        and bool(bp.questions)
        and all(q.published for q in bp.questions)
        and attemptable_marks(bp) == document.max_marks
    )


# ------------------------------------------------------------------ frozen composition


def freeze(bp: Blueprint) -> dict[str, Any]:
    return {
        "questions": [
            {
                "item_id": q.item_id,
                "number": q.number,
                "kind": q.kind,
                "marks": str(q.marks) if q.marks is not None else None,
                "parent_item_id": q.parent_item_id,
                "outdated": q.outdated,
                "or_group": q.or_group,
            }
            for q in bp.questions
        ],
        "groups": [
            {"parent_item_id": g.parent_item_id, "numbers": list(g.numbers), "pick": g.pick}
            for g in bp.groups
        ],
    }


def thaw(composition: dict[str, Any]) -> Blueprint:
    questions = [
        Q(
            item_id=q["item_id"],
            number=q["number"],
            kind=q["kind"],
            marks=Decimal(q["marks"]) if q["marks"] is not None else None,
            parent_item_id=q["parent_item_id"],
            outdated=q["outdated"],
            or_group=q["or_group"],
        )
        for q in composition["questions"]
    ]
    groups = [
        Group(g["parent_item_id"], tuple(g["numbers"]), g["pick"]) for g in composition["groups"]
    ]
    return build(questions, groups)


def question_models(bp: Blueprint) -> list[MockQuestion]:
    return [
        MockQuestion(
            item_id=q.item_id,
            number=q.number,
            kind=q.kind,  # type: ignore[arg-type]
            marks=q.marks,
            parent_item_id=q.parent_item_id,
            outdated=q.outdated,
        )
        for q in bp.questions
    ]


def group_models(bp: Blueprint) -> list[ChoiceGroupOut]:
    out: list[ChoiceGroupOut] = []
    for g in bp.groups:
        prefix = f"{bp.by_id[g.parent_item_id].number}/" if g.parent_item_id else ""
        out.append(ChoiceGroupOut(numbers=[prefix + n for n in g.numbers], pick=g.pick))
    for parent in [None, *[q.item_id for q in bp.questions]]:
        siblings = bp.roots if parent is None else bp.by_id[parent].children
        alternatives: dict[str, list[str]] = defaultdict(list)
        for child in siblings:
            if child.or_group:
                alternatives[child.or_group].append(child.number)
        prefix = f"{bp.by_id[parent].number}/" if parent else ""
        out.extend(
            ChoiceGroupOut(numbers=[prefix + n for n in numbers], pick=1)
            for numbers in alternatives.values()
            if len(numbers) > 1
        )
    return out


def score(bp: Blueprint, awarded: dict[int, Decimal]) -> tuple[Decimal, set[int]]:
    return totals(bp, awarded)
