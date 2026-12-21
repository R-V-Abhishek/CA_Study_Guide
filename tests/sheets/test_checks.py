"""R1 contract 3: checks K1-K7, each with a failing fixture and one passing sheet.

Fixtures are invented (tests/sheets/unit_seed.py): no ICAI text.
"""

import json
import shutil
from collections.abc import Iterator
from copy import deepcopy
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from castudy.sheets.checks import (
    FIG,
    REF,
    TEMML_SCRIPT,
    Report,
    Verdicts,
    norm_num,
    norm_ref,
    run_checks,
)
from tests.sheets.unit_seed import PAGES, Seed, add_unit, block, sheet_for

HAS_TEMML = (
    shutil.which("node") is not None
    and (TEMML_SCRIPT.parents[1] / "node_modules" / "temml").is_dir()
)
needs_temml = pytest.mark.skipif(not HAS_TEMML, reason="web/node_modules/temml is not installed")


@pytest.fixture
def unit(engine: Engine) -> Iterator[tuple[Session, Seed]]:
    with Session(engine) as session:
        seed = add_unit(session)
        session.commit()
        yield session, seed


def check(session: Session, data: dict[str, Any], verdicts: Verdicts | None = None) -> Report:
    report, _ = run_checks(session, json.dumps(data), verdicts)
    return report


def failing(report: Report, code: str) -> list[str]:
    return [f.message for f in report.checks[code].failures]


