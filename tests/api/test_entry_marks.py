"""API 1.7.0: marking and unmarking plan entries in one step (U1 contract C1)."""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.db.models import Account, PlanEntry, StudyLog
from castudy.testing.api import Seed
from tests.api.conftest import TODAY

U1, U2, C1 = "P1/M1/C1/U1", "P1/M1/C1/U2", "P1/M1/C1"
T1, T2 = f"{U1}/T1", f"{U1}/T2"
MARK, UNDO = "/api/study/entry-marks", "/api/study/entry-marks/undo"
Log = set[tuple[str, int]]


def _plan(engine: Engine, seed: Seed, *targets: tuple[str, int], other: bool = False) -> list[int]:
    """Plan entries for today: the signed-in account's, or another account's."""
    with Session(engine) as session:
        account = session.scalars(select(Account).order_by(Account.id)).first()
        assert account is not None
        if other:
            account = Account(auth_subject="dev|other", display_name="Other")
            session.add(account)
            session.flush()
        entries = [
            PlanEntry(
                account_id=account.id,
                concept_id=seed.concepts[path],
                pass_no=pass_no,
                day=TODAY,
                planned_day=TODAY,
                origin="auto",
            )
            for path, pass_no in targets
        ]
        session.add_all(entries)
        session.commit()
        return [entry.id for entry in entries]


def _log(engine: Engine, seed: Seed) -> Log:
    paths = {concept_id: path for path, concept_id in seed.concepts.items()}
    with Session(engine) as session:
        return {(paths[row.concept_id], row.pass_no) for row in session.scalars(select(StudyLog))}


def _send(client: TestClient, url: str, ids: list[int], **extra: Any) -> Any:
    return client.post(url, json={"entry_ids": ids, "apply": True, **extra})


def _mark(client: TestClient, seed: Seed, path: str, pass_no: int, day: date) -> None:
    body = {"concept_id": seed.concepts[path], "pass_no": pass_no, "day": day.isoformat()}
    assert client.post("/api/study/marks", json={**body, "apply": True}).status_code == 200


def test_a_partial_chapter_logs_only_its_planned_topics(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    ids = _plan(engine, seed, (T1, 1))
    preview = _send(client, MARK, ids, apply=False).json()
    assert preview["applied"] is False and len(preview["changes"]) == 1
    assert _log(engine, seed) == set()
    result = _send(client, MARK, ids).json()
    assert result["applied"] is True and result["day"] == TODAY.isoformat()
    assert _log(engine, seed) == {(T1, 1)}
    again = _send(client, MARK, ids).json()
    assert again["applied"] is False and again["changes"] == []


def test_parents_complete_with_their_last_topic_and_reopen_on_undo(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    ids = _plan(engine, seed, (T1, 1), (T2, 1), (U2, 1))
    result = _send(client, MARK, ids).json()
    marked = _log(engine, seed)
    assert {(T1, 1), (T2, 1), (U1, 1), (U2, 1), (C1, 1)} <= marked
    direct = {c["concept"]["path"] for c in result["changes"] if c["direct"]}
    assert direct == {T1, T2, U2}
    assert _send(client, UNDO, ids[:1]).json()["applied"] is True
    left = _log(engine, seed)
    assert (T2, 1) in left and not {(T1, 1), (U1, 1), (C1, 1)} & left
    _send(client, UNDO, ids)
    assert _log(engine, seed) == set()


def test_a_missing_earlier_pass_logs_nothing(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    ids = _plan(engine, seed, (T1, 1), (T2, 2))
    refused = _send(client, MARK, ids)
    assert refused.status_code == 409 and refused.json()["code"] == "pass_order"
    assert _log(engine, seed) == set()


def test_include_earlier_marks_and_undoes_both_passes(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    ids = _plan(engine, seed, (T1, 3))
    assert _send(client, MARK, ids, include_earlier=True).status_code == 200
    assert _log(engine, seed) == {(T1, 1), (T1, 2), (T1, 3)}
    assert _send(client, UNDO, ids, include_earlier=True).status_code == 200
    assert _log(engine, seed) == set()


def test_undo_keeps_earlier_passes_from_other_days(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    _mark(client, seed, T1, 1, TODAY - timedelta(days=5))
    ids = _plan(engine, seed, (T1, 2))
    _send(client, MARK, ids)
    _send(client, UNDO, ids, include_earlier=True)
    assert _log(engine, seed) == {(T1, 1)}


def test_undo_is_refused_while_a_later_pass_stands(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    first, second = _plan(engine, seed, (T1, 1), (T1, 2))
    _send(client, MARK, [first, second])
    refused = _send(client, UNDO, [first])
    assert refused.status_code == 409 and refused.json()["code"] == "pass_order"
    assert _log(engine, seed) == {(T1, 1), (T1, 2)}
    assert _send(client, UNDO, [first, second]).status_code == 200
    assert _log(engine, seed) == set()


@pytest.mark.parametrize("url", [MARK, UNDO])
def test_another_accounts_entry_is_404(
    client: TestClient, seed: Seed, engine: Engine, url: str
) -> None:
    own = _plan(engine, seed, (T1, 1))
    other = _plan(engine, seed, (T2, 1), other=True)
    assert _send(client, url, own + other).status_code == 404
    assert _log(engine, seed) == set()


def test_no_entries_is_422(client: TestClient) -> None:
    assert _send(client, MARK, []).status_code == 422
