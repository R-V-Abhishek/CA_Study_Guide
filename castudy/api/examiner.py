"""Examiner's comments (A1 lane C). Signatures frozen (L0)."""

from collections.abc import Iterable

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.analysis.common import RULE_VERSION, last_generated_at
from castudy.api.analysis import PaperNo
from castudy.api.deps import CurrentAccount, Db
from castudy.api.problems import not_found
from castudy.api.schemas import ExaminerCommentOut, ExaminerComments, PageSpan
from castudy.db.models import ExaminerComment, ExamMark, Item, ItemLink

router = APIRouter(tags=["analysis"])


class QuestionTree:
    """Parent links of the items of some documents: the items in one question's family."""

    def __init__(self, db: Session, document_ids: Iterable[int]) -> None:
        self.parent: dict[int, int | None] = {}
        self.children: dict[int, list[int]] = {}
        rows = db.execute(
            select(Item.id, Item.parent_item_id).where(Item.document_id.in_(set(document_ids)))
        ).tuples()
        for item_id, parent_id in rows:
            self.parent[item_id] = parent_id
            if parent_id is not None:
                self.children.setdefault(parent_id, []).append(item_id)

    def family(self, item_id: int) -> set[int]:
        """The item, its ancestors and its descendants (not its siblings)."""
        out = {item_id}
        parent = self.parent.get(item_id)
        while parent is not None and parent not in out:
            out.add(parent)
            parent = self.parent.get(parent)
        stack = [item_id]
        while stack:
            for child in self.children.get(stack.pop(), []):
                if child not in out:
                    out.add(child)
                    stack.append(child)
        return out


def _out(comment: ExaminerComment, via: int | None = None) -> ExaminerCommentOut:
    return ExaminerCommentOut(
        id=comment.id,
        attempt=comment.attempt,
        paper=comment.paper,
        number=comment.number,
        item_id=comment.item_id,
        via_item_id=via,
        text=comment.text,
        topic_phrase=comment.topic_phrase,
        pages=PageSpan(
            document_id=comment.document_id, start=comment.page_start, end=comment.page_end
        ),
    )


def _order(comment: ExaminerCommentOut) -> tuple[int, int, int, int]:
    """Newest attempt first, then paper and page."""
    return (-int(comment.attempt.replace("-", "")), comment.paper, comment.pages.start, comment.id)


@router.get("/items/{item_id}/examiner-comments", response_model=ExaminerComments)
def item_examiner_comments(item_id: int, db: Db, account: CurrentAccount) -> ExaminerComments:
    """Comments on this exam item, or on the exam items it was "asked in" (score >= 0.3)."""
    item = db.get(Item, item_id)
    if item is None:
        raise not_found("item", item_id)
    asked_in = db.scalars(
        select(ItemLink.other_item_id)
        .where(ItemLink.item_id == item_id, ItemLink.kind == "asked_in_exam")
        .order_by(ItemLink.score.desc(), ItemLink.other_item_id)
    ).all()
    documents = {item.document_id}
    documents.update(
        db.scalars(select(Item.document_id).where(Item.id.in_(asked_in))) if asked_in else ()
    )
    tree = QuestionTree(db, documents)
    wanted: dict[int, int | None] = {i: None for i in tree.family(item_id)}  # item -> via
    for exam_item in asked_in:
        for related in tree.family(exam_item):
            wanted.setdefault(related, exam_item)
    comments = db.scalars(select(ExaminerComment).where(ExaminerComment.item_id.in_(wanted)))
    out = sorted(
        (_out(c, wanted[c.item_id] if c.item_id is not None else None) for c in comments),
        key=_order,
    )
    return ExaminerComments(
        item_id=item_id,
        comments=out,
        n=len({c.attempt for c in out}),
        rule_version=RULE_VERSION,
        generated_at=last_generated_at(db),
    )


@router.get("/analysis/papers/{paper}/comments", response_model=ExaminerComments)
def paper_examiner_comments(
    paper: PaperNo, db: Db, account: CurrentAccount, chapter: int | None = None
) -> ExaminerComments:
    """A paper's comments, optionally only those on one chapter's items ("common mistakes")."""
    comments = list(
        db.scalars(
            select(ExaminerComment)
            .where(ExaminerComment.paper == paper)
            .order_by(
                ExaminerComment.attempt.desc(), ExaminerComment.page_start, ExaminerComment.id
            )
        )
    )
    attempts = {c.attempt for c in comments}
    if chapter is not None:
        marked = set(db.scalars(select(ExamMark.item_id).where(ExamMark.chapter_id == chapter)))
        linked = [c for c in comments if c.item_id is not None]
        documents = db.scalars(
            select(Item.document_id).where(Item.id.in_({c.item_id for c in linked}))
        )
        tree = QuestionTree(db, documents)
        comments = [c for c in linked if c.item_id is not None and tree.family(c.item_id) & marked]
    return ExaminerComments(
        item_id=None,
        comments=[_out(c) for c in comments],
        n=len(attempts),
        rule_version=RULE_VERSION,
        generated_at=last_generated_at(db),
    )
