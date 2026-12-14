"""R1 contract 2: the sheet file format. Fixtures hold no ICAI text."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, inspect

from castudy.sheets.cli import SCHEMA_FILE, render_schema
from castudy.sheets.schema import BLOCK_KINDS, Sheet, block_adapter

FIXTURE = Path(__file__).parent / "fixtures" / "neutral_sheet.json"


def load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text())
    return data


def blocks(data: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = data["sections"][0]["blocks"]
    return out


def test_the_neutral_fixture_covers_every_block_kind() -> None:
    sheet = Sheet.model_validate(load())
    assert {b["kind"] for b in blocks(load())} == set(BLOCK_KINDS)
    assert len(sheet.sections[0].blocks) == len(BLOCK_KINDS)


def test_a_sheet_round_trips_through_json() -> None:
    sheet = Sheet.model_validate(load())
    again = Sheet.model_validate_json(sheet.model_dump_json(exclude_none=True))
    assert again == sheet


@pytest.mark.parametrize("kind", BLOCK_KINDS)
def test_each_block_kind_validates_alone(kind: str) -> None:
    block = next(b for b in blocks(load()) if b["kind"] == kind)
    assert block_adapter.validate_python(block).kind == kind


def mutate(change: Any) -> dict[str, Any]:
    data = load()
    change(data)
    return data


FAILING = {
    "unknown kind": lambda d: blocks(d).append({"kind": "essay", "text": "x"}),
    "extra field": lambda d: blocks(d)[0].update(colour="red"),
    "block without cites": lambda d: blocks(d)[0].update(cites=[]),
    "raw html": lambda d: blocks(d)[0].update(text="a <b>bold</b> claim"),
    "ragged table": lambda d: blocks(d)[3]["rows"][0].update(cells=["only one"]),
    "one table column": lambda d: blocks(d)[3].update(columns=["alone"]),
    "five table columns": lambda d: blocks(d)[3].update(columns=list("abcde")),
    "duplicate flow ids": lambda d: blocks(d)[4]["steps"][0]["children"][1].update(id="a"),
    "memory aid encodes nothing": lambda d: blocks(d)[1].update(encodes="1.99"),
    "memory aid encodes itself": lambda d: blocks(d)[1].update(encodes="1.2"),
    "memory aid index is zero based": lambda d: blocks(d)[1].update(encodes="0.0"),
    "section numbers skip": lambda d: d["sections"][0].update(number="2"),
    "wrong format version": lambda d: d.update(format_version=2),
    "entries need two lines": lambda d: blocks(d)[7].update(lines=blocks(d)[7]["lines"][:1]),
    "ragged grid": lambda d: blocks(d)[6]["grid"].update(rows=[["40"]]),
    "page zero": lambda d: blocks(d)[0]["cites"][0].update(page=0),
}


@pytest.mark.parametrize("name", FAILING)
def test_invalid_sheets_are_rejected(name: str) -> None:
    with pytest.raises(ValidationError):
        Sheet.model_validate(mutate(FAILING[name]))


def test_a_bare_less_than_sign_is_text_not_html() -> None:
    data = load()
    blocks(data)[0]["text"] = "Counted when EPS < 5 and 3 > 2"
    Sheet.model_validate(data)


def test_tex_is_not_screened_for_html() -> None:
    data = load()
    blocks(data)[5]["tex"] = "a<b"
    Sheet.model_validate(data)


def test_the_committed_json_schema_is_current() -> None:
    assert SCHEMA_FILE.read_text() == render_schema(), "run `uv run caf2 sheets schema --write`"


def test_migration_0007_matches_the_models_for_flags(engine: Engine) -> None:
    checks = {c["name"] for c in inspect(engine).get_check_constraints("flag", schema="castudy")}
    assert "ck_flag_exactly_one_target" in checks
