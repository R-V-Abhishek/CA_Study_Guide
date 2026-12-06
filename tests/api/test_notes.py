"""Notes CRUD scoped to the account (lane A)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.db.models import ImportRecord
from castudy.testing.api import Seed
from tests.api.conftest import sign_in

API = "/api"


def test_note_crud(client: TestClient, seed: Seed) -> None:
    created = client.post(f"{API}/notes", json={"item_id": seed.items["mcq1"], "body": "first"})
    assert created.status_code == 201
    note = created.json()
    assert note["item_id"] == seed.items["mcq1"] and note["concept_id"] is None
    assert note["body"] == "first" and note["imported"] is False
    assert client.get(f"{API}/notes/{note['id']}").json()["body"] == "first"
    patched = client.patch(f"{API}/notes/{note['id']}", json={"body": "second"})
    assert patched.status_code == 200 and patched.json()["body"] == "second"
    assert patched.json()["updated_at"] >= note["updated_at"]
    assert client.delete(f"{API}/notes/{note['id']}").status_code == 204
    assert client.get(f"{API}/notes/{note['id']}").status_code == 404
    assert client.delete(f"{API}/notes/{note['id']}").status_code == 404


def test_note_targets_and_validation(client: TestClient, seed: Seed) -> None:
    on_concept = client.post(
        f"{API}/notes", json={"concept_id": seed.concepts["P1/M1/C1"], "body": "chapter"}
    )
    assert on_concept.status_code == 201 and on_concept.json()["item_id"] is None
    assert client.post(f"{API}/notes", json={"body": "nowhere"}).status_code == 422
    both = client.post(f"{API}/notes", json={"item_id": 1, "concept_id": 1, "body": "both"})
    assert both.status_code == 422
    assert client.post(f"{API}/notes", json={"item_id": 999999, "body": "x"}).status_code == 404
    assert client.post(f"{API}/notes", json={"concept_id": 999999, "body": "x"}).status_code == 404
    assert client.post(f"{API}/notes", json={"item_id": 1, "body": ""}).status_code == 422


def test_note_list_filters_and_pages(client: TestClient, seed: Seed) -> None:
    for i in range(3):
        client.post(f"{API}/notes", json={"item_id": seed.items["mcq1"], "body": f"n{i}"})
    client.post(f"{API}/notes", json={"concept_id": seed.concepts["P1"], "body": "c"})
    everything = client.get(f"{API}/notes").json()
    assert [n["body"] for n in everything["items"]] == ["c", "n2", "n1", "n0"]  # newest first
    on_item = client.get(f"{API}/notes", params={"item": seed.items["mcq1"]}).json()
    assert len(on_item["items"]) == 3
    on_concept = client.get(f"{API}/notes", params={"concept": seed.concepts["P1"]}).json()
    assert [n["body"] for n in on_concept["items"]] == ["c"]
    first = client.get(f"{API}/notes", params={"limit": 3}).json()
    assert len(first["items"]) == 3 and first["next_cursor"]
    rest = client.get(f"{API}/notes", params={"cursor": first["next_cursor"]}).json()
    assert [n["body"] for n in rest["items"]] == ["n0"] and rest["next_cursor"] is None


def test_notes_are_private_to_the_account(app: FastAPI, client: TestClient, seed: Seed) -> None:
    note = client.post(f"{API}/notes", json={"item_id": seed.items["mcq1"], "body": "mine"}).json()
    with TestClient(app) as other:
        sign_in(other, "dev|other")
        assert other.get(f"{API}/notes").json()["items"] == []
        assert other.get(f"{API}/notes/{note['id']}").status_code == 404
        assert other.patch(f"{API}/notes/{note['id']}", json={"body": "x"}).status_code == 404
        assert other.delete(f"{API}/notes/{note['id']}").status_code == 404
    assert client.get(f"{API}/notes/{note['id']}").json()["body"] == "mine"


def test_imported_notes_are_marked(client: TestClient, seed: Seed, engine: Engine) -> None:
    me = client.get(f"{API}/me").json()
    note = client.post(f"{API}/notes", json={"item_id": seed.items["mcq1"], "body": "v1"}).json()
    with Session(engine) as session:
        session.add(
            ImportRecord(
                account_id=me["account_id"],
                v1_kind="note",
                v1_key="n-1",
                mapping="path",
                target_table="note",
                target_id=note["id"],
            )
        )
        session.commit()
    assert client.get(f"{API}/notes/{note['id']}").json()["imported"] is True
    assert client.get(f"{API}/notes").json()["items"][0]["imported"] is True
