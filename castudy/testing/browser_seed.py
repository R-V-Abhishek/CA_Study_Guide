"""The browser-test seed (F1/F2 L0): `seed_library` plus what the F1 and F2 flows need.

Kept apart from `seed_library` because the API tests assert its exact counts. Adds:
- a generated neutral PDF for every seeded document, stored in `blob_root`, so source pages
  render on the disposable server (documents are re-pointed at the generated blob's digest);
- block references on the reader's items, so the source-page highlight has a bbox to draw;
- an item with no answer text, and one whose answer is a space-aligned computation table
  (the S2 answer-layout cases);
- a second leftover with a best guess, so each browser of a run can tag one (the database is
  shared by Chromium and WebKit);
- `item_citation` rows, as `caf2 tag` leaves them, so section-key search finds items;
- F12 polish: a question paper with no items (Practice hides it), and the account
  `POLISH_SUBJECT` with a v1-imported mock and today's plan across two papers and three
  chapters, two of its entries rolled over from yesterday (the Today grouping).

No ICAI text: every page and answer is invented.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pymupdf
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from castudy.api.context import OWNER_TIMEZONE
from castudy.concepts.store import load_items, save_citations
from castudy.db.models import Account, Document, Item, MockSession, PlanEntry, SourceItem
from castudy.store.blob_store import BlobStore
from castudy.testing.analysis_seed import analyse_seed, seed_exam_analysis
from castudy.testing.api import Seed, _document, _item, seed_library

POLISH_SUBJECT = "dev|polish"
# (path, pass, rolled over from yesterday): today's plan for POLISH_SUBJECT.
POLISH_PLAN = (
    ("P1/M1/C1/U1/T1", 1, True),
    ("P1/M1/C1/U1/T2", 1, True),
    ("P1/M1/C1/U2", 1, False),
    ("P1/M1/C2/T1", 1, False),
    ("P4/M1/C1/T1", 1, False),
)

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
    seed_exam_analysis(session, seed)
    _document(session, seed, "qp-p1", category="question_paper", paper=1, attempt="2025-11")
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
    _seed_polish_account(session, seed)
    session.flush()
    save_citations(session, load_items(session))
    session.flush()
    analyse_seed(session)  # the A1 tables for paper 2, built by the real code
    return seed


def _seed_polish_account(session: Session, seed: Seed) -> None:
    """POLISH_SUBJECT: an imported v1 mock and today's grouped plan (F12 polish L0)."""
    account = Account(auth_subject=POLISH_SUBJECT, display_name="Polish")
    session.add(account)
    session.flush()
    taken = datetime.now(OWNER_TIMEZONE) - timedelta(days=72)
    session.add(
        MockSession(
            account_id=account.id,
            document_id=None,
            started_at=taken,
            finished_at=taken,  # the v1 importer sets both to the day it was taken
            max_marks=Decimal("100"),
            score=Decimal("65"),
            composition={
                "v1": {"label": "MTP Series 1 (Sep 2026)", "paper": "P4", "attempt": None,
                       "notes": ""}
            },
        )
    )  # fmt: skip
    today = datetime.now(OWNER_TIMEZONE).date()
    for path, pass_no, rolled in POLISH_PLAN:
        session.add(
            PlanEntry(
                account_id=account.id,
                concept_id=seed.concepts[path],
                pass_no=pass_no,
                day=today,
                planned_day=today - timedelta(days=1) if rolled else today,
                origin="auto",
            )
        )
