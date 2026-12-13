"""Examiner's comments: parse, key and link to exam items (lane C; analysis 10).

The comment files are documents of category `suggested_answer`, role `reference` (held as
`excluded`: they hold no items). Their page text is already in `document_page`; Group 1
carries papers 1-3 and Group 2 papers 4-6. Each comment is linked to its exam item when the
number matches an item of that paper and attempt, else it stays at paper level (item null).
"""

from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from castudy.analysis.common import CommentSummary, ExamPaper, exam_papers
from castudy.db.models import Document, DocumentPage, ExaminerComment, Item, SourceItem
from castudy.extract.families.examiner import ParsedComment, ParsedFile, parse_comment_file
from castudy.extract.models import text_sha

GROUP_PAPERS = {1: (1, 2, 3), 2: (4, 5, 6)}


@dataclass(frozen=True)
class CommentFile:
    document_id: int
    attempt: str
    group: int


class ExamIndex:
    """Items of the held exam documents, to find the item a comment number names."""

    def __init__(self, session: Session, documents: dict[tuple[int, str], ExamPaper]) -> None:
        self.documents = documents
        ids = [p.document_id for p in documents.values()]
        rows = session.execute(
            select(
                Item.id, Item.document_id, Item.parent_item_id, Item.number, Item.kind, Item.ordinal
            ).where(Item.document_id.in_(ids))
        ).all()
        self.child: dict[tuple[int | None, int, str], int] = {}
        self.case_scenarios: dict[tuple[int, int], int] = {}  # (document, ordinal) -> item
        for item_id, document_id, parent_id, number, kind, ordinal in rows:
            self.child[(parent_id, document_id, number)] = item_id
            if parent_id is None and kind == "case_scenario":
                self.case_scenarios[(document_id, ordinal)] = item_id

    def match(self, paper: int, attempt: str, comment: ParsedComment) -> tuple[int | None, bool]:
        """(item id, whole path matched). The id is the deepest matched item, or None."""
        exam = self.documents.get((paper, attempt))
        if exam is None or comment.question is None:
            return None, False
        doc = exam.document_id
        if "." in comment.question:  # paper 6: case scenario c, question k
            case, question = comment.question[1:].split(".")
            parent = self.case_scenarios.get((doc, int(case)))
            current = self.child.get((parent, doc, f"Q{question}")) if parent else None
        else:
            current = self.child.get((None, doc, comment.question))
        if current is None:
            return None, False
        for index, label in enumerate(comment.parts):
            last = index == len(comment.parts) - 1
            nxt = None
            if comment.alt and last:
                nxt = self.child.get((current, doc, f"{label} alt"))
            nxt = nxt or self.child.get((current, doc, label))
            if nxt is None:
                return current, False
            current = nxt
        return current, True


def comment_files(session: Session, papers: frozenset[int]) -> list[CommentFile]:
    rows = session.execute(
        select(Document.id, SourceItem.attempt, SourceItem.group_no)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .where(
            SourceItem.category == "suggested_answer",
            SourceItem.role == "reference",
            SourceItem.attempt.is_not(None),
            SourceItem.group_no.in_(GROUP_PAPERS),
        )
        .order_by(SourceItem.attempt, SourceItem.group_no)
    ).all()
    files = []
    for document_id, attempt, group in rows:
        assert attempt is not None and group is not None
        if papers.intersection(GROUP_PAPERS[group]):
            files.append(CommentFile(document_id, attempt, group))
    return files


def parse_file(session: Session, file: CommentFile) -> ParsedFile:
    pages = [
        (page_no, text)
        for page_no, text in session.execute(
            select(DocumentPage.page_no, DocumentPage.text)
            .where(DocumentPage.document_id == file.document_id)
            .order_by(DocumentPage.page_no)
        ).tuples()
    ]
    return parse_comment_file(pages, GROUP_PAPERS[file.group])


def rebuild_comments(session: Session, papers: frozenset[int]) -> dict[int, CommentSummary]:
    """Replace `examiner_comment` rows for `papers`; never commits."""
    session.execute(delete(ExaminerComment).where(ExaminerComment.paper.in_(papers)))
    exams = {(p.paper, p.attempt): p for p in exam_papers(session, papers)}
    index = ExamIndex(session, exams)
    summaries = {paper: CommentSummary() for paper in papers}
    notes: dict[int, list[str]] = {paper: [] for paper in papers}
    for file in comment_files(session, papers):
        parsed = parse_file(session, file)
        for paper in sorted(papers.intersection(GROUP_PAPERS[file.group])):
            summary = summaries[paper]
            summary.files += 1
            _link_paper(session, file, paper, parsed.comments, index, summary, notes[paper])
            if paper not in parsed.papers_found:
                notes[paper].append(f"{file.attempt}: no paper header found in the comment file")
    for paper, found in notes.items():
        summaries[paper].fallbacks = found or None
    session.flush()
    return summaries


def _link_paper(
    session: Session,
    file: CommentFile,
    paper: int,
    comments: list[ParsedComment],
    index: ExamIndex,
    summary: CommentSummary,
    notes: list[str],
) -> None:
    unmatched: list[str] = []
    partial: list[str] = []
    mine = [c for c in comments if c.paper == paper]
    if mine and (paper, file.attempt) not in index.documents:
        notes.append(f"{file.attempt}: no exam items held, every comment is at paper level")
    for comment in mine:
        item_id, whole = index.match(paper, file.attempt, comment)
        session.add(
            ExaminerComment(
                document_id=file.document_id,
                paper=paper,
                attempt=file.attempt,
                number=comment.number,
                item_id=item_id,
                text=comment.text,
                page_start=comment.page_start,
                page_end=comment.page_end,
                topic_phrase=comment.topic_phrase,
            )
        )
        summary.comments += 1
        if item_id is None:
            summary.paper_level += 1
            if comment.number is not None and (paper, file.attempt) in index.documents:
                unmatched.append(comment.number)
        else:
            summary.question_level += 1
            if not whole:
                partial.append(str(comment.number))
    if unmatched:
        notes.append(f"{file.attempt}: no exam item for {', '.join(unmatched)} (paper level)")
    if partial:
        notes.append(f"{file.attempt}: linked to the parent only: {', '.join(partial)}")


def golden_snapshot(session: Session) -> dict[str, dict[str, object]]:
    """Per comment file: structure only (keys, counts, a hash of the parsed text), so the
    expectation committed in `tests/analysis/golden_examiner.json` holds no ICAI text."""
    snapshot: dict[str, dict[str, object]] = {}
    for file in comment_files(session, frozenset(range(1, 7))):
        parsed = parse_file(session, file)
        snapshot[f"{file.attempt}/G{file.group}"] = {
            "pages": parsed.pages,
            "first_page": parsed.first_page,
            "papers": {
                str(paper): {
                    "keys": [c.number or "-" for c in parsed.comments if c.paper == paper],
                    "topics": sum(
                        1 for c in parsed.comments if c.paper == paper and c.topic_phrase
                    ),
                }
                for paper in GROUP_PAPERS[file.group]
            },
            "text_sha": text_sha("\n".join(c.text for c in parsed.comments)),
        }
    return snapshot
