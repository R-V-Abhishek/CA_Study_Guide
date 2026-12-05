import pytest

from castudy.concepts.models import ConceptNode, ConceptTree, SourceFile, path_from_part
from castudy.concepts.weightage import check_document, weightages
from castudy.concepts.weightage_map import P5_PART_MARKS, WEIGHTAGE_MAP

# Chapters per module as printed on the contents pages; the table must cover exactly these.
PARTS = {
    1: {1: range(1, 5), 2: range(5, 6), 3: range(6, 9), 4: range(9, 12), 5: range(12, 18)},
    2: {0: range(1, 16)},
    3: {1: range(1, 8), 2: range(8, 15), 3: range(15, 20)},
    4: {1: range(1, 9), 2: range(9, 13), 3: range(13, 21), 4: range(21, 29)},
    5: {1: range(1, 7), 2: range(7, 14), 3: range(14, 25), 4: range(1, 9)},
}


def _expected(paper: int) -> set[str]:
    paths = set()
    for module, chapters in PARTS[paper].items():
        for n in chapters:
            part = f"M{module}/Ch{n}" if module else f"Ch{n}"
            paths.add(path_from_part(paper, part) or "")
    return paths


def _tree(paper: int, pages: dict[str, tuple[int, int]] | None = None) -> ConceptTree:
    chapters = tuple(
        ConceptNode(
            paper=paper,
            kind="chapter",
            path=path,
            title=path,
            ordinal=i,
            source="part",
            page_start=(pages or {}).get(path, (None, None))[0],
            page_end=(pages or {}).get(path, (None, None))[1],
        )
        for i, path in enumerate(sorted(_expected(paper)), 1)
    )
    root = ConceptNode(
        paper=paper,
        kind="paper",
        path=f"P{paper}",
        title="x",
        ordinal=1,
        source="part",
        children=chapters,
    )
    return ConceptTree(edition="2027-05", paper=paper, root=root)


def test_table_covers_every_chapter_once() -> None:
    for paper, sections in WEIGHTAGE_MAP.items():
        listed = [p for s in sections.values() for p in s.chapters]
        assert len(listed) == len(set(listed)), paper
        assert set(listed) == _expected(paper), paper


def test_table_ranges_are_consistent() -> None:
    for paper, sections in WEIGHTAGE_MAP.items():
        assert all(sid.startswith(f"P{paper}-") for sid in sections)
        assert all(0 <= s.low < s.high <= 100 and s.chapters for s in sections.values())
        mid = sum((s.low + s.high) / 2 * s.scale for s in sections.values())
        assert mid == pytest.approx(100), paper  # the document's midpoints reconcile


def test_p5_parts_scale_by_marks() -> None:
    assert sorted(marks for _, marks in P5_PART_MARKS) == [20, 80]
    sections = WEIGHTAGE_MAP[5]
    assert {s.scale for sid, s in sections.items() if "-GST-" in sid} == {0.8}
    assert {s.scale for sid, s in sections.items() if "-CUS-" in sid} == {0.2}


def test_shares_sum_to_exactly_100_per_paper() -> None:
    trees = {p: _tree(p) for p in WEIGHTAGE_MAP}
    found, problems = weightages(trees, None)
    assert problems == []
    for paper in WEIGHTAGE_MAP:
        shares = [w.share for w in found if w.path.startswith(f"P{paper}/")]
        assert round(sum(shares) * 100) == 10000, paper
        assert all(s == round(s, 2) for s in shares)
    gst = next(w for w in found if w.path == "P5/M1/C1")
    assert (gst.section, gst.low, gst.high) == ("P5-GST-I", 36.0, 52.0)  # 45-65% of 80 marks


def test_share_follows_page_spans_and_unit_files() -> None:
    # P4 section II (25%) has 8 chapters: chapter 13 spans 30 pages, 14 spans 10, others 1 each
    pages = {"P4/M3/C13": (1, 30), "P4/M3/C14": (5, 14)}
    found, _ = weightages({4: _tree(4, pages)}, None)
    by_path = {w.path: w.share for w in found}
    assert by_path["P4/M3/C13"] == pytest.approx(25 * 30 / 46, abs=0.01)
    assert by_path["P4/M3/C14"] == pytest.approx(25 * 10 / 46, abs=0.01)
    assert by_path["P4/M3/C15"] == pytest.approx(25 / 46, abs=0.01)


