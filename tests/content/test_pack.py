"""Content packs (R1 contract 5): manual primary tags and published sheets by natural keys."""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session

from castudy.concepts.manual import set_manual_primary
from castudy.concepts.models import EDITION
from castudy.concepts.store import concept_ids
from castudy.content.pack import (
    PACK_FORMAT,
    ConceptKey,
    ItemKey,
    ManualTag,
    Pack,
    PackCite,
    _item_numbers,
    export_pack,
    import_pack,
)
from castudy.db.migrate import upgrade
from castudy.db.models import (
    SCHEMA,
    Account,
    Attempt,
    Document,
    ExaminerComment,
    Flag,
    ItemConcept,
    Note,
    PlanEntry,
    Sheet,
    SheetBlock,
    SheetCite,
    StudyLog,
)
from castudy.testing.api import Seed, seed_library
from castudy.testing.concepts import P1_U1, sha
from castudy.testing.pg_sandbox import PostgresSandbox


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


@pytest.mark.parametrize("earlier", [{"source": "a1-lane-d", "account_id": 1}, {"imported": True}])
def test_import_replaces_a_scripted_or_imported_tag(
    db: tuple[Session, Seed], earlier: dict[str, object]
) -> None:
    session, seed = db
    item = seed.items["mtp_q2b"]
    set_manual_primary(session, item, seed.concepts["P1/M1/C2"], {"manual": True, **earlier})
    session.commit()
    report = import_pack(session, pack_of(part_b_to("P1/M1/C1")))
    assert (report.applied, report.replaced, report.kept_target) == (0, 1, [])
    assert primary(session, item) == (seed.concepts["P1/M1/C1"], "manual")


def test_import_reports_unresolved_keys(db: tuple[Session, Seed]) -> None:
    session, _ = db
    missing_item = part_b_to("P1/M1/C1").model_copy(
        update={"item": ItemKey(document_sha256=sha("mtp-p1"), numbers=("9",))}
    )
    missing_concept = part_b_to("P9/nowhere")
    report = import_pack(session, pack_of(missing_item, missing_concept))
    assert report.applied == 0
    assert [u.split(": ", 1)[1] for u in report.unresolved] == ["no item", "no concept P9/nowhere"]


# --- sheets (R1) ------------------------------------------------------------------------------

UNIT = "P1/M1/C1/U1"
TOPIC = "P1/M1/C1/U1/T2"
SIGNATURE = "a" * 64


