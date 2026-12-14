"""R1 contract 4 step 6: the loader is an idempotent upsert, and `published` has a gate."""

import json
import math
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from castudy.db.models import Account, Flag, Sheet, SheetBlock, SheetCite
from castudy.sheets.checks import Verdicts, block_refs, parse_sheet
from castudy.sheets.load import LoadError, decide, load_sheet, render_status, status_rows
from tests.sheets.test_checks import check, needs_temml
from tests.sheets.unit_seed import Seed, add_unit, block, sheet_for


@pytest.fixture
def unit(engine: Engine) -> Iterator[tuple[Session, Seed]]:
    with Session(engine) as session:
        seed = add_unit(session)
        session.commit()
        yield session, seed


def verdicts_for(data: dict[str, Any], **overrides: Any) -> Verdicts:
    """Every block ok (the printed block printed_error), golden 2 of 11 with no failures."""
    count = len(data["sections"][0]["blocks"])
    blocks = {f"1.{n}": {"verdict": "ok", "note": ""} for n in range(1, count + 1)}
    raw: dict[str, Any] = {
        "verifier": "test-verifier",
        "drafter": "test-drafter",
        "blocks": blocks,
        "golden": {"checked": 2, "failures": 0},
    }
    raw.update(overrides)
    return Verdicts.model_validate(raw)


def load(session: Session, data: dict[str, Any], verdicts: Verdicts | None = None) -> Any:
    result = load_sheet(session, json.dumps(data), verdicts)
    session.commit()
    return result


def counts(session: Session) -> tuple[int, int, int]:
    return tuple(  # type: ignore[return-value]
        session.scalar(select(func.count()).select_from(t)) or 0
        for t in (Sheet, SheetBlock, SheetCite)
    )


