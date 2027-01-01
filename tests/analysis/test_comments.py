"""Examiner's comments: linking to exam items and the rebuild (lane C; synthetic text)."""

import hashlib
import json
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session

from castudy.analysis.comments import golden_snapshot, rebuild_comments
from castudy.analysis.run import run_analyse
from castudy.db.models import Document, DocumentPage, ExaminerComment, Item, SourceItem
from castudy.settings import get_settings

TITLE = "EXAMINERS’ COMMENTS ON THE PERFORMANCE OF EXAMINEES"
GROUP_ONE_PAGES = [
    f"""{TITLE}
PAPER – 1 : FAKE REPORTING
Specific Comments
Question 1. Candidates were uneven on the consolidation.
Question 2.(a) The question is on Ind AS 99 ‘Widgets’. Many slipped.
(b) Candidates were short of time.
Question 3.(c) Either This question is based on widget hedging.
(c) Or This question is based on the widget roadmap.
Question 5.(a) Nothing like this was asked.
Question 4.(b) The part (b) exists in no exam item.
PAPER – 2 : FAKE FINANCE
Specific Comments
Question 1.(a) In this question on Option Pricing, results were mixed.
""",
]
GROUP_TWO_PAGES = [
    f"""{TITLE}
PAPER – 4 : FAKE TAX
Specific Comments
Question 1. Candidates erred on section 194J.
PAPER – 5 : FAKE INDIRECT
Specific Comments
Question 1. Candidates erred.
PAPER – 6 : FAKE BUSINESS
General
Case work was average.
Specific Comments
Question 1.6   The performance was good.
Question 1.7   The performance was poor.
Question 2.6   The performance was average.
"""
]


