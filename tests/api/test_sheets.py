"""R1 API 1.6.0: the sheet routes, flags on sheet blocks and `sheet_id` on the study responses."""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from castudy.api.auth import CSRF_HEADER
from castudy.concepts.models import EDITION
from castudy.db.models import DocumentPage, Flag, Sheet, SheetBlock
from castudy.sheets import folio
from castudy.testing.api import Seed
from tests.api.conftest import TODAY
from tests.sheets.seed import ATTEMPTS, World, add_sheet, seed_world

API = "/api"


def world_with_sheets(engine: Engine) -> tuple[World, dict[str, int]]:
    """The rollup world with published sheets on U1, U4 and C2 and a draft on U2."""
    folio.clear_cache()
    with Session(engine) as session:
        world = seed_world(session)
        sheets = {
            "U1": add_sheet(session, world, "C1U1"),
            "U2": add_sheet(session, world, "C1U2", status="draft"),
            "U4": add_sheet(session, world, "C1U4", sections=1),
            "C2": add_sheet(session, world, "C2", sections=1),
        }
        session.commit()
        return world, {k: s.id for k, s in sheets.items()}


def test_list_serves_published_sheets_only(client: TestClient, engine: Engine) -> None:
    world, ids = world_with_sheets(engine)
    body = client.get(f"{API}/sheets", params={"paper": 1}).json()
    assert body["paper"] == 1 and body["format_version"] == 1 and body["generated_at"]
    entries = {e["id"]: e for e in body["entries"]}
    assert set(entries) == {ids["U1"], ids["U4"], ids["C2"]}  # the draft is not served
    u1 = entries[ids["U1"]]
    assert u1["concept"]["id"] == world.concepts["C1U1"] and u1["status"] == "published"
    assert (u1["blocks"], Decimal(u1["exam_marks"]), u1["exam_attempts"]) == (2, 16, 2)
    assert u1["updated_at"].startswith("2026-12-14")
    # the unit without marks of its own reports its chapter's marks (O2b)
    assert Decimal(entries[ids["U4"]]["exam_marks"]) == 50
    assert Decimal(entries[ids["C2"]]["exam_marks"]) == 4
    assert client.get(f"{API}/sheets", params={"paper": 2}).json()["entries"] == []
    assert len(client.get(f"{API}/sheets").json()["entries"]) == 3
    assert client.get(f"{API}/sheets", params={"paper": 9}).status_code == 422


def test_sheet_detail(client: TestClient, engine: Engine) -> None:
    world, ids = world_with_sheets(engine)
    sheet: dict[str, Any] = client.get(f"{API}/sheets/{ids['U1']}").json()
    assert sheet["status"] == "published" and sheet["stale"] is False
    assert sheet["format_version"] == 1 and sheet["generated_at"]
    assert (sheet["drafted_by"], sheet["verified_by"]) == ("test-drafter", "test-verifier")
    assert sheet["concept"]["path"].endswith("/C1U1") and sheet["resolved_to_unit"] is True

    exam = sheet["exam"]
    assert (exam["attempts"], exam["of_attempts"], Decimal(exam["marks"])) == (2, 2, 16)
    assert [(q["attempt"], q["label"]) for q in exam["questions"]] == [
        (ATTEMPTS[1], "Q1(a)"),
        (ATTEMPTS[0], "Q1(a)"),
        (ATTEMPTS[0], "Q2(b)"),
    ]
    assert exam["questions"][0]["item_id"] == world.items[(ATTEMPTS[1], "Q1(a)")]

    # ICAI's words come back verbatim, linked to the question
    assert [(c["attempt"], c["label"], c["text"]) for c in sheet["examiner_said"]] == [
        (ATTEMPTS[0], "Q2(b)", "Neutral remark on Q2(b).")
    ]
    assert sheet["examiner_said"][0]["item_id"] == world.items[(ATTEMPTS[0], "Q2(b)")]

    weight = sheet["weightage"]
    assert (weight["section"], Decimal(weight["low"]), Decimal(weight["high"])) == (
        "P1-I",
        20,
        30,
    )
    assert weight["n"] == 2 and Decimal(weight["observed_share"]) == Decimal("84.31")

    first, second = sheet["sections"]
    assert (first["number"], first["title"], first["subtitle"]) == (
        "1",
        "Section 1",
        "About part 1",
    )
    # a section's strip holds the marks whose topic span covers its cited pages
    assert Decimal(first["exam"]["marks"]) == 4 and first["exam"]["attempts"] == 1
    assert Decimal(second["exam"]["marks"]) == 6
    block = first["blocks"][0]
    assert block["kind"] == "key_idea" and block["body"]["text"] == "Neutral idea 1."
    # page 4 holds two folio-like tokens ("1.4 9.7"): the sequence picks the first
    assert [(c["page"], c["folio"]) for c in block["cites"]] == [(1, "1.1"), (3, "1.3")]
    assert [(c["page"], c["folio"]) for c in second["blocks"][0]["cites"]] == [(4, "1.4")]
    assert second["cites"][0]["folio"] == "1.4"


