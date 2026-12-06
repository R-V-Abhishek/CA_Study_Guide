"""Seed data for API tests (B4 L0): B3's fixture trees plus a few synthetic documents and items.

No ICAI text. The seed covers every shape the API serves: MCQs, an illustration, an MTP with a
top-level choice group and a question with parts, a leftover with a best guess, an
extract-attention item, an outdated item with a citation, weightages and a corrigendum link.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from castudy.concepts.models import EDITION, Weightage
from castudy.concepts.store import concept_ids, save_weightages, upsert_tree
from castudy.db.models import Corrigendum, Document, Item, ItemConcept, SourceItem
from castudy.testing.concepts import P1_C2, P1_U1, P1_U2, P4_C1, P4_C2, fixture_trees, sha

TAGGER = "4"
EXERCISED: set[tuple[str, str]] = set()  # (method, path) seen by tests, for route coverage


@dataclass
class Seed:
    concepts: dict[str, int]  # path -> id
    documents: dict[str, int] = field(default_factory=dict)  # name -> id
    items: dict[str, int] = field(default_factory=dict)  # name -> id


def _document(
    session: Session,
    seed: Seed,
    name: str,
    *,
    category: str,
    paper: int,
    digest: str | None = None,
    attempt: str | None = None,
    pages: int = 4,
    **extra: Any,
) -> int:
    digest = digest or sha(name)
    source = SourceItem(
        url=f"https://example.test/{name}.pdf",
        listing_url="https://example.test/",
        category=category,
        title=name.replace("-", " ").title(),
        paper=paper,
        attempt=attempt,
        edition=EDITION if category == "study_material" else None,
        status="downloaded",
        sha256=digest,
        role="combined",
    )
    session.add(source)
    session.flush()
    doc = Document(
        sha256=digest,
        source_item_id=source.id,
        page_count=pages,
        byte_size=1000,
        extract_status="ok",
        **extra,
    )
    session.add(doc)
    session.flush()
    seed.documents[name] = doc.id
    return doc.id


def _item(
    session: Session,
    seed: Seed,
    name: str,
    document: str,
    number: str,
    *,
    kind: str = "question",
    parent: str | None = None,
    ordinal: int = 1,
    question: str,
    answer: str | None = None,
    tag: tuple[str, str] | None = None,  # (path, method) of the primary tag
    **extra: Any,
) -> int:
    values: dict[str, Any] = {
        "status": "published",
        "page_start": 1,
        "page_end": 1,
        "tag_status": "tagged" if tag else None,
        **extra,
    }
    item = Item(
        document_id=seed.documents[document],
        parent_item_id=seed.items[parent] if parent else None,
        kind=kind,
        number=number,
        ordinal=ordinal,
        question_text=question,
        answer_text=answer,
        **values,
    )
    session.add(item)
    session.flush()
    seed.items[name] = item.id
    if tag:
        path, method = tag
        session.add(
            ItemConcept(
                item_id=item.id,
                concept_id=seed.concepts[path],
                method=method,
                score=1.0,
                is_primary=True,
                evidence={"seed": True},
                tagger_version=TAGGER,
            )
        )
    return item.id


def seed_library(session: Session) -> Seed:
    """Write the seed; the caller commits."""
    material = {P1_U1: "p1-u1", P1_U2: "p1-u2", P1_C2: "p1-c2", P4_C1: "p4-c1", P4_C2: "p4-c2"}
    seed = Seed(concepts={})
    for digest, name in material.items():
        paper = 4 if name.startswith("p4") else 1
        _document(session, seed, name, category="study_material", paper=paper, digest=digest)
    for tree in fixture_trees().values():
        upsert_tree(session, tree, {sha: seed.documents[n] for sha, n in material.items()})
    seed.concepts = concept_ids(session, EDITION)
    save_weightages(
        session,
        EDITION,
        [
            Weightage(path="P1/M1/C1", section="P1-I", low=20, high=30, share=60),
            Weightage(path="P1/M1/C2", section="P1-II", low=10, high=20, share=40),
            Weightage(path="P4/M1/C1", section="P4-I", low=40, high=50, share=50),
            Weightage(path="P4/M1/C2", section="P4-I", low=40, high=50, share=50),
        ],
    )

    _document(session, seed, "rtp-p1", category="rtp", paper=1, attempt="2026-11")
    _document(
        session,
        seed,
        "mtp-p1",
        category="mtp",
        paper=1,
        attempt="2026-11",
        max_marks=Decimal("20"),
        choices=[{"numbers": ["2", "3"], "pick": 1}],
    )
    _document(session, seed, "rtp-p4", category="rtp", paper=4, attempt="2024-05")

    options = ["Cost", "Lower of cost and NRV", "NRV", "Fair value"]
    mcq: dict[str, Any] = {"kind": "mcq", "mcq_options": options}
    _item(session, seed, "mcq1", "rtp-p1", "1", ordinal=1, mcq_key="B", marks=Decimal("2"),
          question="Inventories are measured at?", tag=("P1/M1/C1/U1/T1", "source"),
          **mcq)  # fmt: skip
    _item(session, seed, "mcq2", "rtp-p1", "2", ordinal=2, mcq_key="A", marks=Decimal("2"),
          question="Which cost formula is permitted for interchangeable items?",
          tag=("P1/M1/C1/U1/T2", "citation"), **mcq)  # fmt: skip
    _item(session, seed, "illustration", "p1-u1", "Illustration 1", kind="illustration",
          question="Compute the cost of inventories using FIFO.", answer="FIFO cost is 100.",
          tag=("P1/M1/C1/U1/T2", "source"))  # fmt: skip
    _item(session, seed, "leftover", "rtp-p1", "3", ordinal=3, marks=Decimal("5"),
          question="Discuss the accounting for a sale and leaseback.",
          answer="Apply Ind AS 115 to decide whether the transfer is a sale.",
          tag_status="leftover",
          tag_note="lexical margin 0.05 < 0.10: P1/M1/C2 vs P1/M1/C1")  # fmt: skip
    _item(session, seed, "attention", "rtp-p1", "4", ordinal=4, kind="mcq", status="attention",
          question="An MCQ whose key is missing.", mcq_options=["a", "b", "c", "d"],
          checks={"failed": [{"name": "mcq", "detail": "no key"}], "warnings": []},
          tag=("P1/M1/C1/U2", "lexical"))  # fmt: skip

    _item(session, seed, "mtp_q1", "mtp-p1", "1", ordinal=1, marks=Decimal("10"),
          question="Explain the measurement of inventories.", answer="Lower of cost and NRV.",
          tag=("P1/M1/C1/U1/T1", "lexical"))  # fmt: skip
    _item(session, seed, "mtp_q2", "mtp-p1", "2", ordinal=2, marks=Decimal("10"),
          question="Answer both parts on leases.", tag=("P1/M1/C2", "lexical"))  # fmt: skip
    _item(session, seed, "mtp_q2a", "mtp-p1", "(a)", parent="mtp_q2", ordinal=1,
          marks=Decimal("5"), question="Lessee accounting at commencement.",
          answer="Recognise a right-of-use asset.", tag=("P1/M1/C2/T1", "lexical"))  # fmt: skip
    _item(session, seed, "mtp_q2b", "mtp-p1", "(b)", parent="mtp_q2", ordinal=2,
          marks=Decimal("5"), question="Sale and leaseback.", answer="Ind AS 115 test.",
          tag=("P1/M1/C2/T2", "lexical"))  # fmt: skip
    _item(session, seed, "mtp_q3", "mtp-p1", "3", ordinal=3, marks=Decimal("10"),
          question="Depreciation of property, plant and equipment.",
          answer="Over the useful life.", tag=("P1/M1/C1/U2", "lexical"))  # fmt: skip

    _item(session, seed, "outdated", "rtp-p4", "1", marks=Decimal("4"),
          question="Discuss TDS on fees for professional services under section 194J.",
          answer="Tax is deductible under section 194J of the Income-tax Act, 1961.",
          tag=("P4/M1/C2/T1", "citation"), outdated=True,
          outdated_reason="may be outdated: repealed_act: cites IT1961:194J")  # fmt: skip
    _item(session, seed, "tds", "rtp-p4", "2", ordinal=2, marks=Decimal("4"),
          question="Rates of TDS on contract payments under section 393.",
          answer="Section 393 of the Income-tax Act, 2025 prescribes the rates.",
          tag=("P4/M1/C2/T1", "citation"))  # fmt: skip

    session.add(
        Corrigendum(
            document_id=seed.documents["rtp-p1"],
            concept_id=seed.concepts["P1/M1/C1"],
            kind="corrigendum",
            note="Answer 2: key corrected",
            item_id=seed.items["mcq2"],
        )
    )
    session.flush()
    return seed