def sha(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def add_document(
    session: Session,
    name: str,
    *,
    role: str,
    paper: int | None = None,
    group: int | None = None,
    attempt: str = "2025-05",
    pages: list[str] | None = None,
    status: str = "ok",
) -> int:
    source = SourceItem(
        url=f"https://example.test/{name}.pdf",
        listing_url="https://example.test/",
        category="suggested_answer",
        title=name,
        paper=paper,
        attempt=attempt,
        group_no=group,
        status="downloaded",
        sha256=sha(name),
        role=role,
    )
    session.add(source)
    session.flush()
    document = Document(
        sha256=sha(name),
        source_item_id=source.id,
        page_count=max(len(pages or []), 1),
        byte_size=1000,
        extract_status=status,
        extract_note="comments, not items" if status == "excluded" else None,
    )
    session.add(document)
    session.flush()
    for number, text in enumerate(pages or [], start=1):
        session.add(
            DocumentPage(
                document_id=document.id,
                page_no=number,
                text=text,
                source="native",
                chars=len(text),
            )
        )
    session.flush()
    return document.id


def add_item(
    session: Session,
    document_id: int,
    number: str,
    *,
    parent: int | None = None,
    kind: str = "question",
    ordinal: int = 1,
) -> int:
    item = Item(
        document_id=document_id,
        parent_item_id=parent,
        kind=kind,
        number=number,
        ordinal=ordinal,
        page_start=1,
        page_end=1,
        question_text="made-up question",
        status="published",
    )
    session.add(item)
    session.flush()
    return item.id


def seed_comments(session: Session) -> dict[str, int]:
    """Paper 1 (2025-05) exam items and a Group 1 comment file; paper 6 with a case scenario
    and a Group 2 comment file. Returns the item ids by label."""
    ids: dict[str, int] = {}
    exam = add_document(session, "exam-p1", role="answer", paper=1)
    ids["q1"] = add_item(session, exam, "Q1")
    ids["q2"] = add_item(session, exam, "Q2", ordinal=2)
    ids["q2a"] = add_item(session, exam, "(a)", parent=ids["q2"])
    ids["q2b"] = add_item(session, exam, "(b)", parent=ids["q2"], ordinal=2)
    ids["q3"] = add_item(session, exam, "Q3", ordinal=3)
    ids["q3c"] = add_item(session, exam, "(c)", parent=ids["q3"])
    ids["q3c_alt"] = add_item(session, exam, "(c) alt", parent=ids["q3"], ordinal=2)
    ids["q4"] = add_item(session, exam, "Q4", ordinal=4)
    exam6 = add_document(session, "exam-p6", role="answer", paper=6)
    ids["cs1"] = add_item(session, exam6, "CS 1", kind="case_scenario")
    ids["cs1_q6"] = add_item(session, exam6, "Q6", parent=ids["cs1"])
    ids["cs1_q7"] = add_item(session, exam6, "Q7", parent=ids["cs1"], ordinal=2)
    add_document(
        session, "comments-g1", role="reference", group=1, pages=GROUP_ONE_PAGES, status="excluded"
    )
    add_document(
        session, "comments-g2", role="reference", group=2, pages=GROUP_TWO_PAGES, status="excluded"
    )
    return ids


def comments_by_number(session: Session, paper: int) -> dict[str | None, ExaminerComment]:
    rows = session.scalars(select(ExaminerComment).where(ExaminerComment.paper == paper))
    return {row.number: row for row in rows}


def test_rebuild_links_questions_parts_and_alternatives(engine: Engine) -> None:
    with Session(engine) as session:
        ids = seed_comments(session)
        summaries = rebuild_comments(session, frozenset({1, 2, 4, 5, 6}))
        got = comments_by_number(session, 1)
        assert {k: v.item_id for k, v in got.items()} == {
            "Q1": ids["q1"],
            "Q2(a)": ids["q2a"],
            "Q2(b)": ids["q2b"],
            "Q3(c)": ids["q3c"],
            "Q3(c) alt": ids["q3c_alt"],
            "Q5(a)": None,  # no such exam item
            "Q4(b)": ids["q4"],  # the part is not an item: linked to the question
        }
        assert got["Q2(a)"].topic_phrase == "Ind AS 99"
        assert got["Q2(a)"].attempt == "2025-05" and got["Q2(a)"].page_start == 1
        summary = summaries[1]
        assert (summary.files, summary.comments) == (1, 7)
        assert (summary.question_level, summary.paper_level) == (6, 1)
        assert summary.fallbacks == [
            "2025-05: no exam item for Q5(a) (paper level)",
            "2025-05: linked to the parent only: Q4(b)",
        ]


def test_papers_without_exam_items_fall_back_to_paper_level(engine: Engine) -> None:
    with Session(engine) as session:
        seed_comments(session)
        summaries = rebuild_comments(session, frozenset({2, 4}))
        assert summaries[2].files == 1 and summaries[2].paper_level == 1
        assert summaries[2].question_level == 0
        assert summaries[2].fallbacks == [
            "2025-05: no exam items held, every comment is at paper level"
        ]
        assert summaries[4].paper_level == 1


def test_case_scenario_questions_and_general_remarks(engine: Engine) -> None:
    with Session(engine) as session:
        ids = seed_comments(session)
        summaries = rebuild_comments(session, frozenset({6}))
        got = comments_by_number(session, 6)
        assert got[None].item_id is None and got[None].text == "Case work was average."
        assert got["Q1.6"].item_id == ids["cs1_q6"]
        assert got["Q1.7"].item_id == ids["cs1_q7"]
        assert got["Q2.6"].item_id is None  # no second case scenario
        assert summaries[6].paper_level == 2 and summaries[6].question_level == 2
        assert summaries[6].fallbacks == ["2025-05: no exam item for Q2.6 (paper level)"]


def test_rebuild_is_idempotent_and_scoped(engine: Engine) -> None:
    with Session(engine) as session:
        seed_comments(session)
        rebuild_comments(session, frozenset(range(1, 7)))
        total = session.scalar(select(func.count()).select_from(ExaminerComment))
        rebuild_comments(session, frozenset({1}))
        assert session.scalar(select(func.count()).select_from(ExaminerComment)) == total
        rebuild_comments(session, frozenset({1}))
        assert session.scalar(select(func.count()).select_from(ExaminerComment)) == total
        by_paper = session.execute(
            select(ExaminerComment.paper, func.count()).group_by(ExaminerComment.paper)
        ).all()
        assert dict(by_paper).keys() == {1, 2, 4, 5, 6}


def test_rebuild_keeps_row_ids_and_drops_comments_no_longer_in_the_file(engine: Engine) -> None:
    with Session(engine) as session:
        seed_comments(session)
        papers = frozenset(range(1, 7))
        rebuild_comments(session, papers)
        rows = select(ExaminerComment.id, ExaminerComment.paper, ExaminerComment.number)
        before = set(session.execute(rows).tuples())
        kept = comments_by_number(session, 1)["Q1"]
        wanted, kept.text = kept.text, "stale"
        gone = ExaminerComment(
            document_id=kept.document_id,
            paper=1,
            attempt=kept.attempt,
            number="Q9",
            text="no longer in the file",
            page_start=1,
            page_end=1,
        )
        session.add(gone)
        session.flush()
        rebuild_comments(session, papers)
        session.expire_all()
        assert set(session.execute(rows).tuples()) == before
        assert comments_by_number(session, 1)["Q1"].text == wanted


def test_analyse_runs_comments_in_its_transaction(engine: Engine) -> None:
    with Session(engine) as session:
        seed_comments(session)
        session.commit()
        outcome = run_analyse(session, papers=frozenset({1}), dry_run=True, trigger="caf2 analyse")
        assert outcome.report["papers"]["1"]["comments"]["comments"] == 7
        assert session.scalar(select(func.count()).select_from(ExaminerComment)) == 0


GOLDEN = Path(__file__).parent / "golden_examiner.json"


def _dev_engine() -> Engine | None:
    """The dev database, when it is up and holds the comment files."""
    try:
        engine = create_engine(get_settings().database_url, connect_args={"connect_timeout": 2})
        with Session(engine) as session:
            held = session.scalar(
                select(func.count())
                .select_from(SourceItem)
                .where(SourceItem.category == "suggested_answer", SourceItem.role == "reference")
            )
    except Exception:
        return None
    return engine if held else None


def test_held_comment_files_match_the_golden_structure() -> None:
    """Exit criterion 5 on the real files: keys and counts per file, no ICAI text.
    Skipped without the dev database; set CASTUDY_UPDATE_GOLDEN=1 to rewrite after a
    reviewed parser change."""
    engine = _dev_engine()
    if engine is None:
        pytest.skip("no dev database with the examiner comment files")
    with Session(engine) as session:
        snapshot = golden_snapshot(session)
    if _update_requested():
        GOLDEN.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n")
    expected = json.loads(GOLDEN.read_text())
    assert snapshot == expected


def _update_requested() -> bool:
    import os

    return bool(os.environ.get("CASTUDY_UPDATE_GOLDEN"))
