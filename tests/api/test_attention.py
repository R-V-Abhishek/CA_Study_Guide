"""Attention queue, manual tags and flags (lane A)."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION, Tag, TagResult
from castudy.concepts.store import load_items, save_tags
from castudy.db.models import Item, ItemConcept
from castudy.library.attention import best_guess_path
from castudy.testing.api import Seed

API = "/api"


def test_best_guess_parsing() -> None:
    assert best_guess_path("P6 item: lexical never tags alone; best P3/M3/C19/T8 margin 0.1")
    assert best_guess_path("P6 item: lexical never tags alone; best P3/M3/C19/T8 margin 0.1") == (
        "P3/M3/C19/T8"
    )
    assert best_guess_path("lexical margin 0.05 < 0.10: P1/M1/C2 vs P1/M1/C1") == "P1/M1/C2"
    assert best_guess_path("P6 item: lexical never tags alone; margin 0.05") is None
    assert best_guess_path(None) is None


def test_attention_queue_kinds_reasons_and_counts(client: TestClient, seed: Seed) -> None:
    body = client.get(f"{API}/attention").json()
    assert body["counts"] == {"extract": 1, "leftover": 1, "flag": 0}
    kinds = [e["kind"] for e in body["items"]]
    assert kinds == ["extract", "leftover"] and body["next_cursor"] is None
    extract, leftover = body["items"]
    assert extract["item"]["id"] == seed.items["attention"]
    assert extract["reason"] == "mcq: no key" and extract["best_guess"] is None
    assert leftover["item"]["id"] == seed.items["leftover"]
    assert "margin" in leftover["reason"]
    assert leftover["best_guess"]["path"] == "P1/M1/C2"
    assert leftover["flag"] is None


def test_attention_filters_and_pagination(client: TestClient, seed: Seed) -> None:
    only = client.get(f"{API}/attention", params={"kind": "leftover"}).json()
    assert [e["kind"] for e in only["items"]] == ["leftover"]
    assert only["counts"]["extract"] == 1  # counts cover the whole queue
    assert client.get(f"{API}/attention", params={"family": "mtp"}).json()["items"] == []
    assert len(client.get(f"{API}/attention", params={"family": "rtp"}).json()["items"]) == 2
    assert client.get(f"{API}/attention", params={"paper": 4}).json()["items"] == []
    first = client.get(f"{API}/attention", params={"limit": 1}).json()
    assert [e["kind"] for e in first["items"]] == ["extract"] and first["next_cursor"]
    second = client.get(
        f"{API}/attention", params={"limit": 1, "cursor": first["next_cursor"]}
    ).json()
    assert [e["kind"] for e in second["items"]] == ["leftover"] and second["next_cursor"] is None


def test_flags_enter_and_leave_the_queue(client: TestClient, seed: Seed) -> None:
    created = client.post(
        f"{API}/items/{seed.items['mcq1']}/flags", json={"reason": "the key looks wrong"}
    )
    assert created.status_code == 201
    flag = created.json()
    assert flag["item_id"] == seed.items["mcq1"] and flag["resolved_at"] is None
    queue = client.get(f"{API}/attention", params={"kind": "flag"}).json()
    assert queue["counts"]["flag"] == 1
    entry = queue["items"][0]
    assert entry["reason"] == "the key looks wrong" and entry["flag"]["id"] == flag["id"]
    assert client.get(f"{API}/items/{seed.items['mcq1']}").json()["open_flags"] == 1
    resolved = client.patch(f"{API}/flags/{flag['id']}", json={"resolved": True}).json()
    assert resolved["resolved_at"] is not None
    assert client.get(f"{API}/attention").json()["counts"]["flag"] == 0
    reopened = client.patch(f"{API}/flags/{flag['id']}", json={"resolved": False}).json()
    assert reopened["resolved_at"] is None
    assert client.post(f"{API}/items/999999/flags", json={"reason": "x"}).status_code == 404
    assert client.patch(f"{API}/flags/999999", json={"resolved": True}).status_code == 404
    assert (
        client.post(f"{API}/items/{seed.items['mcq1']}/flags", json={"reason": ""}).status_code
        == 422
    )


def test_manual_tag_survives_the_tagger_and_leaves_the_queue(
    client: TestClient, seed: Seed, engine: Engine
) -> None:
    leftover = seed.items["leftover"]
    target = seed.concepts["P1/M1/C2/T2"]
    response = client.put(f"{API}/items/{leftover}/tags", json={"concept_id": target})
    assert response.status_code == 200
    body = response.json()
    assert body["tag_status"] == "tagged" and body["tag_note"] is None
    assert body["primary_concept"]["id"] == target
    assert [(t["method"], t["primary"]) for t in body["tags"]] == [("manual", True)]
    assert client.get(f"{API}/attention").json()["counts"]["leftover"] == 0

    # B3's store path, forced: the manual primary stays and the item stays tagged
    other = seed.concepts["P1/M1/C1/U1/T1"]
    with Session(engine) as session:
        item = next(i for i in load_items(session) if i.item_id == leftover)
        result = TagResult(
            leftover,
            (Tag(path="P1/M1/C1/U1/T1", method="lexical", score=0.9, primary=True, evidence={}),),
        )
        save_tags(session, EDITION, [item], [result], {leftover: "new"}, "9", force=True)
        session.commit()
        rows = {
            r.concept_id: r
            for r in session.scalars(select(ItemConcept).where(ItemConcept.item_id == leftover))
        }
        assert rows[target].method == "manual" and rows[target].is_primary
        assert rows[other].method == "lexical" and not rows[other].is_primary
        assert session.get_one(Item, leftover).tag_status == "tagged"
    assert client.get(f"{API}/attention").json()["counts"]["leftover"] == 0


def test_manual_tag_replaces_the_earlier_manual_primary(client: TestClient, seed: Seed) -> None:
    mcq = seed.items["mcq1"]  # an automatic ("source") primary on T1
    first = client.put(
        f"{API}/items/{mcq}/tags", json={"concept_id": seed.concepts["P1/M1/C2/T1"]}
    ).json()
    methods = {t["concept"]["path"]: (t["method"], t["primary"]) for t in first["tags"]}
    assert methods == {
        "P1/M1/C2/T1": ("manual", True),
        "P1/M1/C1/U1/T1": ("source", False),
    }
    second = client.put(
        f"{API}/items/{mcq}/tags", json={"concept_id": seed.concepts["P1/M1/C1/U1/T1"]}
    ).json()
    methods = {t["concept"]["path"]: (t["method"], t["primary"]) for t in second["tags"]}
    assert methods == {"P1/M1/C1/U1/T1": ("manual", True)}  # the old manual tag is replaced
    assert client.put(f"{API}/items/{mcq}/tags", json={"concept_id": 999999}).status_code == 404
    assert client.put(f"{API}/items/999999/tags", json={"concept_id": 1}).status_code == 404
