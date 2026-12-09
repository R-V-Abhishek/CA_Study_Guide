"""The browser-test seed (F1/F2 L0): `seed_library` plus what the F1 and F2 flows need.

Kept apart from `seed_library` because the API tests assert its exact counts. Adds:
- a generated neutral PDF for every seeded document, stored in `blob_root`, so source pages
  render on the disposable server (documents are re-pointed at the generated blob's digest);
- block references on the reader's items, so the source-page highlight has a bbox to draw;
- an item with no answer text, and one whose answer is a space-aligned computation table
  (the S2 answer-layout cases);
- a second leftover with a best guess, so each browser of a run can tag one (the database is
  shared by Chromium and WebKit);
- `item_citation` rows, as `caf2 tag` leaves them, so section-key search finds items.

No ICAI text: every page and answer is invented.
"""

from decimal import Decimal
from pathlib import Path

import pymupdf
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from castudy.concepts.store import load_items, save_citations
from castudy.db.models import Document, Item, SourceItem
from castudy.store.blob_store import BlobStore
from castudy.testing.api import Seed, _item, seed_library

# Lines are drawn at these PDF-point positions; block refs below point at them.
LINE_Y = (96.0, 140.0, 184.0)
TABLE_ANSWER = """Statement of cost
Particulars   Amount (₹)
Opening stock   1,20,000
Add: Purchases during the year   4,80,000
Less: Closing stock   (1,50,000)
Cost of goods sold   4,50,000
(i) Cost of goods sold equals opening stock plus purchases less closing stock.
(ii) Closing stock is valued at the lower of cost and net realisable value."""


def _pdf(title: str, pages: int) -> bytes:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    for number in range(1, pages + 1):
        page = doc.new_page(width=595, height=842)  # A4 in points
        page.insert_text((72, 60), f"{title}: sample page {number} of {pages}", fontsize=14)
        for i, y in enumerate(LINE_Y, start=1):
            page.insert_text((72, y), f"Sample line {i} on page {number}.", fontsize=11)
    data: bytes = doc.tobytes()  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return data


def seed_browser(session: Session, blob_root: Path) -> Seed:
    """Write the seed and its blobs; the caller commits."""
    seed = seed_library(session)
    store = BlobStore(blob_root)
    rows = session.execute(
        select(Document, SourceItem).join(SourceItem, SourceItem.id == Document.source_item_id)
    ).all()
    for document, source in rows:
        digest = store.put(_pdf(source.title or f"Document {document.id}", document.page_count))
        session.execute(update(Document).where(Document.id == document.id).values(sha256=digest))
        session.execute(update(SourceItem).where(SourceItem.id == source.id).values(sha256=digest))
    # The reader's highlight: line 2 of page 1 for every seeded item.
    block = {
        "refs": [
            {"doc": "primary", "page": 1, "bbox": [72.0, LINE_Y[1] - 11, 300.0, LINE_Y[1] + 3]}
        ]
    }
    session.execute(update(Item).values(blocks=block))
    _item(session, seed, "no_answer", "rtp-p4", "3", ordinal=3, marks=Decimal("6"),
          question="Explain the time of supply for a continuous service.",
          tag=("P4/M1/C2/T1", "source"))  # fmt: skip
    _item(session, seed, "table_answer", "p1-u1", "Illustration 2", kind="illustration",
          ordinal=2, question="Prepare a statement of cost of goods sold.",
          answer=TABLE_ANSWER, tag=("P1/M1/C1/U1/T1", "source"))  # fmt: skip
    _item(session, seed, "leftover2", "rtp-p1", "5", ordinal=5, marks=Decimal("5"),
          question="Discuss the accounting for a lease modification.",
          answer="Remeasure the lease liability at the effective date of the modification.",
          tag_status="leftover",
          tag_note="lexical margin 0.04 < 0.10: P1/M1/C2 vs P1/M1/C1")  # fmt: skip
    session.flush()
    save_citations(session, load_items(session))
    session.flush()
    return seed
