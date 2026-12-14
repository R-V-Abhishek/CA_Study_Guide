"""A1 lane A API: slot map, chapter analysis, provisions, marks at risk and mock analytics."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.analysis.common import ANALYSE_TRIGGER
from castudy.analysis.run import run_analyse
from castudy.db.models import Account, Attempt, Document, Item, MockSession
from castudy.practice import blueprint as bp
from tests.analysis.exam_seed import Q, add_concepts, add_exam, standard_paper

API = "/api/analysis"
CHOICE = [{"pick": 1, "numbers": ["Q2", "Q3"]}]


@pytest.fixture
def exams(engine: Engine) -> dict[str, Any]:
    """Two attempts of paper 1 (Q2 or Q3 compulsory choice), analysed once."""
    with Session(engine) as session:
        ids = add_concepts(session)
        docs = {
            attempt: add_exam(
                session, ids, attempt=attempt, items=standard_paper(attempt), choices=CHOICE
            )
            for attempt in ("2025-05", "2025-09")
        }
        run_analyse(session, papers=frozenset({1}), dry_run=False, trigger=ANALYSE_TRIGGER)
    return {"concepts": ids, "docs": docs}


def test_slot_map(client: TestClient, exams: dict[str, Any]) -> None:
    body = client.get(f"{API}/papers/1/slots").json()
    ids = exams["concepts"]
    assert (body["n"], body["rule_version"], body["paper"]) == (2, 1, 1)
    assert body["generated_at"] is not None
    assert [a["attempt"] for a in body["attempts"]] == ["2025-05", "2025-09"]
    assert [a["descriptive_only"] for a in body["attempts"]] == [False, False]
    rows = {r["number"]: r for r in body["rows"]}
    assert list(rows) == ["Q1", "Q2", "Q3"]
    q1, q2 = rows["Q1"], rows["Q2"]
    assert q1["compulsory"] and not q2["compulsory"]
    assert q1["summary"].startswith("Q1 (compulsory): ") and q1["summary"].endswith(" in 2 of 2")
    assert q2["summary"].startswith("Q2 (1 of Q2, Q3): ")
    cell = q1["cells"][0]
    assert cell["marks"] == "10.00" and cell["parts"] == ["(a)", "(b)"]
    assert {c["chapter"]["id"]: c["marks"] for c in cell["chapters"]} == {
        ids["C1"]: "5.00",
        ids["C2"]: "5.00",
    }
    # no printed marks on Q2: the cell shows what its parts are worth, the OR set once
    cell = q2["cells"][0]
    assert cell["marks"] == "14.00" and cell["choice_group"] == "1 of Q2, Q3" and cell["has_or"]
    either = [c for c in cell["chapters"] if c["either"]]
    assert {c["chapter"]["id"] for c in either} == {ids["C1"], ids["C3"]}
    assert cell["pages"]["document_id"] == exams["docs"]["2025-05"]
    assert body["not_counted"] == 0 and body["unattributed_marks"] == "0"


def test_chapter_analysis(client: TestClient, exams: dict[str, Any]) -> None:
    body = client.get(f"{API}/papers/1/chapters").json()
    ids = exams["concepts"]
    assert body["chapter_level"] and body["n"] == 2 and "50%" in body["abc_rule"]
    chapters = {c["chapter"]["id"]: c for c in body["chapters"]}
    c1, c2, c3 = (chapters[ids[k]] for k in ("C1", "C2", "C3"))
    # C1: 5 (Q1a) + 6 (Q2a) + 4 (the OR set, either) per attempt; C3: 14 + the same 4
    assert (c1["mean_marks"], c2["mean_marks"], c3["mean_marks"]) == ("15.00", "9.00", "18.00")
    assert [c["chapter"]["id"] for c in body["chapters"]][0] == ids["C3"]
    assert c3["asked"] == 2 and c3["trend"] is None and c3["last_asked"] == "2025-09"
    assert c3["per_attempt"][0]["either_marks"] == "4.00"
    assert [c["abc"] for c in (c3, c1, c2)] == ["A", "A", "B"]
    assert c1["declared"]["section"] == "P1-I" and c1["study_pages"] == 10
    assert c1["type_mix"]["part_sizes"] == ["4.00", "5.00", "6.00"]
    # one of Q2/Q3 is enough, so only the compulsory Q1 parts are lost when skipped
    assert {s["attempt"]: s["marks_lost"] for s in c1["skip_risk"]} == {
        "2025-05": "5.00",
        "2025-09": "5.00",
    }
    assert all(s["marks_lost"] == "0" for s in c3["skip_risk"])
    sections = {s["section"]: s for s in body["sections"]}
    assert sections["P1-I"]["chapter_ids"] == [ids["C1"], ids["C2"]]
    assert sections["P1-II"]["outside"] is not None


def test_provisions(client: TestClient, exams: dict[str, Any]) -> None:
    body = client.get(f"{API}/papers/1/provisions").json()
    by_key = {p["key"]: p for p in body["provisions"]}
    assert by_key["INDAS:115"]["label"] == "Ind AS 115"
    assert (by_key["INDAS:115"]["marks"], by_key["INDAS:115"]["attempts"]) == ("40.00", 2)
    assert by_key["INDAS:115"]["items"] == 4 and by_key["SA:701"]["label"] == "SA 701"
    assert [p["key"] for p in body["provisions"]][0] == "INDAS:115"
    assert body["topics"][0]["marks"] == "28.00"  # Q3(a) in both attempts


def test_paper_without_files_is_empty_not_an_error(
    client: TestClient, exams: dict[str, Any]
) -> None:
    body = client.get(f"{API}/papers/4/chapters").json()
    assert body["n"] == 0 and body["chapters"] == [] and body["attempts"] == []
    assert client.get(f"{API}/papers/4/slots").json()["rows"] == []
    assert client.get(f"{API}/papers/7/slots").status_code == 422


def test_p6_has_no_chapter_level_but_names_its_source_papers(
    client: TestClient, engine: Engine
) -> None:
    with Session(engine) as session:
        ids = add_concepts(session, paper=6)
        add_exam(
            session,
            ids,
            paper=6,
            attempt="2025-05",
            items=[
                Q(
                    "CS 1",
                    kind="case_scenario",
                    cites=["SA:701"],
                    children=[
                        Q("(a)", "10", "C1", cites=["INDAS:115", "INDAS:16"]),
                        Q("(b)", "6", cites=["IT2025:194J"]),
                    ],
                )
            ],
        )
        run_analyse(session, papers=frozenset({6}), dry_run=False, trigger=ANALYSE_TRIGGER)
    chapters = client.get(f"{API}/papers/6/chapters").json()
    assert chapters["chapter_level"] is False and chapters["chapters"] == []
    cell = client.get(f"{API}/papers/6/slots").json()["rows"][0]["cells"][0]
    assert cell["chapters"] == [] and cell["source_papers"] == [1, 3, 4]
    assert cell["unattributed_marks"] == "0"  # O4: no chapter level, nothing unattributed
    assert "Paper 1" in client.get(f"{API}/papers/6/slots").json()["rows"][0]["summary"]


def test_risk(client: TestClient, exams: dict[str, Any]) -> None:
    body = client.get(f"{API}/me/risk").json()
    assert body["n"] == 2 and "k / (k + 5)" in body["mastery_rule"]
    assert [p["paper"] for p in body["papers"]] == [1, 2, 3, 4, 5]
    top = body["next"][0]
    assert top["chapter"]["id"] == exams["concepts"]["C3"]
    assert (top["expected_marks"], top["mastery"], top["marks_at_risk"]) == (
        "18.00",
        0,
        "18.00",
    )


# ------------------------------------------------------------------ mock analytics


def _mock(session: Session, account_id: int, document_id: int, **extra: Any) -> MockSession:
    document = session.get_one(Document, document_id)
    composition = bp.freeze(bp.load_blueprint(session, document))
    mock = MockSession(
        account_id=account_id,
        document_id=document_id,
        composition=composition,
        max_marks=Decimal(100),
        time_limit_s=10800,
        **extra,
    )
    session.add(mock)
    session.flush()
    return mock


def _owner(session: Session) -> Account:
    return session.scalars(select(Account).where(Account.auth_subject == "dev|owner")).one()


def test_mock_analytics(client: TestClient, engine: Engine, exams: dict[str, Any]) -> None:
    with Session(engine) as session:
        owner = _owner(session)
        document_id = exams["docs"]["2025-05"]
        mock = _mock(session, owner.id, document_id, finished_at=datetime.now(UTC))
        leaves = {
            (session.get_one(Item, i.parent_item_id).number, i.number): i.id
            for i in session.scalars(select(Item).where(Item.document_id == document_id))
            if i.parent_item_id is not None
        }
        for key, grade, seconds in [
            (("Q2", "(a)"), "missed", 600),
            (("Q3", "(a)"), "partly", 1200),
            (("Q1", "(a)"), "got", 300),
        ]:
            session.add(
                Attempt(
                    account_id=owner.id,
                    item_id=leaves[key],
                    mock_session_id=mock.id,
                    grade=grade,
                    seconds=seconds,
                )
            )
        session.commit()
        mock_id = mock.id
    body = client.get(f"{API}/mocks/{mock_id}").json()
    assert body["mock_id"] == mock_id and body["budget_minutes_per_mark"] == 1.8
    slots = {s["number"]: s for s in body["slots"]}
    # the student took Q3 (partly, 7 of 14) and not Q2; Q1's parts print no marks
    assert slots["Q3"]["marks"] == "14.00" and slots["Q3"]["scored"] == "7.00"
    assert slots["Q3"]["seconds"] == 1200 and slots["Q3"]["budget_seconds"] == 14 * 108
    assert "Q2" not in slots
    assert body["seconds"] == 2100
    assert body["minutes_per_mark"] == round(2100 / 60 / 14, 3)
    ids = exams["concepts"]
    chapters = {c["chapter"]["id"] if c["chapter"] else None: c for c in body["chapters"]}
    assert chapters[ids["C3"]] == {
        "chapter": chapters[ids["C3"]]["chapter"],
        "marks": "14.00",
        "scored": "7.00",
    }


def test_mock_is_private_and_imported_mocks_have_no_analytics(
    client: TestClient, engine: Engine, exams: dict[str, Any]
) -> None:
    with Session(engine) as session:
        other = Account(auth_subject="dev|other", display_name="Other")
        session.add(other)
        session.flush()
        theirs = _mock(session, other.id, exams["docs"]["2025-05"])
        imported = MockSession(
            account_id=_owner(session).id,
            document_id=None,
            composition={"v1": {"label": "old", "paper": "P1", "attempt": None, "notes": None}},
        )
        session.add(imported)
        session.commit()
        theirs_id, imported_id = theirs.id, imported.id
    assert client.get(f"{API}/mocks/{theirs_id}").status_code == 404
    assert client.get(f"{API}/mocks/999999").status_code == 404
    response = client.get(f"{API}/mocks/{imported_id}")
    assert response.status_code == 409 and response.json()["code"] == "imported_mock"


def test_cell_total_is_withheld_when_a_part_lacks_marks(client: TestClient, engine: Engine) -> None:
    """A part whose printed marks extraction missed, or one under review, would make the
    derived total too small (P3 2025-09 Q2 read 5 of 14): the cell shows no total then."""
    with Session(engine) as session:
        ids = add_concepts(session)
        paper = [
            Q("Q1", marks="10", children=[Q("(a)", tag="C1"), Q("(b)", tag="C2")]),
            Q("Q2", children=[Q("(a)", marks="5", tag="C1"), Q("(b)", tag="C2")]),
            Q(
                "Q3",
                children=[
                    Q("(a)", marks="5", tag="C1"),
                    Q("(b)", marks="9", tag="C3", status="attention"),
                ],
            ),
        ]
        add_exam(session, ids, attempt="2025-09", items=paper, choices=CHOICE)
        run_analyse(session, papers=frozenset({1}), dry_run=False, trigger=ANALYSE_TRIGGER)
    rows = {r["number"]: r for r in client.get(f"{API}/papers/1/slots").json()["rows"]}
    assert rows["Q1"]["cells"][0]["marks"] == "10.00"  # printed
    assert rows["Q2"]["cells"][0]["marks"] is None  # (b) has no marks
    assert rows["Q3"]["cells"][0]["marks"] is None  # (b) is under review
