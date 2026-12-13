"""Examiner's comments endpoints (A1 lane C): synthetic comments, seeded links and marks."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.analysis.comments import rebuild_comments
from castudy.db.models import ExamMark, ExamSlot, Item, ItemLink
from castudy.testing.api import Seed
from tests.analysis.test_comments import seed_comments

API = "/api"


def seed_all(engine: Engine, seed: Seed) -> dict[str, int]:
    """Exam items and comments for papers 1 and 6, a practice -> exam link, exam marks."""
    with Session(engine) as session:
        ids = seed_comments(session)
        rebuild_comments(session, frozenset(range(1, 7)))
        exam_document = session.get_one(Item, ids["q1"]).document_id
        chapter = seed.concepts["P1/M1/C1"]
        other = seed.concepts["P1/M1/C2"]
        for number, item, concept in (
            ("Q2", ids["q2a"], chapter),  # the marked leaf is a part of Q2
            ("Q3", ids["q3c"], other),
            ("Q1", ids["q1"], chapter),
        ):
            slot = ExamSlot(
                document_id=exam_document,
                paper=1,
                attempt="2025-05",
                number=number,
                ordinal=1,
                item_id=item,
                kind="descriptive",
            )
            session.add(slot)
            session.flush()
            session.add(
                ExamMark(
                    slot_id=slot.id,
                    item_id=item,
                    concept_id=concept,
                    chapter_id=concept,
                    rule_version=1,
                )
            )
        session.add(
            ItemLink(
                item_id=seed.items["mtp_q2a"],
                other_item_id=ids["q2b"],
                kind="asked_in_exam",
                score=0.6,
                method="shingle5-v1",
            )
        )
        session.commit()
    return ids


def numbers(body: dict[str, object]) -> list[str | None]:
    return [c["number"] for c in body["comments"]]  # type: ignore[attr-defined]


def test_item_comments_cover_its_question_family(
    client: TestClient, engine: Engine, seed: Seed
) -> None:
    ids = seed_all(engine, seed)
    part = client.get(f"{API}/items/{ids['q2a']}/examiner-comments").json()
    assert part["item_id"] == ids["q2a"]
    assert numbers(part) == ["Q2(a)"]  # not its sibling (b); Q2 itself has no comment
    assert part["comments"][0]["via_item_id"] is None
    assert part["comments"][0]["topic_phrase"] == "Ind AS 99"
    assert part["comments"][0]["pages"]["start"] == 1
    assert part["n"] == 1 and part["rule_version"] == 1 and part["generated_at"] is None
    question = client.get(f"{API}/items/{ids['q2']}/examiner-comments").json()
    assert numbers(question) == ["Q2(a)", "Q2(b)"]  # children of the question
    alternatives = client.get(f"{API}/items/{ids['q3']}/examiner-comments").json()
    assert numbers(alternatives) == ["Q3(c)", "Q3(c) alt"]
    child = client.get(f"{API}/items/{ids['q4']}/examiner-comments").json()
    assert numbers(child) == ["Q4(b)"]
    case = client.get(f"{API}/items/{ids['cs1_q7']}/examiner-comments").json()
    assert numbers(case) == ["Q1.7"]  # a case-scenario question has its own comment


def test_practice_item_shows_comments_of_the_exam_item_it_was_asked_in(
    client: TestClient, engine: Engine, seed: Seed
) -> None:
    ids = seed_all(engine, seed)
    body = client.get(f"{API}/items/{seed.items['mtp_q2a']}/examiner-comments").json()
    assert body["item_id"] == seed.items["mtp_q2a"]
    assert numbers(body) == ["Q2(b)"]  # the family of exam part (b): Q2 and (b)
    assert {c["number"]: c["via_item_id"] for c in body["comments"]} == {"Q2(b)": ids["q2b"]}
    unlinked = client.get(f"{API}/items/{seed.items['mtp_q2b']}/examiner-comments").json()
    assert unlinked["comments"] == []


def test_unknown_item_is_404(client: TestClient, seed: Seed) -> None:
    assert client.get(f"{API}/items/999999/examiner-comments").status_code == 404


def test_paper_comments_and_chapter_filter(client: TestClient, engine: Engine, seed: Seed) -> None:
    seed_all(engine, seed)
    everything = client.get(f"{API}/analysis/papers/1/comments").json()
    assert everything["item_id"] is None and everything["n"] == 1
    assert numbers(everything) == [
        "Q1",
        "Q2(a)",
        "Q2(b)",
        "Q3(c)",
        "Q3(c) alt",
        "Q5(a)",
        "Q4(b)",
    ]
    first = client.get(
        f"{API}/analysis/papers/1/comments", params={"chapter": seed.concepts["P1/M1/C1"]}
    ).json()
    assert sorted(n for n in numbers(first) if n) == ["Q1", "Q2(a)"]
    second = client.get(
        f"{API}/analysis/papers/1/comments", params={"chapter": seed.concepts["P1/M1/C2"]}
    ).json()
    assert sorted(n for n in numbers(second) if n) == ["Q3(c)"]  # (c) alt has no mark
    none = client.get(f"{API}/analysis/papers/1/comments", params={"chapter": 999999}).json()
    assert none["comments"] == [] and none["n"] == 1


def test_paper_without_comments_and_bad_paper(client: TestClient, seed: Seed) -> None:
    empty = client.get(f"{API}/analysis/papers/3/comments").json()
    assert empty["comments"] == [] and empty["n"] == 0
    assert client.get(f"{API}/analysis/papers/7/comments").status_code == 422