def test_a_unit_without_its_own_marks_says_so(client: TestClient, engine: Engine) -> None:
    _, ids = world_with_sheets(engine)
    sheet = client.get(f"{API}/sheets/{ids['U4']}").json()
    assert sheet["resolved_to_unit"] is False and Decimal(sheet["exam"]["marks"]) == 50
    assert sheet["sections"][0]["exam"] is None  # chapter-level marks are not placed in sections


def test_sheet_detail_is_404_unless_published(client: TestClient, engine: Engine) -> None:
    _, ids = world_with_sheets(engine)
    assert client.get(f"{API}/sheets/{ids['U2']}").status_code == 404
    assert client.get(f"{API}/sheets/999999").status_code == 404
    with Session(engine) as session:
        session.get_one(Sheet, ids["U1"]).status = "withdrawn"
        session.commit()
    assert client.get(f"{API}/sheets/{ids['U1']}").status_code == 404


def test_stale_when_a_cited_page_changes(client: TestClient, engine: Engine) -> None:
    world, ids = world_with_sheets(engine)
    assert client.get(f"{API}/sheets/{ids['U1']}").json()["stale"] is False
    with Session(engine) as session:
        page = session.get_one(DocumentPage, (world.material["A"], 3))
        page.text += " re-extracted"
        session.commit()
    assert client.get(f"{API}/sheets/{ids['U1']}").json()["stale"] is True
    with Session(engine) as session:  # a page the sheet cites no longer exists
        session.delete(session.get_one(DocumentPage, (world.material["A"], 3)))
        session.commit()
    assert client.get(f"{API}/sheets/{ids['U1']}").json()["stale"] is True


def test_omitted_topics_are_listed(client: TestClient, engine: Engine) -> None:
    folio.clear_cache()
    with Session(engine) as session:
        world = seed_world(session)
        omitted = [
            {"topic_id": world.concepts["C1U1T2"], "reason": "image-only pages"},
            {"topic_id": 999999, "reason": "a topic that left the tree"},
        ]
        sheet = add_sheet(session, world, "C1U1", omitted=omitted)
        session.commit()
        sheet_id = sheet.id
    found = client.get(f"{API}/sheets/{sheet_id}").json()["omitted"]
    assert (
        found[0]["topic"]["path"].endswith("C1U1/C1U1T2")
        and found[0]["reason"] == "image-only pages"
    )
    assert found[1]["topic"] is None


def test_flag_a_block(client: TestClient, engine: Engine) -> None:
    world, ids = world_with_sheets(engine)
    with Session(engine) as session:
        block_id = session.scalars(
            select(SheetBlock.id)
            .where(SheetBlock.sheet_id == ids["U1"])
            .order_by(SheetBlock.ordinal)
        ).first()
        draft_block = session.scalars(
            select(SheetBlock.id).where(SheetBlock.sheet_id == ids["U2"])
        ).first()
    created = client.post(f"{API}/sheets/blocks/{block_id}/flags", json={"reason": "wrong figure"})
    assert created.status_code == 201
    flag = created.json()
    assert flag["sheet_block_id"] == block_id and flag["item_id"] is None
    assert flag["reason"] == "wrong figure" and flag["resolved_at"] is None
    with Session(engine) as session:
        row = session.get_one(Flag, flag["id"])
        assert row.sheet_block_id == block_id and row.item_id is None
    # the existing flag routes still resolve it
    patched = client.patch(f"{API}/flags/{flag['id']}", json={"resolved": True}).json()
    assert patched["resolved_at"] is not None and patched["sheet_block_id"] == block_id
    # unknown and unpublished blocks are 404; an empty reason is refused
    assert client.post(f"{API}/sheets/blocks/999999/flags", json={"reason": "x"}).status_code == 404
    assert (
        client.post(f"{API}/sheets/blocks/{draft_block}/flags", json={"reason": "x"}).status_code
        == 404
    )
    assert (
        client.post(f"{API}/sheets/blocks/{block_id}/flags", json={"reason": ""}).status_code == 422
    )


