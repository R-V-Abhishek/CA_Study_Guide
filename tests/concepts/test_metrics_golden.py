import json
from collections import Counter
from pathlib import Path

from castudy.concepts.golden import GoldenLabel, load_labels, validate
from castudy.concepts.metrics import compute
from castudy.concepts.models import Tag

DOC = "d" * 64


def _label(item: str, chapters: tuple[str, ...], unit: str | None = None) -> GoldenLabel:
    return GoldenLabel("rtp", DOC, item, chapters, unit, "r")


def test_metrics_precision_and_coverage() -> None:
    labels = [
        _label("Q1", ("P1/M1/C2",)),
        _label("Q2", ("P1/M1/C1",), "P1/M1/C1/U1"),
        _label("Q3", ("P1/M1/C1",)),
        _label("Q4", ()),  # undecided: ignored
        _label("Q5", ("P1/M1/C1",)),  # item vanished
    ]
    tags = {
        (DOC, "Q1"): (Tag(path="P1/M1/C2/T1", method="lexical", primary=True),),
        (DOC, "Q2"): (Tag(path="P1/M1/C1/U2", method="citation", primary=True),),
        (DOC, "Q3"): (Tag(path="P1/M1/C1", method="manual", primary=True),),
    }
    present = {(DOC, q) for q in ("Q1", "Q2", "Q3", "Q4")}
    m = compute(labels, tags, present, Counter({"rtp": 7}))
    assert (m.overall.labelled, m.overall.tagged, m.overall.correct) == (3, 2, 2)
    assert m.method["none"].labelled == 1  # manual tags are not automatic
    assert m.unit.correct == 0 and m.unit.labelled == 1
    assert m.missing == 1
    assert m.leftover == {"rtp": 7}


def test_validate_catches_bad_labels() -> None:
    labels = [
        _label("Q1", ("P1/M1/C2/T1",)),
        _label("Q1", ("P1/M1/C2",)),
        GoldenLabel("rtp", DOC, "Q2", (), None, ""),
        _label("Q3", ("P1/M1/C1",), "P1/M1/C2/U1"),
    ]
    problems = validate(labels, {"P1/M1/C2", "P1/M1/C1"})
    assert any("chapter paths" in p for p in problems)
    assert any("duplicate" in p for p in problems)
    assert any("without a reason" in p for p in problems)
    assert any("outside its chapters" in p for p in problems)


def test_load_labels(tmp_path: Path) -> None:
    (tmp_path / "rtp.json").write_text(
        json.dumps(
            {
                "family": "rtp",
                "labels": [{"document": DOC, "item": "Q1", "chapters": ["P3/M1/C7"]}],
            }
        )
    )
    assert load_labels(tmp_path)[0].chapters == ("P3/M1/C7",)


def test_path_rules() -> None:
    from castudy.concepts.models import PATH_RE, chapter_of, path_from_part, unit_of
    from castudy.testing.concepts import fixture_trees

    assert path_from_part(1, "M1/Ch3/U1") == "P1/M1/C3/U1"
    assert path_from_part(2, "Ch5") == "P2/C5"
    assert path_from_part(5, "M4/Ch1") == "P5/M4/C1"
    assert path_from_part(1, "M4/Ch11/illustrations") == "P1/M4/C11"
    assert path_from_part(1, "practice-questions-M1") is None
    assert chapter_of("P1/M1/C3/U1/T2") == "P1/M1/C3" and unit_of("P2/C5/T3") is None
    for tree in fixture_trees().values():
        for node in tree.nodes():
            assert PATH_RE.match(node.path), node.path
            assert all(c.path.startswith(node.path + "/") for c in node.children)
