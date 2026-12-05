"""Lane A: the concept-tree builder on synthetic pages, and the golden trees on real files."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from castudy.concepts import store
from castudy.concepts.models import PATH_RE, ConceptTree, SourceFile
from castudy.concepts.tree import build_tree, map_files
from castudy.settings import get_settings

DOTS = " " + "." * 40 + " "


def _file(
    part: str | None,
    pages: Sequence[str],
    *,
    paper: int = 1,
    title: str = "x",
    category: str = "study_material",
) -> SourceFile:
    sha = hashlib.sha256(f"{paper}/{part}/{title}".encode()).hexdigest()
    return SourceFile(
        document_id=1,
        sha256=sha,
        category=category,
        paper=paper,
        part=part,
        title=title,
        edition="2027-05",
        attempt=None,
        role=None,
        extract_status="ok",
        pages=tuple(pages),
    )


def _body(chapter: int, count: int, headings: dict[int, str]) -> list[str]:
    """Pages whose first line is the printed label `C.p` (page p on PDF page p) + a heading."""
    return [
        f"{chapter}.{p}   SYNTHETIC PAPER\n{headings.get(p, 'filler text')}\nbody"
        for p in range(1, count + 1)
    ]


CONTENTS_M1 = f"""DETAILED CONTENTS: MODULE - 1
CHAPTER 1: ALPHA BASICS
Learning Outcomes{DOTS}1.1
Contents:
1.   Overview of alpha{DOTS}1.2
1.1   Deeper detail{DOTS}1.2
2.   Beta rules and
exceptions{DOTS}1.4
3.   Gamma{DOTS}1.6
Test Your Knowledge{DOTS}1.8
CHAPTER 2: DELTA
Unit 1: First unit{DOTS}2.1
1.1   Epsilon intro{DOTS}2.2
1.2   Zeta{DOTS}2.5
Unit 2 : Second unit
2.1   Eta{DOTS}2.7
2.2   Theta{DOTS}2.7
"""


def _module(contents: str = CONTENTS_M1) -> list[SourceFile]:
    ch1 = _body(1, 9, {2: "1. OVERVIEW OF ALPHA", 4: "2. BETA RULES AND EXCEPTIONS", 6: "3. GAMMA"})
    ch2 = _body(2, 10, {2: "1.1 EPSILON INTRO", 5: "1.2 ZETA", 7: "2.1 ETA", 8: "2.2 THETA"})
    return [
        _file("M1/IP", ["cover", contents]),
        _file("M1/Ch1", ch1, title="Chapter 1: Alpha Basics"),
        _file("M1/Ch2", ch2, title="Chapter 2: Delta"),
        _file("M1/Ch3/U1", _body(3, 3, {}), title="Unit 1: Unit file"),
        _file("M1/crossword", ["x"]),
        _file("practice-questions-M1", ["x"]),
    ]


def _tree(files: Sequence[SourceFile] | None = None) -> ConceptTree:
    return build_tree(1, files if files is not None else _module())


def test_paths_kinds_and_spans() -> None:
    tree = _tree()
    nodes = tree.by_path()
    assert all(PATH_RE.match(p) for p in nodes)
    assert nodes["P1"].kind == "paper" and nodes["P1/M1"].kind == "module"
    assert nodes["P1/M1/C1"].title == "Alpha Basics"
    # topics: the shallowest numbered level, the last number component, folded deeper entries
    topics = [p for p in nodes if p.startswith("P1/M1/C1/T")]
    assert topics == ["P1/M1/C1/T1", "P1/M1/C1/T2", "P1/M1/C1/T3"]
    spans = [(nodes[p].page_start, nodes[p].page_end) for p in topics]
    assert spans == [(2, 3), (4, 5), (6, 9)]  # last topic runs to the file's last page
    assert nodes["P1/M1/C1/T2"].title == "Beta rules and exceptions"
    assert nodes["P1/M1/C1/T2"].ordinal == 2 and nodes["P1/M1/C1/T2"].source == "contents"
    assert nodes["P1/M1/C1"].source == "part"
    assert (nodes["P1/M1/C1"].page_start, nodes["P1/M1/C1"].page_end) == (1, 9)
    assert not tree.warnings or all("S1" not in w for w in tree.warnings if "C1" in w)


def test_units_from_contents_lines_in_a_single_file_chapter() -> None:
    nodes = _tree().by_path()
    assert nodes["P1/M1/C2/U1"].source == "contents"
    assert (nodes["P1/M1/C2/U1"].page_start, nodes["P1/M1/C2/U1"].page_end) == (1, 6)
    assert (nodes["P1/M1/C2/U2"].page_start, nodes["P1/M1/C2/U2"].page_end) == (7, 10)
    assert nodes["P1/M1/C2/U1/T2"].page_start == 5
    assert nodes["P1/M1/C2/U1/T2"].page_end == 6  # last topic ends with its unit
    assert nodes["P1/M1/C2/U2/T1"].document_sha256 == nodes["P1/M1/C2"].document_sha256


def test_unit_file_chapter_has_no_document_of_its_own() -> None:
    nodes = _tree().by_path()
    chapter, unit = nodes["P1/M1/C3"], nodes["P1/M1/C3/U1"]
    assert chapter.document_sha256 is None and chapter.page_start is None
    assert unit.document_sha256 and (unit.page_start, unit.page_end) == (1, 3)
    assert unit.source == "part" and unit.title == "Unit file"
    assert any("C3" in w and "contents" in w for w in _tree().warnings)


def test_missing_label_is_placed_by_heading() -> None:
    contents = CONTENTS_M1.replace(f"3.   Gamma{DOTS}1.6", f"3.   Gamma{DOTS}")
    topic = _tree(_module(contents)).by_path()["P1/M1/C1/T3"]
    assert (topic.page_start, topic.source) == (6, "heading")


def test_wrong_label_keeps_label_page_and_warns() -> None:
    contents = CONTENTS_M1.replace(f"3.   Gamma{DOTS}1.6", f"3.   Gamma{DOTS}1.9")
    tree = _tree(_module(contents))
    assert tree.by_path()["P1/M1/C1/T3"].page_start == 9
    assert any("P1/M1/C1 3" in w and "S1" in w for w in tree.warnings)


def test_duplicate_topic_numbers_get_a_letter() -> None:
    contents = CONTENTS_M1.replace(f"3.   Gamma{DOTS}1.6", f"2.   Gamma{DOTS}1.6")
    tree = _tree(_module(contents))
    assert "P1/M1/C1/T2a" in tree.by_path()
    assert any("duplicate" in w for w in tree.warnings)


def test_appendix_list_is_not_chapter_topics() -> None:
    contents = CONTENTS_M1 + f"APPENDIX\n1.   Tables{DOTS}A.1\n2.   More{DOTS}A.2\n"
    assert "P1/M1/C2/U2/T3" not in _tree(_module(contents)).by_path()


def test_paper_without_modules_uses_chapter_paths() -> None:
    files = [
        _file("IP", ["DETAILED CONTENTS\nCHAPTER 5 - FIVE\n1.   One" + DOTS + "5.1\n"], paper=2),
        _file("Ch5", _body(5, 3, {1: "1. ONE"}), paper=2, title="Chapter 5: Five"),
        _file("appendix", ["x"], paper=2),
    ]
    tree = build_tree(2, files)
    assert list(tree.by_path()) == ["P2", "P2/C5", "P2/C5/T1"]
    assert map_files(tree, files)[files[2].sha256] == "not content: appendix"


def test_map_files_explains_every_file() -> None:
    files = _module()
    tree = _tree(files)
    mapping = map_files(tree, files)
    assert set(mapping) == {f.sha256 for f in files}
    by_part = {f.part: mapping[f.sha256] for f in files}
    assert by_part["M1/Ch1"] == "P1/M1/C1"
    assert by_part["M1/Ch3/U1"] == "P1/M1/C3/U1"
    assert by_part["M1/IP"] == "not content: initial pages"
    assert by_part["M1/crossword"] == "not content: crossword"
    assert by_part["practice-questions-M1"] == "practice: M1"


def test_p6_thin_tree_checks_syllabus() -> None:
    text = "Corporate and Economic Laws; Strategic Cost and Performance"
    syllabus = _file(
        None, [text], paper=6, title="Paper-6: Strategic Management", category="syllabus"
    )
    tree = build_tree(6, [syllabus])
    assert list(tree.by_path()) == ["P6", "P6/C1", "P6/C2", "P6/C3"]
    assert {n.source for n in tree.nodes()} == {"syllabus"}
    assert tree.warnings == ()
    bare = build_tree(6, [_file(None, ["nothing"], paper=6, title="Paper-6", category="syllabus")])
    assert len(bare.warnings) == 3


# --- golden trees on the real files (skipped when the dev database holds none) ---------

GOLDEN = Path(__file__).resolve().parents[1] / "golden_trees"


@pytest.fixture(scope="module")
def real_files() -> dict[int, list[SourceFile]]:
    try:
        engine = create_engine(get_settings().database_url)
        with Session(engine) as session:
            files = store.load_files(session, ["study_material"])
    except SQLAlchemyError:
        pytest.skip("dev database not reachable")
    by_paper: dict[int, list[SourceFile]] = {}
    for f in files:
        if f.paper is not None and f.paper <= 5:
            by_paper.setdefault(f.paper, []).append(f)
    if not by_paper:
        pytest.skip("dev database holds no study material")
    return by_paper


@pytest.mark.parametrize("paper", [1, 2, 3, 4, 5])
def test_golden_tree(paper: int, real_files: dict[int, list[SourceFile]]) -> None:
    golden = json.loads((GOLDEN / f"p{paper}.json").read_text())
    files = real_files.get(paper, [])
    if not any(n["document_sha256"] in {f.sha256 for f in files} for n in golden["nodes"]):
        pytest.skip(f"P{paper} study material not held")
    tree = build_tree(paper, files)
    chapters = golden["chapters"]
    got = [
        {
            "path": n.path,
            "kind": n.kind,
            "ordinal": n.ordinal,
            "source": n.source,
            "document_sha256": n.document_sha256,
            "page_start": n.page_start,
            "page_end": n.page_end,
        }
        for n in tree.nodes()
        if any(n.path == c or n.path.startswith(c + "/") for c in chapters)
    ]
    assert got == golden["nodes"]


def test_real_files_have_no_unexplained_file(real_files: dict[int, list[SourceFile]]) -> None:
    for paper, files in real_files.items():
        mapping = map_files(build_tree(paper, files), files)
        assert [f.part for f in files if f.sha256 not in mapping] == []