def test_chapter_split_into_units_sums_unit_spans() -> None:
    tree = _tree(2)
    chapter = next(c for c in tree.root.children if c.path == "P2/C1")
    units = tuple(
        ConceptNode(
            paper=2,
            kind="unit",
            path=f"P2/C1/U{i}",
            title="u",
            ordinal=i,
            source="part",
            page_start=1,
            page_end=n,
        )
        for i, n in ((1, 10), (2, 20))
    )
    split = tree.model_copy(
        update={
            "root": tree.root.model_copy(
                update={
                    "children": tuple(
                        chapter.model_copy(update={"children": units}) if c is chapter else c
                        for c in tree.root.children
                    )
                }
            )
        }
    )
    by_path = {w.path: w.share for w in weightages({2: split}, None)[0]}
    # section I (11.5%): P2/C1 counts 30 pages, C2 and C3 one each
    assert by_path["P2/C1"] == pytest.approx(11.5 * 30 / 32, abs=0.01)


def test_unmapped_and_missing_chapters_are_problems() -> None:
    tree = _tree(1)
    extra = ConceptNode(
        paper=1, kind="chapter", path="P1/M9/C99", title="x", ordinal=99, source="part"
    )
    tree = tree.model_copy(
        update={"root": tree.root.model_copy(update={"children": (*tree.root.children[1:], extra)})}
    )
    _, problems = weightages({1: tree}, None)
    assert "P1/M9/C99: chapter in no weightage section" in problems
    assert any(p.startswith("P1/M1/C1:") and "not in the tree" in p for p in problems)
    assert any(p.startswith("P2: no concept tree") for p in problems)


def _document(text: str) -> SourceFile:
    return SourceFile(
        document_id=1,
        sha256="0" * 64,
        category="section_weightage",
        paper=None,
        part=None,
        title="Final",
        edition=None,
        attempt=None,
        role=None,
        extract_status="ok",
        pages=(text,),
    )


def _synthetic_document() -> str:
    parts = [
        f"{s.low:g}% – {s.high:g}%" if i % 2 else f"{s.low:g}%-{s.high:g}%"
        for i, s in enumerate(s for sections in WEIGHTAGE_MAP.values() for s in sections.values())
    ]
    marks = "PART-I-GOODS AND SERVICES TAX (80 MARKS) PART-II-CUSTOMS & FTP (20 MARKS)"
    return "\n".join(parts) + marks


def test_document_check_accepts_normalised_ranges() -> None:
    assert check_document(_document(_synthetic_document())) == []


def test_document_check_reports_missing_range_and_marks() -> None:
    text = _synthetic_document().replace("45%-65%", "46%-65%").replace("(80 MARKS)", "")
    problems = check_document(_document(text))
    assert any("45%-65%" in p for p in problems)
    assert any("80 MARKS" in p for p in problems)


def test_document_check_does_not_match_inside_larger_numbers() -> None:
    problems = check_document(_document(_synthetic_document().replace("0%-5%", "10%-5%")))
    assert any("0%-5%" in p for p in problems)


def test_weightages_passes_document_problems_through() -> None:
    _, problems = weightages({}, _document("nothing"))
    assert any(p.startswith("range ") for p in problems)


def test_table_ranges_appear_in_the_held_document() -> None:
    """Runs only where the dev database holds the "Final" weightage document."""
    from sqlalchemy import create_engine
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session

    from castudy.concepts import store

    engine = create_engine(
        "postgresql+psycopg://castudy:castudy@127.0.0.1:55432/castudy",
        connect_args={"options": "-c search_path=castudy", "connect_timeout": 2},
    )
    try:
        with Session(engine) as session:
            files = store.load_files(session, ["section_weightage"])
    except SQLAlchemyError:
        pytest.skip("no dev database")
    final = next((f for f in files if f.title.strip().lower() == "final"), None)
    if final is None:
        pytest.skip("weightage document not held")
    assert check_document(final) == []
