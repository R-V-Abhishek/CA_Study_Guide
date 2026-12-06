import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from castudy.db.models import Account, ImportRecord, MockSession, Note, StudyLog
from castudy.testing.api import Seed
from castudy.testing.v1 import USER_SUBJECT, synthetic_export
from castudy.v1import.importer import ImportCheckError, import_v1
from castudy.v1import.mapper import ConceptRef, map_nodes
from castudy.v1import.models import V1Export
from castudy.v1import.verify import audit_sample, verify

pytestmark = pytest.mark.usefixtures("seed")
Maker = Callable[..., V1Export]


def _count(session: Session, model: Any) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def _logged(session: Session, seed: Seed) -> dict[tuple[str, int], StudyLog]:
    paths = {v: k for k, v in seed.concepts.items()}
    return {(paths[r.concept_id], r.pass_no): r for r in session.scalars(select(StudyLog))}


def test_mapping_kinds(engine: Engine, make_export: Maker, seed: Seed) -> None:
    export = make_export()
    from castudy.db.models import Concept

    with Session(engine) as session:
        concepts = [
            ConceptRef(c.id, c.path, c.title, c.kind, c.paper)
            for c in session.scalars(select(Concept))
        ]
    codes = {p.id: p.code for p in export.papers}
    mapped = map_nodes(export.nodes, codes, concepts)
    path = {v: k for k, v in seed.concepts.items()}

    def where(node: str) -> tuple[str, int | None]:
        m = mapped[node]
        return m.kind, (path[m.concept_id] if m.kind != "unmapped" and m.concept_id else None)

    assert where("P1-U1") == ("path", "P1/M1/C1/U1")
    assert where("P1-U1T1") == ("path", "P1/M1/C1/U1/T1")
    assert where("P1-U1T1S1") == ("parent", "P1/M1/C1/U1/T1")
    assert where("P1-U2") == ("title", "P1/M1/C1/U2")  # "&" vs "and": fuzzy
    assert where("P1-C2T2") == ("parent", "P1/M1/C2")
    assert where("P1-C2T3") == ("parent", "P1/M1/C2")  # 0.78 < 0.85
    assert where("P4-M1") == ("path", "P4/M1")
    assert where("P6-C9") == ("unmapped", None)
    assert where("P6-C9T1") == ("unmapped", None)


def test_import_end_to_end(engine: Engine, make_export: Maker, seed: Seed, report: Path) -> None:
    export = make_export()
    with Session(engine) as session:
        summary = import_v1(session, export, report_path=report)
        tables = summary.report["tables"]
        assert {k: v["imported"] for k, v in tables.items()} == {
            "progress": 7,
            "progress_events": 0,
            "notes": 3,
            "revision_events": 7,
            "mock_tests": 1,
            "study_sessions": 0,
        }
        assert tables["progress"]["skipped"] == {
            "partial: concept not fully done in v1": 2,
            "in_progress (reported only)": 1,
            "unmapped node": 1,
        }
        assert sum(tables["revision_events"]["skipped"].values()) == 2
        assert summary.report["check"]["ok"]
        assert json.loads(report.read_text())["tables"] == tables

        logged = _logged(session, seed)
        # one undone mapped node (Depreciation) keeps the whole unit unmarked
        assert not any(p.startswith("P1/M1/C1/U2") for p, _ in logged)
        assert ("P1/M1/C1", 1) not in logged
        # a partly done chapter (TDS on dividends not done) is not marked, nor its topic
        assert not any(p.startswith("P4/M1/C2") for p, _ in logged)
        # nothing for the unmapped P6 chapters
        assert not any(p.startswith("P6") for p, _ in logged)
        unit = logged[("P1/M1/C1/U1", 1)]
        assert (unit.day, unit.via) == (date(2026, 10, 4), "direct")
        assert logged[("P1/M1/C2/T2", 1)].via == "cascade"  # chapter done in v1: cascades
        assert logged[("P1/M1/C2/T2", 1)].cascade_root_id == seed.concepts["P1/M1/C2"]
        # revisions become passes 2-4; the 4th revision of the topic is reported, not logged
        assert [logged[("P1/M1/C1/U1/T2", n)].day.isoformat() for n in (2, 3, 4)] == [
            "2026-10-14",
            "2026-11-03",
            "2026-11-20",
        ]
        assert ("P1/M1/C1/U1/T1", 4) not in logged  # its subtopics were revised only twice
        assert ("P1/M1/C1/U1", 4) not in logged

        notes = {n.concept_id: n.body for n in session.scalars(select(Note))}
        assert notes[seed.concepts["P1/M1/C1/U1/T2"]].startswith("FIFO or weighted")
        assert notes[seed.concepts["P1/M1/C1/U1/T2"]].endswith("₹ & <b>x</b>")
        lessor = notes[seed.concepts["P1/M1/C2"]]
        assert (
            lessor == "Imported from v1 node: Classification of leases by lessor\n"
            "Lessor: finance vs operating."
        )
        assert notes[seed.concepts["P6"]].startswith("Imported from v1 node: Reading a case\n")

        mock = session.scalars(select(MockSession)).one()
        assert (mock.document_id, float(mock.score or 0), float(mock.max_marks or 0)) == (
            None,
            52.5,
            100.0,
        )
        assert mock.composition["v1"]["label"] == "Mock 1"
        assert mock.started_at == mock.finished_at
        account = session.scalars(select(Account).where(Account.auth_subject == USER_SUBJECT)).one()
        assert account.exam_date == date(2027, 5, 2)
        assert account.settings["papers"] == [1, 4, 6]
        assert account.settings["minutes_per_topic"] == 50
        assert summary.report["settings"]["conflicts"] == []
        assert verify(session, export) == []