def test_sheet_flags_do_not_enter_the_item_queue(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    with Session(engine) as session:
        sheet = Sheet(
            concept_id=seed.concepts["P1/M1/C1/U1"],
            paper=1,
            edition=EDITION,
            title="Neutral",
            format_version=1,
            status="published",
            source_signature="0" * 64,
            published_at=datetime(2026, 12, 14, tzinfo=UTC),
        )
        session.add(sheet)
        session.flush()
        block = SheetBlock(sheet_id=sheet.id, ordinal=1, section_no=1, kind="key_idea", body={})
        session.add(block)
        session.commit()
        block_id = block.id
    assert (
        client.post(f"{API}/sheets/blocks/{block_id}/flags", json={"reason": "x"}).status_code
        == 201
    )
    queue = client.get(f"{API}/attention", params={"kind": "flag"}).json()
    assert queue["items"] == [] and queue["counts"]["flag"] == 0  # item flags only (1.5.0 shapes)
    everything = client.get(f"{API}/attention").json()
    assert everything["counts"]["flag"] == 0 and everything["items"]
    # an item flag next to it still shows
    item_id = seed.items["mcq1"]
    assert client.post(f"{API}/items/{item_id}/flags", json={"reason": "key"}).status_code == 201
    queue = client.get(f"{API}/attention", params={"kind": "flag"}).json()
    assert [e["item"]["id"] for e in queue["items"]] == [item_id]


def test_sheet_routes_need_a_session_and_csrf(anon: TestClient, client: TestClient) -> None:
    for path in ("/sheets", "/sheets/1"):
        assert anon.get(f"{API}{path}").status_code == 401
    assert anon.post(f"{API}/sheets/blocks/1/flags", json={"reason": "x"}).status_code == 401
    del client.headers[CSRF_HEADER]
    response = client.post(f"{API}/sheets/blocks/1/flags", json={"reason": "x"})
    assert (response.status_code, response.json()["code"]) == (403, "csrf_rejected")


# ------------------------------------------------------------------ sheet_id on study responses


def _publish(engine: Engine, seed: Seed, *paths: str, status: str = "published") -> dict[str, int]:
    out: dict[str, int] = {}
    with Session(engine) as session:
        for path in paths:
            sheet = Sheet(
                concept_id=seed.concepts[path],
                paper=1,
                edition=EDITION,
                title=f"Sheet {path}",
                format_version=1,
                status=status,
                source_signature="0" * 64,
                published_at=datetime(2026, 12, 14, tzinfo=UTC),
            )
            session.add(sheet)
            session.flush()
            out[path] = sheet.id
        session.commit()
    return out


class Statements:
    """Counts the `castudy.sheet` reads an API call makes."""

    def __init__(self, engine: Engine) -> None:
        self.engine, self.count = engine, 0

    def _before(self, conn: Connection, cursor: Any, statement: str, *args: Any) -> None:
        if re.search(r"FROM castudy\.sheet\b", statement):
            self.count += 1

    def __enter__(self) -> "Statements":
        event.listen(self.engine, "before_cursor_execute", self._before)
        return self

    def __exit__(self, *exc: object) -> None:
        event.remove(self.engine, "before_cursor_execute", self._before)


def test_the_concept_tree_carries_sheet_id(client: TestClient, seed: Seed, engine: Engine) -> None:
    published = _publish(engine, seed, "P1/M1/C1/U1", "P1/M1/C2")
    _publish(engine, seed, "P1/M1/C1/U2", status="draft")
    with Statements(engine) as statements:
        tree = client.get(f"{API}/concepts/tree", params={"paper": 1}).json()
    nodes = {n["path"]: n["sheet_id"] for n in tree["nodes"]}
    assert nodes["P1/M1/C1/U1"] == published["P1/M1/C1/U1"]
    assert nodes["P1/M1/C2"] == published["P1/M1/C2"]
    assert nodes["P1/M1/C1/U2"] is None and nodes["P1"] is None  # a draft is not linked
    assert statements.count == 1  # one batched query, not one per node


def test_plan_and_revision_queue_carry_sheet_id(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    published = _publish(engine, seed, "P1/M1/C1/U1", "P1/M1/C1/U1/T1")
    body = client.get(f"{API}/settings").json()
    body.update(exam_date="2027-05-02", papers=[1], daily_pages=4)
    assert client.put(f"{API}/settings", json=body).status_code == 200
    with Statements(engine) as statements:
        planned = client.post(f"{API}/plan/draft", json={"apply": True}).json()["entries"]
    assert statements.count == 1
    by_path = {e["concept"]["path"]: e["sheet_id"] for e in planned}
    # the link is to the entry's own concept: plan entries are topics, the sheet is on T1
    assert by_path["P1/M1/C1/U1/T1"] == published["P1/M1/C1/U1/T1"]
    assert by_path["P1/M1/C1/U1/T2"] is None
    with Statements(engine) as statements:
        listed = client.get(f"{API}/plan", params={"from": "2026-12-01", "to": "2027-05-02"}).json()
    assert statements.count == 1 and {e["sheet_id"] for e in listed["entries"]} >= {None}
    assert any(e["sheet_id"] == published["P1/M1/C1/U1/T1"] for e in listed["entries"])

    done = TODAY - timedelta(days=5)
    marked = client.post(
        f"{API}/study/marks",
        json={
            "concept_id": seed.concepts["P1/M1/C1/U1"],
            "pass_no": 1,
            "day": done.isoformat(),
            "apply": True,
        },
    )
    assert marked.status_code == 200
    with Statements(engine) as statements:
        queue = client.get(f"{API}/revision-queue").json()["entries"]
    assert [(e["concept"]["path"], e["sheet_id"]) for e in queue] == [
        ("P1/M1/C1/U1", published["P1/M1/C1/U1"])
    ]
    assert statements.count == 1
