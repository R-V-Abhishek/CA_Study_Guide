"""Practice, attempts and timed mocks (lane A)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from castudy.db.models import Document, Item, MockSession
from castudy.extract.models import ChoiceGroup, ExtractionResult
from castudy.extract.persist import save_blueprint
from castudy.testing.api import Seed
from tests.api.conftest import sign_in

API = "/api"


def _next(client: TestClient, **params: object) -> dict[str, object]:
    response = client.get(f"{API}/practice/next", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def test_next_needs_exactly_one_scope(client: TestClient, seed: Seed) -> None:
    both = client.get(
        f"{API}/practice/next",
        params={"concept": seed.concepts["P1"], "document": seed.documents["rtp-p1"]},
    )
    assert both.status_code == 400 and both.json()["code"] == "bad_scope"
    assert client.get(f"{API}/practice/next").status_code == 400
    assert client.get(f"{API}/practice/next", params={"concept": 999999}).status_code == 404


def test_next_by_document_walks_unattempted_items(client: TestClient, seed: Seed) -> None:
    scope = {"document": seed.documents["rtp-p1"]}
    first = _next(client, **scope)
    assert first["item"]["id"] == seed.items["mcq1"]  # type: ignore[index]
    assert first["remaining"] == 3  # mcq1, mcq2 and the leftover; the attention item is hidden
    assert first["item"]["mcq_options"]  # type: ignore[index]
    assert (
        client.post(
            f"{API}/attempts", json={"item_id": seed.items["mcq1"], "mcq_choice": "B"}
        ).status_code
        == 201
    )
    second = _next(client, **scope)
    assert second["item"]["id"] == seed.items["mcq2"]  # type: ignore[index]
    assert second["remaining"] == 2


def test_next_by_concept_primary_subtree_and_outdated(client: TestClient, seed: Seed) -> None:
    scope = {"concept": seed.concepts["P4"]}
    shown = _next(client, **scope)
    assert shown["item"]["id"] == seed.items["tds"]  # type: ignore[index]
    assert shown["remaining"] == 1  # the outdated item is hidden (O5)
    both = _next(client, include_outdated="true", **scope)
    assert both["remaining"] == 2 and both["item"]["id"] == seed.items["outdated"]  # type: ignore[index]
    settings = client.get(f"{API}/settings").json()
    client.put(f"{API}/settings", json={**settings, "show_outdated": True})
    assert _next(client, **scope)["remaining"] == 2
    assert _next(client, include_outdated="false", **scope)["remaining"] == 1
    kinds = _next(client, concept=seed.concepts["P1"], kind="mcq")
    assert kinds["item"]["kind"] == "mcq"  # type: ignore[index]


def test_next_modes_weak_and_any(client: TestClient, seed: Seed) -> None:
    scope = {"document": seed.documents["rtp-p1"]}
    assert _next(client, mode="weak", **scope)["item"] is None
    client.post(f"{API}/attempts", json={"item_id": seed.items["mcq1"], "mcq_choice": "A"})
    client.post(f"{API}/attempts", json={"item_id": seed.items["mcq2"], "mcq_choice": "A"})
    weak = _next(client, mode="weak", **scope)
    assert weak["item"]["id"] == seed.items["mcq1"]  # wrong and oldest  # type: ignore[index]
    anything = _next(client, mode="any", **scope)
    assert anything["item"]["id"] == seed.items["leftover"]  # never attempted comes first  # type: ignore[index]
    done = _next(client, mode="unattempted", **scope)
    assert done["item"]["id"] == seed.items["leftover"]
    client.post(f"{API}/attempts", json={"item_id": seed.items["leftover"], "grade": "got"})
    assert _next(client, mode="unattempted", **scope) == {"item": None, "remaining": 0}


def test_attempts_score_mcqs_and_store_grades(client: TestClient, seed: Seed) -> None:
    right = client.post(
        f"{API}/attempts", json={"item_id": seed.items["mcq1"], "mcq_choice": "b", "seconds": 12}
    )
    assert right.status_code == 201
    body = right.json()
    assert body["correct"] is True and body["mcq_choice"] == "B" and body["grade"] is None
    assert body["seconds"] == 12 and body["mock_session_id"] is None and body["attempted_at"]
    wrong = client.post(f"{API}/attempts", json={"item_id": seed.items["mcq1"], "mcq_choice": "C"})
    assert wrong.json()["correct"] is False
    graded = client.post(
        f"{API}/attempts", json={"item_id": seed.items["illustration"], "grade": "partly"}
    )
    assert graded.status_code == 201
    assert graded.json()["grade"] == "partly" and graded.json()["correct"] is None


def test_attempt_rejects_mismatched_answers(client: TestClient, seed: Seed) -> None:
    grade_on_mcq = client.post(
        f"{API}/attempts", json={"item_id": seed.items["mcq1"], "grade": "got"}
    )
    assert grade_on_mcq.status_code == 422 and grade_on_mcq.json()["code"] == "mcq_needs_choice"
    choice_on_text = client.post(
        f"{API}/attempts", json={"item_id": seed.items["illustration"], "mcq_choice": "A"}
    )
    assert choice_on_text.status_code == 422
    bad_letter = client.post(
        f"{API}/attempts", json={"item_id": seed.items["mcq1"], "mcq_choice": "Z"}
    )
    assert bad_letter.status_code == 422 and bad_letter.json()["code"] == "bad_choice"
    both = client.post(
        f"{API}/attempts", json={"item_id": seed.items["mcq1"], "mcq_choice": "A", "grade": "got"}
    )
    assert both.status_code == 422 and both.json()["code"] == "validation_error"
    assert (
        client.post(f"{API}/attempts", json={"item_id": 999999, "grade": "got"}).status_code == 404
    )
    review = client.post(
        f"{API}/attempts", json={"item_id": seed.items["attention"], "mcq_choice": "A"}
    )
    assert review.status_code == 409


# ------------------------------------------------------------------------------ mocks


def _mock(client: TestClient, seed: Seed, **extra: object) -> dict[str, object]:
    response = client.post(f"{API}/mocks", json={"document_id": seed.documents["mtp-p1"], **extra})
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


def _answer(client: TestClient, mock_id: int, item_id: int, grade: str) -> int:
    return client.post(
        f"{API}/mocks/{mock_id}/answers", json={"item_id": item_id, "grade": grade}
    ).status_code


def test_mock_is_composed_from_the_blueprint(client: TestClient, seed: Seed) -> None:
    mock = _mock(client, seed)
    assert mock["max_marks"] == "20.00" and mock["score"] is None
    assert mock["time_limit_s"] == 20 * 108 and mock["deadline"] and mock["finished_at"] is None
    assert [q["number"] for q in mock["questions"]] == ["1", "2", "(a)", "(b)", "3"]  # type: ignore[attr-defined]
    assert mock["choices"] == [{"numbers": ["2", "3"], "pick": 1}]
    assert mock["answers"] == [] and mock["document"]["category"] == "mtp"  # type: ignore[index]
    again = client.get(f"{API}/mocks/{mock['id']}").json()
    assert again["questions"] == mock["questions"]
    custom = _mock(client, seed, time_limit_s=600)
    assert custom["time_limit_s"] == 600


def test_mocks_are_listed_newest_first_per_account(
    app: FastAPI, client: TestClient, seed: Seed
) -> None:
    assert client.get(f"{API}/mocks").json() == {"items": [], "next_cursor": None}
    first, second = _mock(client, seed), _mock(client, seed, time_limit_s=600)
    client.post(f"{API}/mocks/{first['id']}/finish")
    listed = client.get(f"{API}/mocks").json()["items"]
    assert [m["id"] for m in listed] == [second["id"], first["id"]]
    assert listed[0]["deadline"] == second["deadline"] and listed[0]["finished_at"] is None
    assert listed[1]["finished_at"] and listed[1]["score"] is not None
    assert listed[0]["document"]["id"] == seed.documents["mtp-p1"]
    open_ = client.get(f"{API}/mocks", params={"finished": "false"}).json()["items"]
    assert [m["id"] for m in open_] == [second["id"]]
    page = client.get(f"{API}/mocks", params={"limit": 1}).json()
    assert len(page["items"]) == 1 and page["next_cursor"]
    rest = client.get(f"{API}/mocks", params={"limit": 1, "cursor": page["next_cursor"]}).json()
    assert [m["id"] for m in rest["items"]] == [first["id"]] and rest["next_cursor"] is None
    with TestClient(app) as other:
        sign_in(other, "dev|other")
        assert other.get(f"{API}/mocks").json()["items"] == []


def test_imported_mocks_are_listed_but_cannot_be_opened(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    account_id = client.get(f"{API}/me").json()["account_id"]
    with Session(engine) as session:
        mock = MockSession(account_id=account_id, document_id=None, score=Decimal("42"))
        session.add(mock)
        session.commit()
        mock_id = mock.id
    listed = client.get(f"{API}/mocks").json()["items"]
    assert [(m["id"], m["document"], m["score"]) for m in listed] == [(mock_id, None, "42.00")]
    assert listed[0]["imported"] is None  # no v1 composition
    for response in (
        client.get(f"{API}/mocks/{mock_id}"),
        client.post(f"{API}/mocks/{mock_id}/finish"),
        client.post(f"{API}/mocks/{mock_id}/answers", json={"item_id": 1, "grade": "got"}),
    ):
        assert response.status_code == 409 and response.json()["code"] == "imported_mock"


def test_mock_scores_the_best_of_a_choice_group(client: TestClient, seed: Seed) -> None:
    mock = _mock(client, seed)
    mock_id = mock["id"]
    items = seed.items
    assert _answer(client, mock_id, items["mtp_q1"], "got") == 201  # 10
    assert _answer(client, mock_id, items["mtp_q2a"], "got") == 201  # 5
    assert _answer(client, mock_id, items["mtp_q2b"], "partly") == 201  # 2.5
    assert _answer(client, mock_id, items["mtp_q3"], "got") == 201  # 10: beats Q2's 7.5
    assert _answer(client, mock_id, items["mtp_q3"], "partly") == 201  # a repeat replaces
    assert _answer(client, mock_id, items["mtp_q3"], "got") == 201
    assert len(client.get(f"{API}/mocks/{mock_id}").json()["answers"]) == 4
    finished = client.post(f"{API}/mocks/{mock_id}/finish")
    assert finished.status_code == 200
    body = finished.json()
    assert body["mock"]["score"] == "20.00" and body["mock"]["finished_at"]
    by_number = {r["number"]: r for r in body["results"]}
    assert set(by_number) == {"1", "(a)", "(b)", "3"}  # questions with parts score via parts
    assert by_number["3"]["awarded"] == "10.00" and by_number["3"]["counted"] is True
    assert by_number["(a)"]["counted"] is False and by_number["(b)"]["awarded"] == "2.50"
    assert by_number["1"]["counted"] is True
    # finishing again is idempotent; answers after finish are refused
    assert client.post(f"{API}/mocks/{mock_id}/finish").json()["mock"]["score"] == "20.00"
    assert _answer(client, mock_id, items["mtp_q1"], "missed") == 409


def test_mock_counts_the_better_question_when_the_other_scores_less(
    client: TestClient, seed: Seed
) -> None:
    mock_id = _mock(client, seed)["id"]
    _answer(client, mock_id, seed.items["mtp_q2a"], "got")
    _answer(client, mock_id, seed.items["mtp_q2b"], "got")
    _answer(client, mock_id, seed.items["mtp_q3"], "partly")
    body = client.post(f"{API}/mocks/{mock_id}/finish").json()
    assert body["mock"]["score"] == "10.00"
    by_number = {r["number"]: r for r in body["results"]}
    assert by_number["(a)"]["counted"] and by_number["(b)"]["counted"]
    assert not by_number["3"]["counted"] and by_number["3"]["awarded"] == "5.00"


def test_mock_refuses_late_and_foreign_answers(
    app: FastAPI, client: TestClient, seed: Seed, engine: Engine
) -> None:
    mock_id = _mock(client, seed)["id"]
    assert _answer(client, mock_id, seed.items["mcq1"], "got") == 422  # not in this mock
    assert _answer(client, mock_id, seed.items["mtp_q2"], "got") == 422  # answer its parts
    with TestClient(app) as other:
        sign_in(other, "dev|other")
        assert other.get(f"{API}/mocks/{mock_id}").status_code == 404
        assert other.post(f"{API}/mocks/{mock_id}/finish").status_code == 404
    with Session(engine) as session:
        session.execute(
            update(MockSession)
            .where(MockSession.id == mock_id)
            .values(started_at=datetime.now(UTC) - timedelta(hours=9))
        )
        session.commit()
    late = client.post(
        f"{API}/mocks/{mock_id}/answers", json={"item_id": seed.items["mtp_q1"], "grade": "got"}
    )
    assert late.status_code == 409 and late.json()["code"] == "mock_expired"
    assert client.post(f"{API}/mocks/{mock_id}/finish").json()["mock"]["score"] == "0.00"


def test_unmockable_papers_are_refused(client: TestClient, seed: Seed, engine: Engine) -> None:
    rtp = client.post(f"{API}/mocks", json={"document_id": seed.documents["rtp-p1"]})
    assert rtp.status_code == 422 and rtp.json()["code"] == "not_mockable"
    assert client.post(f"{API}/mocks", json={"document_id": 999999}).status_code == 404
    with Session(engine) as session:
        session.execute(
            update(Item).where(Item.id == seed.items["mtp_q1"]).values(marks=7)
        )  # the total no longer reaches 20
        session.commit()
    off = client.post(f"{API}/mocks", json={"document_id": seed.documents["mtp-p1"]})
    assert off.status_code == 422
    assert client.get(f"{API}/mocks/999999").status_code == 404


def test_persist_saves_the_blueprint_columns(engine: Engine, seed: Seed) -> None:
    result = ExtractionResult(
        unit_key="x",
        extractor="fake",
        version="1",
        max_marks=Decimal(100),
        choices=(ChoiceGroup(numbers=("Q2", "Q3", "Q4"), pick=2),),
    )
    unit = SimpleNamespace(primary=SimpleNamespace(document_id=seed.documents["rtp-p1"]))
    with Session(engine) as session:
        save_blueprint(session, SimpleNamespace(unit=unit, result=result))  # type: ignore[arg-type]
        session.commit()
        saved = session.get_one(Document, seed.documents["rtp-p1"])
        assert saved.max_marks == Decimal(100)
        assert saved.choices == [{"numbers": ["Q2", "Q3", "Q4"], "pick": 2}]


def test_imported_mocks_carry_their_v1_label_and_paper(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    account_id = client.get(f"{API}/me").json()["account_id"]
    v1 = {"label": "MTP Series 1 (Sep 2026)", "attempt": None, "notes": ""}
    with Session(engine) as session:
        session.add_all(
            [
                MockSession(
                    account_id=account_id, document_id=None, composition={"v1": {**v1, "paper": p}}
                )
                for p in ("P4", 17)  # a paper code, and v1's raw id when it had no code
            ]
        )
        session.commit()
    listed = client.get(f"{API}/mocks").json()["items"]
    assert [m["imported"] for m in listed] == [
        {"label": "MTP Series 1 (Sep 2026)", "paper": None},
        {"label": "MTP Series 1 (Sep 2026)", "paper": 4},
    ]
    started = _mock(client, seed)
    assert (
        next(m for m in client.get(f"{API}/mocks").json()["items"] if m["id"] == started["id"])[
            "imported"
        ]
        is None
    )