@needs_temml
def test_load_is_idempotent_and_keeps_blocks_and_flags(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    first = load(session, data)
    assert first.created and first.status == "checked"
    stored = session.scalars(select(Sheet)).one()
    assert stored.sections[0]["title"] == "Widgets" and stored.sections[0]["cites"]
    before = counts(session)
    assert before[0] == 1 and before[1] == 11
    block_ids = list(session.scalars(select(SheetBlock.id).order_by(SheetBlock.ordinal)))

    account = Account(auth_subject="x", display_name="X")
    session.add(account)
    session.flush()
    session.add(Flag(account_id=account.id, sheet_block_id=block_ids[0], reason="check this"))
    session.commit()

    second = load(session, data)
    assert not second.created and not second.blocks_replaced and second.flags_dropped == 0
    assert counts(session) == before
    assert list(session.scalars(select(SheetBlock.id).order_by(SheetBlock.ordinal))) == block_ids
    assert session.scalar(select(func.count()).select_from(Flag)) == 1


@needs_temml
def test_changed_blocks_are_replaced_and_dropped_flags_are_reported(
    unit: tuple[Session, Seed],
) -> None:
    session, seed = unit
    data = sheet_for(seed)
    load(session, data)
    account = Account(auth_subject="x", display_name="X")
    session.add(account)
    session.flush()
    first_block = session.scalars(select(SheetBlock).order_by(SheetBlock.ordinal)).first()
    assert first_block is not None
    session.add(Flag(account_id=account.id, sheet_block_id=first_block.id, reason="wrong"))
    session.commit()

    block(data, "key_idea")["text"] = "A **widget** is counted once."
    result = load(session, data)
    assert result.blocks_replaced and result.flags_dropped == 1
    assert any("1 flags" in w for w in result.warnings)
    assert counts(session)[:2] == (1, 11)
    assert session.scalar(select(func.count()).select_from(Flag)) == 0


@needs_temml
def test_formula_blocks_get_mathml(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    load(session, sheet_for(seed))
    body = session.scalars(select(SheetBlock.body).where(SheetBlock.kind == "formula")).one()
    assert body["mathml"].startswith("<math")
    assert body["tex"] == block(sheet_for(seed), "formula")["tex"]
    other = session.scalars(select(SheetBlock.body).where(SheetBlock.kind == "key_idea")).one()
    assert "mathml" not in other


def test_source_signature_follows_the_cited_page_text(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    load(session, data)
    sheet = session.scalars(select(Sheet)).one()
    signature = sheet.source_signature
    assert len(signature) == 64
    from castudy.db.models import DocumentPage

    page = session.get_one(DocumentPage, (seed.document_id, 3))
    page.text += " An amended sentence."
    session.commit()
    load(session, data)
    session.refresh(sheet)
    assert sheet.source_signature != signature


def test_a_failing_sheet_loads_as_draft(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "key_idea")["text"] = "Counted 7,654 widgets."
    result = load(session, data)
    assert result.status == "draft"
    assert any("K3" in u for u in result.unmet)
    stored = session.scalars(select(Sheet)).one()
    assert stored.checks["checks"]["K3"]["status"] == "fail"


def test_an_invalid_sheet_or_missing_document_is_refused(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    data["format_version"] = 2
    with pytest.raises(LoadError, match="K1"):
        load_sheet(session, json.dumps(data))
    data = sheet_for(seed)
    block(data, "key_idea")["cites"] = [{"document_id": seed.document_id + 99, "page": 1}]
    with pytest.raises(LoadError, match="documents that do not exist"):
        load_sheet(session, json.dumps(data))
    assert counts(session) == (0, 0, 0)


# --- the publish gate, decided on a passing report so each condition is isolated


@pytest.fixture
def gate_inputs(unit: tuple[Session, Seed]) -> tuple[Any, Any, dict[str, Any]]:
    session, seed = unit
    data = sheet_for(seed)
    report = check(session, data)
    report.checks["K4"].status = "pass"  # Temml may be absent: judge the other conditions
    report.checks["K4"].failures.clear()
    sheet, _ = parse_sheet(json.dumps(data))
    assert sheet is not None
    return report, block_refs(sheet), data


def test_the_gate_publishes_when_everything_holds(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    verdicts = verdicts_for(data, golden={"checked": math.ceil(0.1 * len(refs)), "failures": 0})
    assert decide(report, refs, verdicts) == ("published", [])


def test_without_verdicts_the_sheet_is_only_checked(gate_inputs: Any) -> None:
    report, refs, _ = gate_inputs
    status, unmet = decide(report, refs, None)
    assert status == "checked" and "no verifier verdicts" in unmet


def test_a_failing_check_blocks_everything_else(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    report.checks["K6"].status = "fail"
    status, unmet = decide(report, refs, verdicts_for(data))
    assert status == "draft" and any("K6" in u for u in unmet)


@pytest.mark.parametrize("verdict", ["wrong", "unsupported", "incomplete", "printed_error"])
def test_a_block_without_a_good_verdict_blocks_verification(gate_inputs: Any, verdict: str) -> None:
    report, refs, data = gate_inputs
    verdicts = verdicts_for(data)
    verdicts.blocks["1.1"] = verdicts.blocks["1.1"].model_copy(update={"verdict": verdict})
    status, unmet = decide(report, refs, verdicts)
    assert status == "checked" and "block 1.1 verdict is " + verdict in unmet


def test_a_block_with_no_verdict_blocks_verification(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    verdicts = verdicts_for(data)
    del verdicts.blocks["1.4"]
    status, unmet = decide(report, refs, verdicts)
    assert status == "checked" and "block 1.4 has no verdict" in unmet


def test_computed_ok_counts_as_verified(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    verdicts = verdicts_for(data)
    verdicts.blocks["1.7"] = verdicts.blocks["1.7"].model_copy(update={"verdict": "computed_ok"})
    assert decide(report, refs, verdicts)[0] == "published"


def test_no_golden_check_blocks_publishing(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    status, unmet = decide(report, refs, verdicts_for(data, golden=None))
    assert status == "verified" and "no golden check" in unmet


def test_golden_failures_block_publishing(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    status, unmet = decide(report, refs, verdicts_for(data, golden={"checked": 11, "failures": 1}))
    assert status == "verified" and "golden check has 1 failures" in unmet


def test_golden_must_cover_ten_percent_of_blocks(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs  # 11 blocks: ceil(1.1) = 2
    status, unmet = decide(report, refs, verdicts_for(data, golden={"checked": 1, "failures": 0}))
    assert status == "verified" and "golden check covered 1 blocks, 2 needed" in unmet


def test_a_printed_block_needs_ok_or_printed_error_to_publish(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    verdicts = verdicts_for(data)
    key = next(r.key for r in refs if r.kind == "printed")
    verdicts.blocks[key] = verdicts.blocks[key].model_copy(update={"verdict": "printed_error"})
    assert decide(report, refs, verdicts)[0] == "published"
    verdicts.blocks[key] = verdicts.blocks[key].model_copy(update={"verdict": "computed_ok"})
    status, unmet = decide(report, refs, verdicts)
    assert status == "verified" and f"printed block {key} must be ok or printed_error" in unmet


def test_verdicts_for_unknown_blocks_block_verification(gate_inputs: Any) -> None:
    report, refs, data = gate_inputs
    verdicts = verdicts_for(data)
    verdicts.blocks["9.9"] = verdicts.blocks["1.1"]
    status, unmet = decide(report, refs, verdicts)
    assert status == "checked" and "verdict for unknown block 9.9" in unmet


@needs_temml
def test_load_publishes_and_a_reload_without_verdicts_keeps_them(
    unit: tuple[Session, Seed],
) -> None:
    session, seed = unit
    data = sheet_for(seed)
    result = load(session, data, verdicts_for(data))
    assert result.status == "published" and result.unmet == []
    sheet = session.scalars(select(Sheet)).one()
    assert sheet.published_at is not None and sheet.verified_by == "test-verifier"
    assert sheet.drafted_by == "test-drafter"
    stamp = sheet.published_at
    verify = session.scalars(select(SheetBlock.verify).order_by(SheetBlock.ordinal)).first()
    assert verify == {"verdict": "ok", "note": "", "model": "test-verifier"}

    again = load(session, data)  # unchanged blocks: stored verdicts still stand
    assert again.status == "published"
    session.refresh(sheet)
    assert sheet.published_at == stamp

    block(data, "hook")["text"] = "Asked as a short question about the rate of output."
    changed = load(session, data)  # new text, no verdicts: back to checked
    assert changed.status == "checked"
    session.refresh(sheet)
    assert sheet.published_at is None


@needs_temml
def test_status_lists_units_with_sheet_state_and_marks(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    load(session, sheet_for(seed))
    rows = status_rows(session, paper=1)
    assert [r.path for r in rows] == ["P1/C1/U1"]
    row = rows[0]
    assert (row.sheet, row.blocks, row.checks) == ("checked", 11, "K1-K7 ok")
    assert row.marks == 14 and row.attempts == 1
    assert "P1/C1/U1" in render_status(rows)


def test_status_without_a_sheet(unit: tuple[Session, Seed]) -> None:
    session, _ = unit
    row = status_rows(session, paper=1)[0]
    assert (row.sheet, row.blocks, row.marks) == ("-", 0, 14)
