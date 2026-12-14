"""One paper's concept tree with item counts and the account's progress (GET /concepts/tree)."""

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from castudy.api.schemas import ConceptNode, PassProgress, Weightage
from castudy.db.models import Concept, Item, ItemConcept, Sheet, StudyLog
from castudy.study.tree import PASSES, Node, StudyTree, leaf_progress


@dataclass
class PaperTree:
    rows: dict[int, Concept]
    tree: StudyTree
    nodes: dict[int, ConceptNode]  # in `order`
    order: list[int]  # depth first, printed order
    edition: str


def _weightage(row: Concept) -> Weightage | None:
    if row.kind != "chapter" or row.weightage is None:
        return None
    return Weightage(
        section=row.weightage_section,
        low=row.weightage_low,
        high=row.weightage_high,
        share=row.weightage,
    )


def load_paper_tree(db: Session, account_id: int, paper: int) -> PaperTree | None:
    rows = {c.id: c for c in db.scalars(select(Concept).where(Concept.paper == paper))}
    if not rows:
        return None
    tree = StudyTree.build(
        Node(
            id=c.id,
            parent_id=c.parent_id,
            path=c.path,
            paper=c.paper,
            ordinal=c.ordinal,
            pages=(c.page_end - c.page_start + 1) if c.page_start and c.page_end else 0,
        )
        for c in rows.values()
    )
    counts = dict(
        db.execute(
            select(ItemConcept.concept_id, func.count())
            .join(Item, Item.id == ItemConcept.item_id)
            .where(ItemConcept.is_primary.is_(True), Item.status == "published")
            .where(ItemConcept.concept_id.in_(list(rows)))
            .group_by(ItemConcept.concept_id)
        ).all()
    )
    subtotal: dict[int, int] = defaultdict(int)
    for node_id in rows:
        own = counts.get(node_id, 0)
        subtotal[node_id] += own
        for ancestor in tree.ancestors(node_id):
            subtotal[ancestor] += own
    done = db.execute(
        select(StudyLog.concept_id, StudyLog.pass_no).where(
            StudyLog.account_id == account_id, StudyLog.concept_id.in_(list(rows))
        )
    ).all()
    progress = leaf_progress(tree, done)
    order = list(tree.walk())
    sheet_ids = {
        concept_id: sheet_id
        for concept_id, sheet_id in db.execute(
            select(Sheet.concept_id, Sheet.id).where(
                Sheet.status == "published", Sheet.concept_id.in_(list(rows))
            )
        )
    }
    nodes = {
        node_id: ConceptNode(
            id=c.id,
            parent_id=c.parent_id,
            path=c.path,
            kind=c.kind,  # type: ignore[arg-type]
            title=c.title,
            ordinal=c.ordinal,
            depth=c.depth,
            paper=c.paper,
            document_id=c.document_id,
            page_start=c.page_start,
            page_end=c.page_end,
            weightage=_weightage(c),
            items=subtotal.get(c.id, 0),
            progress=[
                PassProgress(pass_no=p, done=progress[c.id][p][0], total=progress[c.id][p][1])  # type: ignore[arg-type]
                for p in PASSES
            ],
            sheet_id=sheet_ids.get(c.id),
        )
        for node_id in order
        for c in (rows[node_id],)
    }
    return PaperTree(rows, tree, nodes, order, edition=next(iter(rows.values())).edition)
