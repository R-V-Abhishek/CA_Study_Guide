"""The browser-test seed (F1/F2 L0): every seeded page renders, and the S2 cases exist."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from castudy.db.models import Document
from castudy.settings import Settings
from castudy.testing.browser_seed import TABLE_ANSWER, seed_browser
from tests.api.conftest import sign_in

API = "/api"


def test_every_seeded_page_renders_and_items_carry_a_block(
    engine: Engine, api_settings: Settings, anon: TestClient
) -> None:
    with Session(engine) as session:
        seed = seed_browser(session, api_settings.blob_root)
        session.commit()
        documents = session.execute(select(Document.id, Document.page_count)).all()
        assert session.scalar(select(func.count()).select_from(Document)) == len(seed.documents)
    sign_in(anon)
    rendered = 0
    for document_id, pages in documents:
        for page in range(1, pages + 1):
            response = anon.get(f"{API}/documents/{document_id}/pages/{page}")
            assert response.status_code == 200, (document_id, page, response.text)
            assert response.headers["content-type"] == "image/png"
            rendered += 1
    assert rendered == sum(pages for _, pages in documents) > 0

    item = anon.get(f"{API}/items/{seed.items['mcq1']}").json()
    assert item["blocks"] == [
        {"document_id": seed.documents["rtp-p1"], "page_no": 1, "bbox": [72.0, 129.0, 300.0, 143.0]}
    ]
    assert anon.get(f"{API}/items/{seed.items['no_answer']}").json()["answer_text"] is None
    table = anon.get(f"{API}/items/{seed.items['table_answer']}").json()
    assert table["answer_text"] == TABLE_ANSWER
