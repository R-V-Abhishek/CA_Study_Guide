"""Content packs (R1 contract 5): manual primary tags by natural keys."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from castudy.concepts.manual import set_manual_primary
from castudy.content.pack import (
    PACK_FORMAT,
    ConceptKey,
    ItemKey,
    ManualTag,
    Pack,
    export_pack,
    import_pack,
)
from castudy.db.models import ItemConcept
from castudy.testing.api import Seed, seed_library, sha


@pytest.fixture
def db(engine: Engine) -> tuple[Session, Seed]:
    session = Session(engine)
    seed = seed_library(session)
    session.commit()
    return session, seed


def pack_of(*tags: ManualTag) -> Pack:
    return Pack(format=PACK_FORMAT, version=1, created_at=datetime.now(UTC), manual_tags=tags)


def part_b_to(path: str) -> ManualTag:
    return ManualTag(
        item=ItemKey(document_sha256=sha("mtp-p1"), numbers=("2", "(b)")),
        concept=ConceptKey(edition="2027-05", path=path),
        evidence={"manual": True, "source": "test"},
    )


def primary(session: Session, item_id: int) -> tuple[int, str]:
    row = session.scalars(
        select(ItemConcept).where(ItemConcept.item_id == item_id, ItemConcept.is_primary)
    ).one()
    return row.concept_id, row.method


def test_export_keys_parts_by_their_number_chain(db: tuple[Session, Seed]) -> None:
    session, seed = db
    set_manual_primary(session, seed.items["mtp_q2b"], seed.concepts["P1/M1/C1"], {"manual": True})
    session.commit()
    pack = export_pack(session)
    assert [(t.item.numbers, t.item.document_sha256, t.concept.path) for t in pack.manual_tags] == [
        (("2", "(b)"), sha("mtp-p1"), "P1/M1/C1")
    ]
    assert Pack.model_validate_json(pack.model_dump_json()) == pack


def test_import_applies_once_then_is_unchanged(db: tuple[Session, Seed]) -> None:
    session, seed = db
    pack = pack_of(part_b_to("P1/M1/C1"))
    first = import_pack(session, pack)
    session.commit()
    assert (first.applied, first.unchanged, first.unresolved) == (1, 0, [])
    assert primary(session, seed.items["mtp_q2b"]) == (seed.concepts["P1/M1/C1"], "manual")
    again = import_pack(session, pack)
    assert (again.applied, again.unchanged) == (0, 1)


def test_import_keeps_the_targets_own_pick(db: tuple[Session, Seed]) -> None:
    session, seed = db
    own = seed.concepts["P1/M1/C2"]
    set_manual_primary(session, seed.items["mtp_q2b"], own, {"manual": True, "account_id": 1})
    session.commit()
    report = import_pack(session, pack_of(part_b_to("P1/M1/C1")))
    assert report.applied == 0 and len(report.kept_target) == 1
    assert primary(session, seed.items["mtp_q2b"]) == (own, "manual")


def test_import_reports_unresolved_keys(db: tuple[Session, Seed]) -> None:
    session, _ = db
    missing_item = part_b_to("P1/M1/C1").model_copy(
        update={"item": ItemKey(document_sha256=sha("mtp-p1"), numbers=("9",))}
    )
    missing_concept = part_b_to("P9/nowhere")
    report = import_pack(session, pack_of(missing_item, missing_concept))
    assert report.applied == 0
    assert [u.split(": ", 1)[1] for u in report.unresolved] == ["no item", "no concept P9/nowhere"]
