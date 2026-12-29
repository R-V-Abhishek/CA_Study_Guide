from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.db.models import Account, Attempt, PlanEntry
from castudy.testing.api import Seed
from tests.api.conftest import TODAY

U1 = "P1/M1/C1/U1"
T1, T2 = f"{U1}/T1", f"{U1}/T2"
U2 = "P1/M1/C1/U2"
C1, C2 = "P1/M1/C1", "P1/M1/C2"
EXAM = "2027-05-02"


def _mark(
    client: TestClient,
    seed: Seed,
    path: str,
    pass_no: int = 1,
    day: date = TODAY,
    apply: bool = True,
) -> Any:
    return client.post(
        "/api/study/marks",
        json={
            "concept_id": seed.concepts[path],
            "pass_no": pass_no,
            "day": day.isoformat(),
            "apply": apply,
        },
    )


def _account_id(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(Account.id)).one()


def _set_exam(client: TestClient, **extra: Any) -> None:
    body = client.get("/api/settings").json()
    body.update(exam_date=EXAM, **extra)
    assert client.put("/api/settings", json=body).status_code == 200


def test_mark_preview_apply_and_cascade(client: TestClient, seed: Seed) -> None:
    preview = _mark(client, seed, U1, apply=False).json()
    assert preview["applied"] is False and not preview["already_done"]
    assert [c["path"] for c in preview["cascaded"]] == [T1, T2]
    assert client.get("/api/progress").json()["papers"][0]["passes"][0]["done"] == 0
    result = _mark(client, seed, U1).json()
    assert result["applied"] is True and result["auto_completed"] == []
    again = _mark(client, seed, U1).json()
    assert again["already_done"] and again["applied"] is False
    finishing = _mark(client, seed, U2).json()  # U2 completes C1
    assert [c["path"] for c in finishing["auto_completed"]] == [C1]


def test_calendar_shows_learnt_marks_with_via_and_pages(client: TestClient, seed: Seed) -> None:
    _mark(client, seed, U1)
    _mark(client, seed, U2)
    day = client.get(
        "/api/calendar", params={"from": TODAY.isoformat(), "to": TODAY.isoformat()}
    ).json()["days"][0]
    vias = {m["concept"]["path"]: m["via"] for m in day["learnt"]}
    assert vias[U1] == "direct" and vias[T1] == "cascade" and vias[C1] == "auto"
    assert day["learnt_pages"] == 2 + 1 + 3  # leaf pages only: T1, T2 and U2


def test_pass_order_conflict(client: TestClient, seed: Seed) -> None:
    response = _mark(client, seed, T1, pass_no=2)
    assert response.status_code == 409 and response.json()["code"] == "pass_order"


def test_unknown_concept_is_404(client: TestClient) -> None:
    response = client.post(
        "/api/study/marks",
        json={"concept_id": 999999, "pass_no": 1, "day": TODAY.isoformat(), "apply": True},
    )
    assert response.status_code == 404


def test_unmark_preview_confirm_and_mismatch(client: TestClient, seed: Seed) -> None:
    _mark(client, seed, U1)
    _mark(client, seed, U2)  # C1 auto-completes
    params: dict[str, Any] = {"concept_id": seed.concepts[T1], "pass_no": 1}
    preview = client.delete("/api/study/marks", params=params).json()
    assert preview["applied"] is False and preview["removed"] == 1 and preview["confirm"] == 1
    assert [c["path"] for c in preview["reopened"]] == [U1, C1]
    stale = client.delete("/api/study/marks", params={**params, "confirm": 5})
    assert stale.status_code == 409 and stale.json()["code"] == "confirm_mismatch"
    done = client.delete("/api/study/marks", params={**params, "confirm": 1}).json()
    assert done["applied"] is True
    passes = client.get("/api/progress").json()["papers"][0]["passes"]
    assert passes[0]["done"] == 2 and passes[0]["total"] == 5
    assert _mark(client, seed, T1, apply=False).json()["auto_completed"][0]["path"] == U1


def test_unmark_refused_while_next_pass_stands(client: TestClient, seed: Seed) -> None:
    _mark(client, seed, T1)
    assert _mark(client, seed, T1, pass_no=2).status_code == 200
    response = client.delete(
        "/api/study/marks", params={"concept_id": seed.concepts[T1], "pass_no": 1}
    )
    assert response.status_code == 409 and response.json()["code"] == "pass_order"


