"""Library, reader, search and status endpoints (lane A)."""

from decimal import Decimal
from typing import Any

import pymupdf
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from castudy.concepts.store import load_items, save_citations
from castudy.db.models import (
    Concept,
    Document,
    Flag,
    Item,
    ItemCitation,
    ItemConcept,
    Note,
    SourceItem,
    StudyLog,
)
from castudy.settings import Settings
from castudy.store.blob_store import BlobStore
from castudy.testing.api import Seed
from tests.api.conftest import sign_in

API = "/api"


@pytest.fixture
def cited(engine: Engine, seed: Seed) -> Seed:
    """The seed with `item_citation` filled, as `caf2 tag` leaves it."""
    with Session(engine) as session:
        save_citations(session, load_items(session))
        session.commit()
    return seed


def test_papers(client: TestClient, seed: Seed) -> None:
    papers = {p["paper"]: p for p in client.get(f"{API}/papers").json()}
    assert set(papers) == {1, 4, 6}
    assert papers[1]["title"] and papers[1]["concept_id"] == seed.concepts["P1"]
    assert papers[1]["chapters"] == 2 and papers[1]["items"] >= 8
    assert papers[4]["items"] == 2  # the outdated and the TDS item


def test_tree_progress_weightage_and_items(client: TestClient, seed: Seed, engine: Engine) -> None:
    me = client.get(f"{API}/me").json()
    with Session(engine) as session:
        session.add(
            StudyLog(
                account_id=me["account_id"],
                concept_id=seed.concepts["P1/M1/C1/U1/T1"],
                pass_no=1,
                day="2026-12-07",
                via="direct",
            )
        )
        session.commit()
    response = client.get(f"{API}/concepts/tree", params={"paper": 1})
    assert response.status_code == 200
    tree = response.json()
    nodes = {n["path"]: n for n in tree["nodes"]}
    assert tree["nodes"][0]["path"] == "P1" and tree["paper"] == 1
    c1 = nodes["P1/M1/C1"]
    assert [p["pass_no"] for p in c1["progress"]] == [1, 2, 3, 4]
    assert c1["progress"][0]["done"] == 1 and c1["progress"][0]["total"] >= 2
    assert c1["progress"][1]["done"] == 0
    assert float(c1["weightage"]["share"]) == 60 and c1["weightage"]["section"] == "P1-I"
    assert nodes["P1/M1/C1/U1"]["weightage"] is None
    assert c1["items"] >= 4 and nodes["P1"]["items"] >= c1["items"]
    assert client.get(f"{API}/concepts/tree", params={"paper": 3}).status_code == 404


def test_concept_detail(client: TestClient, seed: Seed) -> None:
    concept_id = seed.concepts["P1/M1/C1/U1"]
    response = client.get(f"{API}/concepts/{concept_id}")
    assert response.status_code == 200
    body = response.json()
    assert [a["path"] for a in body["ancestors"]] == ["P1", "P1/M1", "P1/M1/C1"]
    assert {c["path"] for c in body["children"]} == {"P1/M1/C1/U1/T1", "P1/M1/C1/U1/T2"}
    assert body["marks"] == [] and body["progress"][0]["total"] == 2
    chapter = client.get(f"{API}/concepts/{seed.concepts['P1/M1/C1']}").json()
    assert chapter["links"][0]["kind"] == "corrigendum"
    assert client.get(f"{API}/concepts/999999").status_code == 404


def test_documents_list_and_detail(client: TestClient, seed: Seed) -> None:
    listing = client.get(f"{API}/documents", params={"category": "mtp"}).json()
    assert [d["id"] for d in listing["items"]] == [seed.documents["mtp-p1"]]
    mtp = listing["items"][0]
    assert mtp["mockable"] is True and mtp["items"] == 5 and mtp["attempt"] == "2026-11"
    assert listing["next_cursor"] is None
    only_rtp = client.get(f"{API}/documents", params={"paper": 1, "attempt": "2026-11"}).json()
    assert len(only_rtp["items"]) == 2
    mockable = client.get(f"{API}/documents", params={"mockable": "true"}).json()
    assert [d["id"] for d in mockable["items"]] == [seed.documents["mtp-p1"]]
    first = client.get(f"{API}/documents", params={"limit": 3}).json()
    assert len(first["items"]) == 3 and first["next_cursor"]
    rest = client.get(
        f"{API}/documents", params={"limit": 200, "cursor": first["next_cursor"]}
    ).json()
    assert not {d["id"] for d in first["items"]} & {d["id"] for d in rest["items"]}
    detail = client.get(f"{API}/documents/{seed.documents['rtp-p1']}").json()
    assert detail["source_url"].endswith("rtp-p1.pdf")
    assert [link["note"] for link in detail["links"]] == ["Answer 2: key corrected"]
    assert client.get(f"{API}/documents/{seed.documents['mtp-p1']}").json()["max_marks"] == "20.00"
    assert client.get(f"{API}/documents/999999").status_code == 404
    bad = client.get(f"{API}/documents", params={"cursor": "!!"})
    assert bad.status_code == 400 and bad.json()["code"] == "bad_cursor"