@pytest.fixture
def target(pg: PostgresSandbox, request: pytest.FixtureRequest) -> Iterator[Session]:
    """A second disposable database holding the same library under shifted ids."""
    name = f"t_{abs(hash(request.node.nodeid)) % 10**12}_target"
    admin = create_engine(pg.url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    url = pg.url(name).render_as_string(hide_password=False)
    upgrade(url)
    engine = create_engine(url)
    with Session(engine) as session:
        for table in ("document", "item", "concept", "examiner_comment", "source_item"):
            session.execute(
                text(f"SELECT setval(pg_get_serial_sequence('{SCHEMA}.{table}', 'id'), 5000)")
            )
        session.commit()
        seed_library(session)
        session.commit()
        yield session
    engine.dispose()
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


def item_ids(session: Session) -> dict[str, int]:
    """Ids of two seed items, found by natural key."""
    by_key = {key: item_id for item_id, key in _item_numbers(session).items()}
    return {
        "q1": by_key[(sha("mtp-p1"), ("1",))],
        "q2b": by_key[(sha("mtp-p1"), ("2", "(b)"))],
    }


def doc_ids(session: Session) -> dict[str, int]:
    docs = {sha_: doc_id for doc_id, sha_ in session.execute(select(Document.id, Document.sha256))}
    return {"mtp": docs[sha("mtp-p1")], "unit": docs[P1_U1]}


def add_comment(session: Session, number: str | None, paper: int = 1) -> int:
    row = ExaminerComment(
        document_id=doc_ids(session)["mtp"],
        paper=paper,
        attempt="2026-11",
        number=number,
        text="Invented comment.",
        page_start=1,
        page_end=1,
    )
    session.add(row)
    session.flush()
    return row.id


def add_sheet(session: Session, *, status: str = "published") -> Sheet:
    concepts = concept_ids(session, EDITION)
    items = item_ids(session)
    comment = add_comment(session, "Q2")
    unit = doc_ids(session)["unit"]
    sheet = Sheet(
        concept_id=concepts[UNIT],
        paper=1,
        edition=EDITION,
        title="Invented unit",
        format_version=1,
        status=status,
        drafted_by="model-a",
        verified_by="model-b",
        source_signature=SIGNATURE,
        checks={"K1": "ok"},
        sections=[
            {
                "number": "1",
                "title": "One",
                "subtitle": "Sub",
                "cites": [{"document_id": unit, "page": 3}],
            }
        ],
        omitted=[{"topic_id": concepts[TOPIC], "reason": "image only"}],
        published_at=datetime(2026, 12, 14, tzinfo=UTC),
    )
    session.add(sheet)
    session.flush()
    blocks = [
        (
            1,
            1,
            "terms",
            {
                "label": "Terms",
                "terms": [
                    {"term": "A", "definition": "x", "cites": [{"document_id": unit, "page": 1}]}
                ],
                "cites": [{"document_id": unit, "page": 2}],
            },
            None,
        ),
        (
            2,
            1,
            "hook",
            {"text": "Asked once.", "exam_item_ids": [items["q2b"], items["q1"]]},
            {"verdict": "ok"},
        ),
        (3, 2, "pitfall", {"text": "Beware.", "comment_ids": [comment]}, {"verdict": "ok"}),
    ]
    for ordinal, section, kind, body, verify in blocks:
        block = SheetBlock(
            sheet_id=sheet.id,
            ordinal=ordinal,
            section_no=section,
            kind=kind,
            body=body,
            verify=verify,
        )
        session.add(block)
        session.flush()
        session.add(
            SheetCite(block_id=block.id, document_id=doc_ids(session)["unit"], page_no=ordinal)
        )
    session.flush()
    return sheet


def pack_from(session: Session) -> Pack:
    session.commit()
    return Pack.model_validate_json(export_pack(session).model_dump_json())


def test_only_published_sheets_are_exported(db: tuple[Session, Seed]) -> None:
    session, _ = db
    add_sheet(session, status="verified")
    session.commit()
    assert export_pack(session).sheets == ()


def test_sheets_round_trip_into_a_database_with_other_ids(
    db: tuple[Session, Seed], target: Session
) -> None:
    session, seed = db
    add_sheet(session)
    pack = pack_from(session)
    assert pack.version == 2
    (sheet,) = pack.sheets
    assert sheet.concept == ConceptKey(edition=EDITION, path=UNIT)
    assert sheet.omitted[0].topic.path == TOPIC
    hook = sheet.blocks[1].body
    assert "exam_item_ids" not in hook
    assert "document_id" not in pack.model_dump_json()
    assert sheet.sections[0]["cites"] == [{"document_sha256": P1_U1, "page": 3}]
    assert sheet.blocks[0].body["terms"][0]["cites"] == [{"document_sha256": P1_U1, "page": 1}]
    assert hook["exam_item_keys"][0] == {"document_sha256": sha("mtp-p1"), "numbers": ["2", "(b)"]}
    assert sheet.blocks[2].body["comment_keys"] == [
        {"document_sha256": sha("mtp-p1"), "paper": 1, "number": "Q2"}
    ]

    add_comment(target, "Q2")
    target.commit()
    report = import_pack(target, pack)
    target.commit()
    assert (report.sheets_applied, report.sheets_unchanged, report.sheet_flags_dropped) == (1, 0, 0)
    assert report.sheets_unresolved == []

    tconcepts = concept_ids(target, EDITION)
    stored = target.scalars(select(Sheet)).one()
    assert stored.concept_id == tconcepts[UNIT] != seed.concepts[UNIT]
    assert stored.sections == [
        {
            "number": "1",
            "title": "One",
            "subtitle": "Sub",
            "cites": [{"document_id": doc_ids(target)["unit"], "page": 3}],
        }
    ]
    assert stored.omitted == [{"topic_id": tconcepts[TOPIC], "reason": "image only"}]
    assert (stored.title, stored.status, stored.drafted_by, stored.verified_by) == (
        "Invented unit",
        "published",
        "model-a",
        "model-b",
    )
    assert stored.checks == {"K1": "ok"}
    assert stored.published_at == datetime(2026, 12, 14, tzinfo=UTC)
    titems = item_ids(target)
    assert titems["q2b"] != seed.items["mtp_q2b"]
    blocks = target.scalars(select(SheetBlock).order_by(SheetBlock.ordinal)).all()
    tunit = doc_ids(target)["unit"]
    assert tunit != doc_ids(session)["unit"]
    assert blocks[0].body["terms"][0]["cites"] == [{"document_id": tunit, "page": 1}]
    assert blocks[0].body["cites"] == [{"document_id": tunit, "page": 2}]
    assert blocks[1].body["exam_item_ids"] == [titems["q2b"], titems["q1"]]
    assert blocks[2].body["comment_ids"] == [target.scalars(select(ExaminerComment.id)).one()]
    cites = target.execute(select(SheetCite.document_id, SheetCite.page_no)).all()
    assert sorted(cites) == [(doc_ids(target)["unit"], n) for n in (1, 2, 3)]
    assert pack_from(target).sheets == pack.sheets


def test_a_comment_number_repeated_in_another_paper_resolves_by_paper(
    db: tuple[Session, Seed], target: Session
) -> None:
    # one examiner-comments document covers every paper, so "Q2" repeats across papers
    session, _ = db
    add_comment(session, "Q2", paper=2)
    add_sheet(session)
    pack = pack_from(session)
    add_comment(target, "Q2", paper=2)
    mine = add_comment(target, "Q2")
    target.commit()
    report = import_pack(target, pack)
    target.commit()
    assert report.sheets_unresolved == [] and report.sheets_applied == 1
    pitfall = target.scalars(select(SheetBlock).where(SheetBlock.kind == "pitfall")).one()
    assert pitfall.body["comment_ids"] == [mine]


def test_sheet_import_is_idempotent(db: tuple[Session, Seed], target: Session) -> None:
    session, _ = db
    add_sheet(session)
    pack = pack_from(session)
    add_comment(target, "Q2")
    import_pack(target, pack)
    target.commit()
    again = import_pack(target, pack)
    target.commit()
    assert (again.sheets_applied, again.sheets_unchanged, again.sheets_replaced) == (0, 1, 0)


def test_changed_sheet_is_replaced_and_its_block_flags_counted(
    db: tuple[Session, Seed], target: Session
) -> None:
    session, _ = db
    sheet = add_sheet(session)
    add_comment(target, "Q2")
    import_pack(target, pack_from(session))
    target.commit()
    account = Account(auth_subject="owner", display_name="Owner")
    target.add(account)
    target.flush()
    block = target.scalars(select(SheetBlock).where(SheetBlock.ordinal == 1)).one()
    target.add_all(
        [
            Flag(account_id=account.id, sheet_block_id=block.id, reason="wrong"),
            Flag(account_id=account.id, sheet_block_id=block.id, reason="still wrong"),
            Flag(account_id=account.id, item_id=item_ids(target)["q1"], reason="item flag"),
        ]
    )
    target.commit()
    sheet_id = target.scalars(select(Sheet.id)).one()

    sheet.source_signature = "b" * 64
    sheet.title = "Redrafted"
    report = import_pack(target, pack_from(session))
    target.commit()
    assert (report.sheets_replaced, report.sheets_applied, report.sheet_flags_dropped) == (1, 0, 2)
    stored = target.scalars(select(Sheet)).one()
    assert (stored.id, stored.title, stored.source_signature) == (sheet_id, "Redrafted", "b" * 64)
    assert target.scalars(select(Flag.reason)).all() == ["item flag"]
    assert len(target.scalars(select(SheetBlock)).all()) == 3


def test_every_unresolved_sheet_key_is_listed_and_nothing_changes(
    db: tuple[Session, Seed], target: Session
) -> None:
    session, _ = db
    add_sheet(session)
    pack = pack_from(session)
    # the target lacks the examiner comment, so only that key fails
    report = import_pack(target, pack)
    assert report.failed and len(report.sheets_unresolved) == 1
    assert "no comment" in report.sheets_unresolved[0]
    assert target.scalars(select(Sheet)).all() == []

    (sheet,) = pack.sheets
    key = {"document_sha256": sha("mtp-p1"), "numbers": ["99"]}
    broken = sheet.model_copy(
        update={
            "concept": ConceptKey(edition=EDITION, path="P9/gone"),
            "blocks": (
                sheet.blocks[0].model_copy(
                    update={"cites": (PackCite(document_sha256="f" * 64, page_no=1),)}
                ),
                sheet.blocks[1].model_copy(update={"body": {"exam_item_keys": [key]}}),
            ),
        }
    )
    report = import_pack(target, pack.model_copy(update={"sheets": (broken,)}))
    assert len(report.sheets_unresolved) == 3
    for word in ("concept", "document", "item"):
        assert any(word in line for line in report.sheets_unresolved)
    target.rollback()
    assert target.scalars(select(Sheet)).all() == []


def test_a_version_1_pack_still_imports(db: tuple[Session, Seed]) -> None:
    session, seed = db
    raw = json.loads(pack_of(part_b_to("P1/M1/C1")).model_dump_json())
    raw["version"] = 1
    del raw["sheets"]
    pack = Pack.model_validate(raw)
    assert pack.sheets == ()
    report = import_pack(session, pack)
    session.commit()
    assert (report.applied, report.sheets_applied) == (1, 0)
    assert primary(session, seed.items["mtp_q2b"]) == (seed.concepts["P1/M1/C1"], "manual")


def test_import_leaves_owner_rows_alone(db: tuple[Session, Seed], target: Session) -> None:
    session, _ = db
    add_sheet(session)
    pack = pack_from(session)
    add_comment(target, "Q2")
    items = item_ids(target)
    account = Account(auth_subject="owner", display_name="Owner")
    target.add(account)
    target.flush()
    concept = concept_ids(target, EDITION)[UNIT]
    day = date(2027, 1, 1)
    target.add_all(
        [
            Attempt(account_id=account.id, item_id=items["q1"], grade="got"),
            PlanEntry(
                account_id=account.id,
                concept_id=concept,
                pass_no=1,
                day=day,
                origin="auto",
                planned_day=day,
            ),
            StudyLog(account_id=account.id, concept_id=concept, pass_no=1, day=day, via="direct"),
            Note(account_id=account.id, item_id=items["q1"], body="mine"),
            Flag(account_id=account.id, item_id=items["q1"], reason="item flag"),
        ]
    )
    target.commit()
    models = (Account, Attempt, PlanEntry, StudyLog, Note, Flag)

    def owner_rows() -> list[int]:
        return [len(target.scalars(select(model)).all()) for model in models]

    import_pack(target, pack)
    target.commit()
    assert owner_rows() == [1, 1, 1, 1, 1, 1]


def test_dry_run_rollback_leaves_no_sheet(db: tuple[Session, Seed], target: Session) -> None:
    session, _ = db
    add_sheet(session)
    add_comment(target, "Q2")
    target.commit()
    report = import_pack(target, pack_from(session))
    assert report.sheets_applied == 1
    target.rollback()
    assert target.scalars(select(Sheet)).all() == []