def test_calendar_range_limits(client: TestClient) -> None:
    ok = client.get("/api/calendar", params={"from": "2026-12-01", "to": "2027-03-01"})
    assert ok.status_code == 200 and len(ok.json()["days"]) == 91
    too_long = client.get("/api/calendar", params={"from": "2026-12-01", "to": "2027-03-03"})
    assert too_long.status_code == 400 and too_long.json()["code"] == "range_too_long"
    backwards = client.get("/api/calendar", params={"from": "2026-12-05", "to": "2026-12-01"})
    assert backwards.status_code == 400


def test_draft_needs_an_exam_date(client: TestClient, seed: Seed) -> None:
    response = client.post("/api/plan/draft", json={})
    assert response.status_code == 409 and response.json()["code"] == "exam_date_required"


def test_draft_preview_apply_and_redraft_keeps_manual(client: TestClient, seed: Seed) -> None:
    _set_exam(client, papers=[1], daily_pages=4)
    preview = client.post("/api/plan/draft", json={}).json()
    assert preview["applied"] is False and preview["pages_per_day"] == 4
    assert preview["entries"] and all(e["id"] is None for e in preview["entries"])
    chapters = {e["concept"]["path"]: e["chapter"] for e in preview["entries"]}
    assert chapters[T1]["path"] == C1 and chapters[T1]["kind"] == "chapter"  # C2
    assert (
        client.get("/api/plan", params={"from": "2026-12-01", "to": EXAM}).json()["entries"] == []
    )
    applied = client.post("/api/plan/draft", json={"apply": True}).json()
    assert applied["applied"] and applied["fits"] and all(e["id"] for e in applied["entries"])
    assert {e["pass_no"] for e in applied["entries"]} == {1, 2, 3, 4}
    planned = client.get("/api/plan", params={"from": "2026-12-01", "to": EXAM}).json()["entries"]
    assert len(planned) == len(applied["entries"])
    assert all(
        e["chapter"] and e["concept"]["path"].startswith(e["chapter"]["path"]) for e in planned
    )

    first = planned[0]
    moved_day = (TODAY + timedelta(days=20)).isoformat()
    moved = client.patch(f"/api/plan/entries/{first['id']}", json={"day": moved_day}).json()
    assert moved["origin"] == "manual" and moved["day"] == moved_day and not moved["rolled_over"]

    again = client.post("/api/plan/draft", json={"apply": True}).json()
    keys = {(e["concept"]["id"], e["pass_no"]) for e in again["entries"]}
    assert (first["concept"]["id"], first["pass_no"]) not in keys  # held, not duplicated
    after = client.get("/api/plan", params={"from": "2026-12-01", "to": EXAM}).json()["entries"]
    kept = [e for e in after if e["id"] == first["id"]]
    assert kept and kept[0]["origin"] == "manual" and kept[0]["day"] == moved_day
    assert len(after) == len(planned)


def test_redraft_keeps_a_moved_revision(client: TestClient, seed: Seed) -> None:
    _set_exam(client, papers=[1], daily_pages=4)
    applied = client.post("/api/plan/draft", json={"apply": True}).json()["entries"]
    revision = next(e for e in applied if e["pass_no"] == 2)
    moved_day = (TODAY + timedelta(days=20)).isoformat()
    client.patch(f"/api/plan/entries/{revision['id']}", json={"day": moved_day})
    again = client.post("/api/plan/draft", json={"apply": True})
    assert again.status_code == 200
    after = client.get("/api/plan", params={"from": "2026-12-01", "to": EXAM}).json()["entries"]
    same = [
        e for e in after if (e["concept"]["id"], e["pass_no"]) == (revision["concept"]["id"], 2)
    ]
    assert [(e["id"], e["day"], e["origin"]) for e in same] == [
        (revision["id"], moved_day, "manual")
    ]


def test_draft_reports_unplaced_when_it_cannot_fit(client: TestClient, seed: Seed) -> None:
    body = client.get("/api/settings").json()
    body.update(exam_date=(TODAY + timedelta(days=3)).isoformat(), daily_pages=2, papers=[1])
    client.put("/api/settings", json=body)
    result = client.post("/api/plan/draft", json={}).json()
    assert result["fits"] is False and result["unplaced"]
    by_pass = result["unplaced_by_pass"]
    assert by_pass and [p["pass_no"] for p in by_pass] == sorted(p["pass_no"] for p in by_pass)
    assert sum(p["count"] for p in by_pass) >= len(result["unplaced"]) > 0