def test_document_page_renders_a_png(
    client: TestClient, engine: Engine, api_settings: Settings
) -> None:
    pdf = pymupdf.open()  # type: ignore[no-untyped-call]
    pdf.new_page().insert_text((72, 72), "hello")
    digest = BlobStore(api_settings.blob_root).put(pdf.tobytes())
    with Session(engine) as session:
        source = SourceItem(
            url="https://example.test/tiny.pdf",
            listing_url="https://example.test/",
            category="rtp",
            title="Tiny",
            status="downloaded",
            sha256=digest,
        )
        session.add(source)
        session.flush()
        document = Document(sha256=digest, source_item_id=source.id, page_count=1, byte_size=1)
        session.add(document)
        session.commit()
        document_id = document.id
    response = client.get(f"{API}/documents/{document_id}/pages/1")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")
    assert (api_settings.cache_root / "renders" / digest / "1.png").exists()
    missing_page = client.get(f"{API}/documents/{document_id}/pages/2")
    assert missing_page.status_code == 404 and missing_page.json()["code"] == "not_found"
    assert client.get(f"{API}/documents/999999/pages/1").status_code == 404


def test_page_of_a_document_without_a_stored_file_is_404(client: TestClient, seed: Seed) -> None:
    response = client.get(f"{API}/documents/{seed.documents['rtp-p1']}/pages/1")
    assert response.status_code == 404 and response.json()["code"] == "blob_missing"


def test_items_filters_and_pagination(client: TestClient, seed: Seed) -> None:
    chapter = seed.concepts["P1/M1/C1"]
    items = client.get(f"{API}/items", params={"concept": chapter, "limit": 200}).json()["items"]
    names = {i["id"] for i in items}
    assert seed.items["mcq1"] in names and seed.items["mtp_q3"] in names
    assert seed.items["mtp_q2a"] not in names and seed.items["tds"] not in names
    first = items[0]
    assert {"id", "document", "excerpt", "primary_concept", "tag_status", "outdated"} <= set(first)
    assert first["primary_concept"]["path"].startswith("P1/M1/C1")
    mcqs = client.get(f"{API}/items", params={"kind": "mcq", "status": "published"}).json()
    assert {i["number"] for i in mcqs["items"]} == {"1", "2"}
    leftover = client.get(f"{API}/items", params={"tag_status": "leftover"}).json()["items"]
    assert [i["id"] for i in leftover] == [seed.items["leftover"]]
    outdated = client.get(f"{API}/items", params={"outdated": "true"}).json()["items"]
    assert [i["id"] for i in outdated] == [seed.items["outdated"]]
    top = client.get(
        f"{API}/items", params={"document": seed.documents["mtp-p1"], "top_level": "true"}
    ).json()["items"]
    assert [i["number"] for i in top] == ["1", "2", "3"]
    page = client.get(f"{API}/items", params={"limit": 4}).json()
    assert len(page["items"]) == 4 and page["next_cursor"]
    rest = client.get(f"{API}/items", params={"cursor": page["next_cursor"], "limit": 200}).json()
    assert min(i["id"] for i in rest["items"]) > max(i["id"] for i in page["items"])
    assert client.get(f"{API}/items", params={"concept": 999999}).status_code == 404


def test_items_text_query(client: TestClient, cited: Seed) -> None:
    by_key = client.get(f"{API}/items", params={"q": "section 393"}).json()["items"]
    assert [i["id"] for i in by_key] == [cited.items["tds"]]
    by_words = client.get(f"{API}/items", params={"q": "sale leaseback"}).json()["items"]
    assert cited.items["leftover"] in {i["id"] for i in by_words}