@needs_temml
def test_a_good_sheet_passes_every_check(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    report = check(session, sheet_for(seed))
    assert report.passed, report.summary()
    assert report.to_json()["passed"] is True
    assert all(r.status == "pass" for r in report.checks.values())


def test_k1_schema(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    data["format_version"] = 2
    report = check(session, data)
    assert report.checks["K1"].status == "fail"
    assert "format_version" in failing(report, "K1")[0]
    assert {report.checks[c].status for c in ("K2", "K3", "K4", "K5", "K6", "K7")} == {"skipped"}
    assert not report.passed


def test_k1_rejects_unparseable_json(unit: tuple[Session, Seed]) -> None:
    session, _ = unit
    report, sheet = run_checks(session, "{not json")
    assert sheet is None and report.checks["K1"].status == "fail"


def test_k2_a_missing_page_and_a_page_outside_the_unit(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "key_idea")["cites"] = [{"document_id": seed.document_id, "page": 99}]
    block(data, "pitfall")["cites"] = [{"document_id": seed.document_id, "page": 6}]
    report = check(session, data)
    messages = failing(report, "K2")
    assert any("page 99" in m and "does not exist" in m for m in messages)
    assert any("page 6" in m and "outside the unit" in m for m in messages)
    assert report.to_json()["blocks"]["1.1"]["failed"]["K2"]


def test_k2_a_missing_document(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "key_idea")["cites"] = [{"document_id": seed.document_id + 500, "page": 1}]
    assert any("does not exist" in m for m in failing(check(session, data), "K2"))


def test_k3_an_ungrounded_figure_and_reference(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "key_idea")["text"] = "Counted **7,654** widgets under Ind AS 99."
    report = check(session, data)
    message = " ".join(failing(report, "K3"))
    assert "7654" in message.replace(",", "") and "Ind AS 99" in message


def test_k3_figures_are_normalised_for_grouping(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "entries")["lines"][0]["amount"] = "₹ 100.00"  # 100 is printed on the page
    assert check(session, data).checks["K3"].status == "pass"
    block(data, "key_idea")["text"] = "Output was 40.0 widgets on page one."  # 40 is on page 3
    assert check(session, data).checks["K3"].status == "fail"


def test_k3_a_number_before_a_comma_is_a_figure() -> None:
    def figures(text: str) -> list[str]:
        return [norm_num(m) for m in FIG.findall(text)]

    # the page often prints "Ind AS 115, Revenue" or "in 1977, the board"
    assert figures("under Ind AS 115, Revenue, set up in 1977, it") == ["115", "1977"]
    # digit groups after a comma still make one figure, never a fragment
    assert figures("₹ 1,00,000 and 12,500, then 45") == ["100000", "12500", "45"]


def test_k3_a_reference_with_layout_spacing_matches() -> None:
    # page text keeps the PDF's spacing; it must match the sheet's "Ind AS 109"
    page = {norm_ref(m) for m in REF.findall("apply the requirements of   Ind   AS   109")}
    assert {norm_ref(m) for m in REF.findall("else Ind AS 109")} <= page


def test_k3_computed_ok_relaxes_only_example_steps_and_answer(
    unit: tuple[Session, Seed],
) -> None:
    session, seed = unit
    data = sheet_for(seed)
    example = block(data, "example")
    example["steps"] = ["Rate = 40 / 8 = 5; a shift of 9,999 would give 1,249.875"]
    assert check(session, data).checks["K3"].status == "fail"
    verdicts = Verdicts.model_validate({"blocks": {"1.7": {"verdict": "computed_ok"}}})
    assert check(session, data, verdicts).checks["K3"].status == "pass"
    example["given"] = "40 widgets in 8 hours, 9,999 spare."  # `given` stays strict
    assert check(session, data, verdicts).checks["K3"].status == "fail"


def test_k3_hook_marks_of_referenced_exam_items_are_grounded(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    hook = block(data, "hook")
    hook["text"] = "Asked in 2025-05 for 14 marks."
    assert check(session, data).checks["K3"].status == "pass"
    hook["exam_item_ids"] = []
    assert check(session, data).checks["K3"].status == "fail"


@needs_temml
def test_k4_a_formula_that_does_not_render(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "formula")["tex"] = r"\frac{a"
    report = check(session, data)
    assert report.checks["K4"].status == "fail"
    assert "does not render" in failing(report, "K4")[0]
    block(data, "formula")["tex"] = r"\frac{a}{b}"
    block(data, "formula")["where"] = [{"symbol": r"\bad{", "meaning": "x"}]
    assert check(session, data).checks["K4"].status == "fail"


def test_k5_a_topic_with_exam_marks_must_be_cited(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    for b in data["sections"][0]["blocks"]:
        for cite in b.get("cites", []):
            if cite["page"] in (3, 4):
                cite["page"] = 1
    report = check(session, data)
    assert any("14 exam marks" in m for m in failing(report, "K5"))


def test_k5_a_topic_must_be_covered_or_omitted(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    data["omitted"] = []
    report = check(session, data)
    assert any("neither covered nor omitted" in m for m in failing(report, "K5"))
    data["omitted"] = [{"topic_id": 987654, "reason": "typo"}]
    assert any("not a topic of this unit" in m for m in failing(check(session, data), "K5"))


def test_k6_a_block_over_600_characters(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "key_idea")["text"] = "widgets " * 80
    report = check(session, data)
    assert any("over 600" in m for m in failing(report, "K6"))


def test_k6_the_sheet_over_its_budget(unit: tuple[Session, Seed]) -> None:
    session, seed = unit  # 5 source pages: the 2-page floor, 6,000 characters
    data = sheet_for(seed)
    filler = {
        "kind": "key_idea",
        "text": "A widget is counted once. " * 22,
        "cites": [{"document_id": seed.document_id, "page": 1}],
    }
    data["sections"][0]["blocks"] += [deepcopy(filler) for _ in range(12)]
    report = check(session, data)
    assert any("over the budget of 6000" in m for m in failing(report, "K6"))


def test_k7_a_run_of_25_words_copied_from_the_pages(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    words = PAGES[1].split()
    block(data, "key_idea")["text"] = " ".join(words[:30])
    report = check(session, data)
    assert report.checks["K7"].status == "fail"
    assert "consecutive words are copied" in failing(report, "K7")[0]
    block(data, "key_idea")["text"] = " ".join(words[:24])  # one word short of a copy
    assert check(session, data).checks["K7"].status == "pass"


def test_the_report_names_each_failing_block(unit: tuple[Session, Seed]) -> None:
    session, seed = unit
    data = sheet_for(seed)
    block(data, "key_idea")["text"] = "Counted 7,654 widgets."
    report = check(session, data).to_json()
    assert report["passed"] is False
    assert report["blocks"]["1.1"]["kind"] == "key_idea"
    assert "K3" in report["blocks"]["1.1"]["failed"]
    assert report["checks"]["K3"]["status"] == "fail"
