import json
from decimal import Decimal
from pathlib import Path

from castudy.extract.golden import GoldenFile, compare, record
from castudy.extract.models import ExtractedItem, ExtractionResult, ExtractionUnit, PageSpan
from castudy.extract.process import ProcessedUnit
from castudy.testing.pages import docref

UNIT = ExtractionUnit(key="rtp/1", family="rtp", primary=docref(1))


def _processed(
    key: str = "B", text: str = "Which option applies to the assessee here?"
) -> ProcessedUnit:
    item = ExtractedItem(
        kind="mcq",
        number="MCQ 1",
        question=PageSpan(start=2, end=2),
        marks=Decimal("2.00"),
        question_text=text,
        mcq_options=("a", "b", "c", "d"),
        mcq_key=key,
    )
    result = ExtractionResult(unit_key=UNIT.key, extractor="rtp", version="1", items=(item,))
    return ProcessedUnit(unit=UNIT, result=result, signature="s", outcome="ok", note=None)


def test_record_keeps_only_structure_hashes_and_snippets(tmp_path: Path) -> None:
    long_text = "x" * 59 + " SECRET-TAIL"
    path = record(_processed(text=long_text), "test", tmp_path / "c", tmp_path / "l")
    committed = path.read_text()
    assert "SECRET-TAIL" not in committed
    golden = GoldenFile.model_validate_json(committed)
    assert golden.items[0].marks == "2" and golden.items[0].mcq_options == 4
    local = json.loads((tmp_path / "l" / "rtp" / f"{UNIT.primary.sha256[:12]}.json").read_text())
    assert local["MCQ 1"]["question"] == long_text


def test_compare_reports_changed_key_and_text(tmp_path: Path) -> None:
    path = record(_processed(), "test", tmp_path / "c", tmp_path / "l")
    golden = GoldenFile.model_validate_json(path.read_text())
    assert compare(golden, _processed()) == []
    diffs = compare(golden, _processed(key="C", text="Which option applies to the firm here?"))
    assert any(d.startswith("MCQ 1.mcq_key") for d in diffs)
    assert any(d.startswith("MCQ 1.question_sha") for d in diffs)