def test_rerun_imports_nothing(engine: Engine, make_export: Maker, report: Path) -> None:
    export = make_export()
    with Session(engine) as session:
        first = import_v1(session, export, report_path=report)
        before = [_count(session, m) for m in (StudyLog, Note, MockSession, ImportRecord)]
        second = import_v1(session, export, report_path=report)
        assert first.new_rows == 18
        assert second.new_rows == 0
        assert [_count(session, m) for m in (StudyLog, Note, MockSession, ImportRecord)] == before
        for name, table in second.report["tables"].items():
            assert table["already"] == table["exported"], name
            assert table["imported"] == 0


def test_dry_run_writes_nothing(engine: Engine, make_export: Maker, report: Path) -> None:
    with Session(engine) as session:
        summary = import_v1(session, make_export(), dry_run=True, report_path=report)
        assert summary.report["tables"]["progress"]["imported"] == 7
        assert json.loads(report.read_text())["dry_run"] is True
    with Session(engine) as session:
        for model in (StudyLog, Note, MockSession, ImportRecord, Account):
            assert _count(session, model) == 0


def test_settings_do_not_overwrite_changed_v2(
    engine: Engine, make_export: Maker, report: Path
) -> None:
    with Session(engine) as session:
        session.add(
            Account(
                auth_subject=USER_SUBJECT,
                display_name="Owner",
                exam_date=date(2027, 11, 1),
                settings={"hours_per_week": "30"},
            )
        )
        session.commit()
        summary = import_v1(session, make_export(), report_path=report)
        account = session.scalars(select(Account)).one()
        assert account.exam_date == date(2027, 11, 1)
        assert account.settings["hours_per_week"] in ("30", 30)
        assert account.settings["minutes_per_topic"] == 50  # still at default, so applied
        fields = {c["field"]: c for c in summary.report["settings"]["conflicts"]}
        assert set(fields) == {"exam_date", "hours_per_week"}
        assert fields["hours_per_week"]["v1"] == "25.0"


def test_count_mismatch_fails(make_export: Maker, engine: Engine, report: Path) -> None:
    export = make_export()
    raw = export.model_dump(mode="json")
    raw["counts"]["notes"] += 1
    with pytest.raises(ValidationError, match="counts.notes"):
        V1Export.model_validate(raw)
    # an importer bug that loses a row is caught by the per-table check
    from castudy.v1import import importer

    original = importer.TableStats.balanced
    importer.TableStats.balanced = property(lambda self: False)  # type: ignore[assignment]
    try:
        with Session(engine) as session, pytest.raises(ImportCheckError):
            import_v1(session, export, report_path=report)
    finally:
        importer.TableStats.balanced = original  # type: ignore[method-assign]
    assert json.loads(report.read_text())["check"]["ok"] is False


def test_verifier_detects_injected_mismatch(
    engine: Engine, make_export: Maker, report: Path, tmp_path: Path
) -> None:
    export = make_export()
    with Session(engine) as session:
        import_v1(session, export, report_path=report)
        assert verify(session, export) == []
        note = session.scalars(select(Note).order_by(Note.id)).first()
        assert note is not None
        note.body += " tampered"
        target = session.scalars(
            select(ImportRecord.target_id).where(ImportRecord.v1_kind == "progress")
        ).first()
        log = session.get(StudyLog, target)
        assert log is not None
        session.delete(log)
        session.flush()
        problems = verify(session, export)
        assert any("body differs" in p for p in problems)
        assert any("study_log" in p and "missing" in p for p in problems)
        session.rollback()
        # the audit sample is seeded and holds export/v2 pairs
        out = tmp_path / "sample.json"
        size = audit_sample(session, export, out, fraction=0.2, seed=1)
        pairs = json.loads(out.read_text())
        assert size == len(pairs) >= 1
        assert {"export_row", "v2_row", "import_record"} <= set(pairs[0])
        audit_sample(session, export, tmp_path / "again.json", fraction=0.2, seed=1)
        assert (tmp_path / "again.json").read_text() == out.read_text()


def test_verifier_accepts_empty_note(engine: Engine, make_export: Maker, report: Path) -> None:
    # v1 production holds an empty note on an unmapped node; `body[-0:]` once flagged it
    def empty(raw: dict[str, Any]) -> None:
        raw["notes"][2]["body"] = ""

    export = make_export(empty)
    with Session(engine) as session:
        import_v1(session, export, report_path=report)
        assert verify(session, export) == []


def test_nodes_used_by_kind_reported(engine: Engine, make_export: Maker, report: Path) -> None:
    with Session(engine) as session:
        summary = import_v1(session, make_export(), report_path=report)
    assert summary.report["nodes_used_by_data"]["unmapped"] == 1
    assert "P6" in {u["paper"] for u in summary.report["unmapped"]}


def test_export_without_settings(engine: Engine, make_export: Maker, report: Path) -> None:
    def drop(raw: dict[str, Any]) -> None:
        raw["settings"] = None

    with Session(engine) as session:
        summary = import_v1(session, make_export(drop), report_path=report)
        assert summary.report["settings"]["applied"] == []
    assert synthetic_export()["settings"] is not None