def test_item_detail(client: TestClient, seed: Seed, engine: Engine) -> None:
    me = client.get(f"{API}/me").json()
    with Session(engine) as session:
        session.add(Note(account_id=me["account_id"], item_id=seed.items["mcq2"], body="n"))
        session.add(Flag(account_id=me["account_id"], item_id=seed.items["mcq2"], reason="key?"))
        session.commit()
    body = client.get(f"{API}/items/{seed.items['mcq2']}").json()
    assert body["mcq_key"] == "A" and len(body["mcq_options"]) == 4
    assert body["pages"] == {"document_id": seed.documents["rtp-p1"], "start": 1, "end": 1}
    assert body["answer_pages"] is None and body["blocks"] == []
    assert body["tags"][0]["primary"] is True and body["tags"][0]["method"] == "citation"
    assert body["tags"][0]["evidence"] == {"seed": True}
    assert body["links"][0]["kind"] == "corrigendum" and body["links"][0]["item_id"] == body["id"]
    assert body["open_flags"] == 1 and body["notes"] == 1
    parent = client.get(f"{API}/items/{seed.items['mtp_q2']}").json()
    assert [c["number"] for c in parent["children"]] == ["(a)", "(b)"]
    old = client.get(f"{API}/items/{seed.items['outdated']}").json()
    assert old["outdated"] is True and "repealed_act" in old["outdated_reason"]
    left = client.get(f"{API}/items/{seed.items['leftover']}").json()
    assert left["tag_status"] == "leftover" and "margin" in left["tag_note"]
    assert client.get(f"{API}/items/999999").status_code == 404


# 20 fixed queries: (query, expected item names that must be among the hits, none = no hits)
EXTRA = [
    ("sa700", "Form an opinion on the financial statements as required by SA 700.", "audit"),
    ("indas12", "Explain deferred tax assets under Ind AS 12.", "tax"),
    ("as2", "Valuation of inventories as per AS 2.", "inventory"),
    ("it1961", "Deduction under section 80C of the Income-tax Act, 1961.", "deduction"),
    ("gst", "Time of supply under section 12 of the CGST Act.", "supply"),
]
QUERIES: list[tuple[str, set[str]]] = [
    ("section 194J", {"outdated"}),
    ("sec 194J", {"outdated"}),
    ("section 393", {"tds"}),
    ("section 393 of the Income-tax Act, 2025", {"tds"}),
    ("Ind AS 115", {"leftover", "mtp_q2b"}),
    ("Ind AS 12", {"indas12"}),
    ("SA 700", {"sa700"}),
    ("SA700", {"sa700"}),
    ("AS 2", {"as2"}),
    ("section 80C", {"it1961"}),
    ("section 12 CGST", {"gst"}),
    ("deferred tax", {"indas12"}),
    ("inventories", {"mcq1", "as2"}),
    ("sale and leaseback", {"leftover", "mtp_q2b"}),
    ("lessee right-of-use", {"mtp_q2a"}),
    ("tds contract payments", {"tds"}),
    ("depreciation property plant equipment", {"mtp_q3"}),
    ("FIFO", {"illustration"}),
    ("lower of cost and NRV", {"mtp_q1"}),
    ("zzzz nothing matches", set()),
]


def _add_extra(engine: Engine, seed: Seed) -> None:
    with Session(engine) as session:
        for name, text, _ in EXTRA:
            item = Item(
                document_id=seed.documents["rtp-p4"],
                kind="question",
                number=f"X-{name}",
                ordinal=50,
                page_start=1,
                page_end=1,
                question_text=text,
                status="published",
                tag_status="leftover",
                tag_note="seed",
            )
            session.add(item)
            session.flush()
            seed.items[name] = item.id
        save_citations(session, load_items(session))
        session.commit()


def test_twenty_fixed_queries(client: TestClient, engine: Engine, cited: Seed) -> None:
    _add_extra(engine, cited)
    for query, expected in QUERIES:
        response = client.get(f"{API}/search", params={"q": query, "limit": 20})
        assert response.status_code == 200, query
        body = response.json()
        found = {h["item"]["id"] for h in body["items"]}
        wanted = {cited.items[name] for name in expected}
        if expected:
            assert wanted <= found, (query, body["keys"], body["words"])
        else:
            assert not found, query


