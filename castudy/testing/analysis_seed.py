"""The browser seed's exam-analysis data (A1 lane E): synthetic text, no ICAI text.

Paper 2 gets two chapters, two exam attempts (suggested-answer files), an examiner's-comment
file, and an MTP whose question reproduces an exam question. `analyse_seed` then runs the real
`caf2 analyse` code over them, so the slots, attribution, links and comments are what the
server would build, not hand-written rows.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from castudy.analysis.common import ANALYSE_TRIGGER
from castudy.analysis.run import run_analyse
from castudy.concepts.models import EDITION
from castudy.db.models import (
    Concept,
    Document,
    DocumentPage,
    Item,
    ItemConcept,
    SourceItem,
)
from castudy.testing.api import Seed
from castudy.testing.concepts import sha

PAPER = 2
EXAM_ATTEMPTS = ("2024-11", "2025-05")
MTP_ATTEMPT = "2026-05"

# One long question, used by an exam item and by the MTP that reproduces it.
SHARED_QUESTION = (
    "A listed company changes the scope of its engagement team after the planning meeting and "
    "asks how the revised risk assessment should be documented, which procedures must be "
    "repeated, and what the engagement partner has to record about the change in scope."
)

COMMENT_PAGE = """EXAMINERS’ COMMENTS ON THE PERFORMANCE OF EXAMINEES
PAPER – 2 : SYNTHETIC AUDIT
Specific Comments
Question 1.(a) Candidates were uneven on the planning step.
Question 2. This question is based on audit planning.
Candidates ignored the scoping of the engagement.
"""


@dataclass
class _Q:
    number: str
    marks: str
    tag: str | None
    text: str
    children: tuple["_Q", ...] = ()


def _paper(second: bool) -> list[_Q]:
    c1, c2 = ("C2", "C2") if second else ("C1", "C2")
    return [
        _Q(
            "Q1",
            "20",
            None,
            "Synthetic question one.",
            (
                _Q("(a)", "12", c1, f"Synthetic part a, attempt {int(second)}."),
                _Q("(b)", "8", c2, f"Synthetic part b, attempt {int(second)}."),
            ),
        ),
        _Q("Q2", "15", "C2", SHARED_QUESTION if second else "Synthetic question two."),
    ]


def _concepts(session: Session) -> dict[str, int]:
    ids: dict[str, int] = {}

    def node(
        key: str, path: str, parent: str | None, ordinal: int, kind: str, **extra: object
    ) -> None:
        concept = Concept(
            edition=EDITION,
            parent_id=ids[parent] if parent else None,
            path=path,
            depth=path.count("/"),
            ordinal=ordinal,
            paper=PAPER,
            title=str(extra.pop("title", f"Synthetic {key}")),
            kind=kind,
            source="manual",
            **extra,
        )
        session.add(concept)
        session.flush()
        ids[key] = concept.id

    node("P", "P2", None, PAPER, "paper")
    node("M", "P2/M1", "P", 1, "module")
    chapters = {"C1": ("Audit Planning", 30, 40), "C2": ("Audit Evidence", 60, 70)}
    for ordinal, (key, (title, low, high)) in enumerate(chapters.items(), start=1):
        node(
            key,
            f"P2/M1/{key}",
            "M",
            ordinal,
            "chapter",
            title=title,
            page_start=1,
            page_end=10 * ordinal,
            weightage_section="P2-I",
            weightage_low=low,
            weightage_high=high,
            weightage=Decimal(50),
        )
    return ids


def _document(
    session: Session, name: str, *, category: str, role: str, attempt: str, **source: object
) -> Document:
    item = SourceItem(
        url=f"https://example.test/{name}.pdf",
        listing_url="https://example.test/",
        category=category,
        title=name,
        paper=PAPER,
        attempt=attempt,
        status="downloaded",
        sha256=sha(name),
        role=role,
        **source,
    )
    session.add(item)
    session.flush()
    document = Document(
        sha256=sha(name),
        source_item_id=item.id,
        page_count=4,
        byte_size=1000,
        extract_status="ok" if role == "answer" else "excluded",
        extract_note=None if role == "answer" else "comments, not items",
        max_marks=Decimal(100) if role == "answer" else None,
        choices=[],
    )
    session.add(document)
    session.flush()
    return document


def _item(
    session: Session,
    document: Document,
    spec: _Q,
    ordinal: int,
    parent: int | None,
    concepts: dict[str, int],
) -> int:
    item = Item(
        document_id=document.id,
        parent_item_id=parent,
        kind="question",
        number=spec.number,
        ordinal=ordinal,
        page_start=min(ordinal, 4),
        page_end=min(ordinal, 4),
        marks=Decimal(spec.marks),
        question_text=spec.text,
        answer_text="Synthetic answer.",
        status="published",
        blocks={},
    )
    session.add(item)
    session.flush()
    if spec.tag:
        session.add(
            ItemConcept(
                item_id=item.id,
                concept_id=concepts[spec.tag],
                method="source",
                score=1.0,
                is_primary=True,
                evidence={},
                tagger_version="browser-seed",
            )
        )
    for index, child in enumerate(spec.children, start=1):
        _item(session, document, child, index, item.id, concepts)
    return item.id


def seed_exam_analysis(session: Session, seed: Seed) -> None:
    """Concepts, two exam attempts, the comment file and the MTP; run `analyse_seed` after."""
    concepts = _concepts(session)
    for attempt, second in zip(EXAM_ATTEMPTS, (False, True), strict=True):
        exam = _document(
            session,
            f"exam-p2-{attempt}",
            category="suggested_answer",
            role="answer",
            attempt=attempt,
        )
        seed.documents[f"exam-p2-{attempt}"] = exam.id
        for ordinal, spec in enumerate(_paper(second), start=1):
            _item(session, exam, spec, ordinal, None, concepts)
    comments = _document(
        session,
        "examiner-comments-2025-05",
        category="suggested_answer",
        role="reference",
        attempt="2025-05",
        group_no=1,
    )
    seed.documents["examiner-comments-2025-05"] = comments.id
    session.add(
        DocumentPage(
            document_id=comments.id,
            page_no=1,
            text=COMMENT_PAGE,
            source="native",
            chars=len(COMMENT_PAGE),
        )
    )
    mtp = _document(session, "mtp-p2", category="mtp", role="combined", attempt=MTP_ATTEMPT)
    mtp.extract_status = "ok"
    seed.documents["mtp-p2"] = mtp.id
    for ordinal, text in enumerate(("Synthetic unrelated MTP question.", SHARED_QUESTION), start=1):
        _item(session, mtp, _Q(f"MTP {ordinal}", "10", "C1", text), ordinal, None, concepts)
    session.flush()


def analyse_seed(session: Session) -> None:
    """Build slots, links and comments with the real code (commits, like `caf2 analyse`)."""
    run_analyse(session, papers=frozenset({PAPER}), dry_run=False, trigger=ANALYSE_TRIGGER)