def test_missed_entries_roll_over_and_are_flagged(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    _set_exam(client, papers=[1], daily_pages=4)
    with Session(engine) as session:
        for path, day in ((T1, TODAY - timedelta(days=2)), (T2, TODAY - timedelta(days=1))):
            session.add(
                PlanEntry(
                    account_id=_account_id(engine),
                    concept_id=seed.concepts[path],
                    pass_no=1,
                    day=day,
                    planned_day=day,
                    origin="auto",
                )
            )
        session.commit()
    _mark(client, seed, T2, day=TODAY - timedelta(days=1))  # T2 was done: it must not roll
    entries = client.get(
        "/api/plan", params={"from": (TODAY - timedelta(days=3)).isoformat(), "to": EXAM}
    ).json()["entries"]
    by_path = {e["concept"]["path"]: e for e in entries}
    assert by_path[T1]["rolled_over"] and by_path[T1]["day"] >= TODAY.isoformat()
    assert by_path[T1]["planned_day"] == (TODAY - timedelta(days=2)).isoformat()
    assert not by_path[T2]["rolled_over"] and by_path[T2]["done"]


def test_patch_unknown_entry_is_404(client: TestClient) -> None:
    assert client.patch("/api/plan/entries/12345", json={"day": "2026-12-20"}).status_code == 404


def test_revision_queue(client: TestClient, seed: Seed) -> None:
    _mark(client, seed, U1, day=TODAY - timedelta(days=5))
    queue = client.get("/api/revision-queue").json()["entries"]
    assert [(e["concept"]["path"], e["pass_no"]) for e in queue] == [(U1, 2)]
    entry = queue[0]
    assert entry["due"] == (TODAY - timedelta(days=2)).isoformat() and entry["overdue_days"] == 2
    assert entry["compressed"] is False


def test_weak_areas_roll_up_to_chapter(client: TestClient, seed: Seed, engine: Engine) -> None:
    account = _account_id(engine)
    with Session(engine) as session:
        session.add_all(
            [  # fmt: skip
                Attempt(
                    account_id=account, item_id=seed.items["mcq1"], mcq_choice="A", correct=False
                ),
                Attempt(
                    account_id=account, item_id=seed.items["mcq2"], mcq_choice="A", correct=True
                ),
                Attempt(account_id=account, item_id=seed.items["mtp_q2a"], grade="partly"),
                Attempt(
                    account_id=account,
                    item_id=seed.items["tds"],
                    grade="missed",
                    attempted_at=datetime.now(UTC),
                ),
            ]
        )
        session.commit()
    entries = client.get("/api/weak-areas").json()["entries"]
    assert [e["concept"]["path"] for e in entries] == ["P4/M1/C2", C1, C2]
    assert entries[0]["score"] == 0 and entries[0]["missed"] == 1
    assert entries[1]["score"] == 0.5 and entries[1]["attempts"] == 2
    assert entries[2]["score"] == 0.5 and entries[2]["partly"] == 1
    only_p1 = client.get("/api/weak-areas", params={"paper": 1, "limit": 1}).json()["entries"]
    assert [e["concept"]["path"] for e in only_p1] == [C1]


def test_progress_counts_leaves_pages_and_vanished(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    _mark(client, seed, U1)
    papers = {p["paper"]: p for p in client.get("/api/progress").json()["papers"]}
    assert papers[1]["passes"][0] == {"pass_no": 1, "done": 2, "total": 5}
    assert papers[1]["pages_done"] == 3 and papers[1]["pages_total"] == 2 + 1 + 3 + 2 + 1
    assert [p["pass_no"] for p in papers[1]["passes"]] == [1, 2, 3, 4]
    assert client.get("/api/progress").json()["vanished"] == []

    from castudy.db.models import Concept, StudyLog

    with Session(engine) as session:
        gone = session.get(Concept, seed.concepts[T2])
        assert gone is not None
        gone.ordinal = 100000 + gone.id  # B3 parks a concept that left the tree
        session.commit()
        assert session.scalars(select(StudyLog)).first() is not None
    progress = client.get("/api/progress").json()
    assert [(v["path"], v["rows"]) for v in progress["vanished"]] == [(T2, 1)]
    assert progress["papers"][0]["passes"][0]["total"] == 4
