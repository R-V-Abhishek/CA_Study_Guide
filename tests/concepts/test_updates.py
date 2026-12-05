from castudy.concepts.models import SourceFile
from castudy.concepts.updates import parse_updates
from castudy.testing.concepts import fixture_trees, sha


def _file(
    name: str,
    paper: int,
    pages: tuple[str, ...],
    category: str = "statutory_update",
    attempt: str | None = "2026-11",
    edition: str | None = "2026-05",
) -> SourceFile:
    return SourceFile(
        document_id=1,
        sha256=sha(name),
        category=category,
        paper=paper,
        part=None,
        title=name,
        edition=edition,
        attempt=attempt,
        role=None,
        extract_status="ok",
        pages=pages,
    )


P4_STAT = (
    "PAPER 4 STATUTORY UPDATE\nChapter  Chapter  Details\nNo.  Name\n1  Capital Gains  text",
    "CHAPTER   1\nCAPITAL GAINS\n"
    "1.   Reinvestment limit changed [section 54F of the Act]\n"
    "second line of the block\n"
    "2.   Exemption notified under section 10 of the Income-tax Act, 1961\n",
    "tail of block 2\nCHAPTER   2\nDEDUCTION OF TAX\nAT SOURCE\n"
    "1.   Rate changed for section 393 of the Income-tax Act, 2025\n",
)


def test_statutory_blocks_by_chapter_title() -> None:
    blocks = parse_updates([_file("p4", 4, P4_STAT)], fixture_trees())
    assert [(b.path, b.title[:12], b.page_start, b.page_end) for b in blocks] == [
        ("P4/M1/C1", "Reinvestment", 2, 2),
        ("P4/M1/C1", "Exemption no", 2, 3),
        ("P4/M1/C2", "Rate changed", 3, 3),
    ]
    assert all(b.document_sha256 == sha("p4") and b.paper == 4 for b in blocks)
    assert blocks[0].chapter_label == "CHAPTER 1"
    assert blocks[0].attempt == "2026-11"
    assert blocks[0].kind == "statutory_update"


def test_p4_keys_use_the_act_of_the_attempt() -> None:
    old = parse_updates([_file("p4", 4, P4_STAT)], fixture_trees())
    assert "IT1961:54F" in old[0].keys
    assert "IT1961:10" in old[1].keys
    assert "IT2025:393" in old[2].keys  # an explicit Act wins
    new = parse_updates([_file("p4", 4, P4_STAT, attempt="2027-05")], fixture_trees())
    assert "IT2025:54F" in new[0].keys


def test_attempt_falls_back_to_edition() -> None:
    blocks = parse_updates(
        [_file("p4", 4, P4_STAT, attempt=None, edition="2027-05")], fixture_trees()
    )
    assert blocks[0].attempt == "2027-05"
    assert "IT2025:54F" in blocks[0].keys


def test_title_beats_number_for_older_editions() -> None:
    # an older edition numbered the capital gains chapter 7: the title still finds chapter 1
    pages = ("CHAPTER   7\nCAPITAL GAINS\n1.   Something [section 54F]\n",)
    (block,) = parse_updates([_file("old", 4, pages)], fixture_trees())
    assert block.path == "P4/M1/C1"


def test_number_fallback_needs_a_loose_title_match() -> None:
    loose = ("CHAPTER   2\nTAX DEDUCTED AT SOURCE RULES\n1.   A change [section 393]\n",)
    (block,) = parse_updates([_file("l", 4, loose)], fixture_trees())
    assert block.path == "P4/M1/C2"
    other = ("CHAPTER   2\nWHOLLY UNRELATED HEADING\n1.   A change [section 393]\n",)
    (block,) = parse_updates([_file("o", 4, other)], fixture_trees())
    assert block.path is None
    assert block.chapter_label == "CHAPTER 2"


def test_unnumbered_chapter_is_one_block() -> None:
    pages = ("CHAPTER   1\nCAPITAL GAINS\nGovernment notified section 47(viiab) securities\n",)
    (block,) = parse_updates([_file("u", 4, pages)], fixture_trees())
    assert (block.path, block.title) == ("P4/M1/C1", "CAPITAL GAINS")
    assert "IT1961:47" in block.keys


def test_judicial_blocks_number_across_chapters_and_may_have_no_chapter() -> None:
    pages = (
        "Chapter 1: Capital Gains\n1.   A v. B [2023] 1 ITR 1 (SC)\nunder section 54F\n"
        "Chapter 2: Deduction of Tax at Source\n2.   C v. D [2023] 2 ITR 2 (SC)\n",
    )
    blocks = parse_updates([_file("j", 4, pages, "judicial_update")], fixture_trees())
    assert [(b.kind, b.path) for b in blocks] == [
        ("judicial_update", "P4/M1/C1"),
        ("judicial_update", "P4/M1/C2"),
    ]
    bare = ("1.   A v. B (2025) 1 ITR 1 (SC)\ntext\n2.\n(2026) 2 ITR 2 (SC)\nsection 37(1)\n",)
    blocks = parse_updates([_file("j2", 4, bare, "judicial_update")], fixture_trees())
    assert [b.path for b in blocks] == [None, None]
    assert [b.title for b in blocks][1] == "(2026) 2 ITR 2 (SC)"
    assert "IT1961:37" in blocks[1].keys


def test_p5_parts_pick_module() -> None:
    from castudy.concepts.models import ConceptNode, ConceptTree

    def chapter(path: str, title: str, n: int) -> ConceptNode:
        return ConceptNode(
            paper=5, kind="chapter", path=path, title=title, ordinal=n, source="part"
        )

    root = ConceptNode(
        paper=5,
        kind="paper",
        path="P5",
        title="Indirect Tax",
        ordinal=1,
        source="part",
        children=(
            chapter("P5/M1/C5", "Chapter 5: Time of Supply", 1),
            chapter("P5/M4/C5", "Chapter 5: Importation and Exportation of Goods", 2),
        ),
    )
    trees = {5: ConceptTree(edition="2027-05", paper=5, root=root)}
    pages = (
        "PART -I: GOODS\nAND SERVICES\nTAX\nCHAPTER   5\nTIME OF SUPPLY\n"
        "1.   Change in section 13 of the CGST Act\n"
        "PART II: CUSTOMS\n& FOREIGN TRADE\nPOLICY\nCHAPTER   5\nIMPORTATION AND\n"
        "EXPORTATION OF GOODS\n1.   Rules amended [section 47 of the Customs Act]\n",
    )
    blocks = parse_updates([_file("p5", 5, pages)], trees)
    assert [(b.chapter_label, b.path) for b in blocks] == [
        ("Part I CHAPTER 5", "P5/M1/C5"),
        ("Part II CHAPTER 5", "P5/M4/C5"),
    ]
    assert "GST:13" in blocks[0].keys
    assert "CUS:47" in blocks[1].keys


def test_other_categories_and_unassigned_papers_are_skipped() -> None:
    skipped = [
        _file("sm", 4, P4_STAT, "study_material"),
        _file("none", 4, P4_STAT).model_copy(update={"paper": None}),
    ]
    assert parse_updates(skipped, fixture_trees()) == []


def test_unknown_tree_keeps_blocks_unresolved() -> None:
    blocks = parse_updates([_file("p4", 4, P4_STAT)], {})
    assert [b.path for b in blocks] == [None, None, None]