def test_search_parses_keys_and_ranks(client: TestClient, cited: Seed) -> None:
    body = client.get(f"{API}/search", params={"q": "section 194J"}).json()
    assert {"IT1961:194J", "IT2025:194J"} <= set(body["keys"])
    hit = body["items"][0]
    assert hit["item"]["id"] == cited.items["outdated"]
    assert "IT1961:194J" in hit["matched_keys"] and hit["rank"] >= 1
    assert hit["item"]["outdated"] is True
    by_words = client.get(f"{API}/search", params={"q": "leaseback sale"}).json()
    assert by_words["keys"] == [] and by_words["words"] == ["leaseback", "sale"]
    assert by_words["items"] and by_words["items"][0]["matched_keys"] == []
    in_paper = client.get(f"{API}/search", params={"q": "inventories", "paper": 4}).json()
    assert in_paper["items"] == []
    concepts = client.get(f"{API}/search", params={"q": "inventories"}).json()["concepts"]
    assert all("inventor" in c["title"].lower() for c in concepts)
    assert client.get(f"{API}/search", params={"q": ""}).status_code == 422


def test_item_citation_fill_is_idempotent(engine: Engine, cited: Seed) -> None:
    with Session(engine) as session:
        before = session.scalar(select(func.count()).select_from(ItemCitation))
        assert before and before > 0
        assert save_citations(session, load_items(session)) == (0, 0)
        keys = set(
            session.scalars(
                select(ItemCitation.key).where(ItemCitation.item_id == cited.items["outdated"])
            )
        )
        assert keys == {"IT1961:194J"} or "IT1961:194J" in keys


def test_status(client: TestClient, seed: Seed) -> None:
    body = client.get(f"{API}/status").json()
    assert body["documents"]["mtp"] == 1 and body["documents"]["rtp"] == 2
    assert body["items"]["attention"] == 1 and body["items"]["leftover"] == 1
    assert body["items"]["outdated"] == 1 and body["items"]["published"] >= 10
    assert body["concepts"]["P1"] > 5 and "P4" in body["concepts"]
    assert body["attention"] == {"extract": 1, "leftover": 1, "flag": 0}
    assert isinstance(body["runs"], list)
    cells = {(c["category"], c["row"], c["column"]): c for c in body["completeness"]}
    assert cells[("rtp", "P1", "2026-11")] == {
        "category": "rtp", "row": "P1", "column": "2026-11",
        "have": 1, "discovered": 1, "state": "ok",
    }  # fmt: skip
    assert cells[("rtp", "P2", "2026-11")]["state"] == "missing"
    assert {c["state"] for c in body["completeness"]} <= {
        "ok",
        "partial",
        "missing",
        "not_published",
    }


def test_manual_tag_and_items_are_visible_to_every_account(
    app: FastAPI, client: TestClient, seed: Seed
) -> None:
    with TestClient(app) as other:
        sign_in(other, "dev|other")
        assert other.get(f"{API}/items/{seed.items['mcq1']}").status_code == 200


def test_primary_tags_have_one_primary_per_item(engine: Engine, seed: Seed) -> None:
    with Session(engine) as session:
        duplicates: Any = session.execute(
            select(ItemConcept.item_id)
            .where(ItemConcept.is_primary.is_(True))
            .group_by(ItemConcept.item_id)
            .having(func.count() > 1)
        ).all()
        assert duplicates == []
        assert Decimal("20") == session.scalar(
            select(Document.max_marks).where(Document.id == seed.documents["mtp-p1"])
        )


def test_backfill_citations_without_retagging(engine: Engine, seed: Seed) -> None:
    from castudy.concepts.run import run_citations

    with Session(engine) as session:
        added, removed = run_citations(session)
        assert added > 0 and removed == 0
        assert run_citations(session) == (0, 0)
        tagged = session.scalar(
            select(func.count()).select_from(Item).where(Item.tag_signature.is_not(None))
        )
        assert tagged == 0  # tag signatures untouched: no tagger version bump


def test_concepts_found_by_a_cited_key(client: TestClient, engine: Engine, cited: Seed) -> None:
    """C5: a key-only query ("Ind AS 115") finds concepts whose title cites it."""
    target = cited.concepts["P1/M1/C2"]
    with Session(engine) as session:
        concept = session.get(Concept, target)
        assert concept is not None
        concept.title = "IND AS 115 REVENUE FROM CONTRACTS WITH CUSTOMERS"
        session.commit()
    body = client.get(f"{API}/search", params={"q": "Ind AS 115"}).json()
    assert body["words"] == [] and [c["id"] for c in body["concepts"]] == [target]
    assert client.get(f"{API}/search", params={"q": "Ind AS 11"}).json()["concepts"] == []
    in_p4 = client.get(f"{API}/search", params={"q": "Ind AS 115", "paper": 4}).json()
    assert in_p4["concepts"] == []
