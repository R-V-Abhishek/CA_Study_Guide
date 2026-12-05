from collections.abc import Mapping, Sequence

from castudy.concepts.mine import mine_rules
from castudy.concepts.models import ConceptTree, SourceFile
from castudy.testing.concepts import (
    P1_C2,
    P1_U1,
    P1_U2,
    P4_C1,
    P4_C2,
    fixture_files,
    fixture_trees,
    sha,
)

FILE_MAP = {
    P1_U1: "P1/M1/C1/U1",
    P1_U2: "P1/M1/C1/U2",
    P1_C2: "P1/M1/C2",
    P4_C1: "P4/M1/C1",
    P4_C2: "P4/M1/C2",
}


def _rules(
    trees: Mapping[int, ConceptTree] | None = None,
    files: Mapping[int, Sequence[SourceFile]] | None = None,
) -> dict[str, object]:
    found = mine_rules(trees or fixture_trees(), files or fixture_files(), FILE_MAP)
    return {r.key: r for r in found}


def test_defining_keys_from_titles() -> None:
    rules = _rules()
    unit = rules["INDAS:2"]
    assert (unit.kind, unit.path, unit.paper) == ("defining", "P1/M1/C1/U1", 1)  # type: ignore[attr-defined]
    # named by the chapter title and a topic title: the chapter
    assert rules["INDAS:116"].path == "P1/M1/C2"  # type: ignore[attr-defined]
    # P4 text is the 2025 Act
    assert rules["IT2025:67"].path == "P4/M1/C1/T1"  # type: ignore[attr-defined]
    assert rules["IT2025:393"].kind == "defining"  # type: ignore[attr-defined]


def test_mentions_count_pages() -> None:
    rules = _rules()
    assert rules["INDAS:2"].mentions == 2  # type: ignore[attr-defined]


def test_dominant_from_body() -> None:
    rules = _rules()
    # Ind AS 115 is only mentioned in the leases chapter, never in a title
    rule = rules["INDAS:115"]
    assert (rule.kind, rule.path) == ("dominant", "P1/M1/C2")  # type: ignore[attr-defined]


def _file(name: str, pages: tuple[str, ...]) -> SourceFile:
    return SourceFile(
        document_id=1,
        sha256=sha(name),
        category="study_material",
        paper=1,
        part="M1/Ch1",
        title=name,
        edition="2027-05",
        attempt=None,
        role="reference",
        extract_status="ok",
        pages=pages,
    )


def test_ambiguous_when_chapters_share_a_key() -> None:
    a, b = _file("a", ("see Ind AS 99",) * 2), _file("b", ("see Ind AS 99",) * 2)
    third = _file("c", ("Ind AS 98 only here",))
    rules = {
        r.key: r
        for r in mine_rules(
            fixture_trees(),
            {1: [a, b, third]},
            {sha("a"): "P1/M1/C1", sha("b"): "P1/M1/C2", sha("c"): "P1/M1/C2"},
        )
    }
    assert rules["INDAS:99"].kind == "ambiguous"
    assert rules["INDAS:99"].path is None
    assert rules["INDAS:99"].candidates == ("P1/M1/C1", "P1/M1/C2")
    assert rules["INDAS:99"].mentions == 4
    assert rules["INDAS:98"].kind == "dominant"


def test_dominance_needs_sixty_percent_and_twice_the_runner_up() -> None:
    def rule(first: int, second: int) -> str:
        files = [
            _file("a", ("Ind AS 77",) * first or ("x",)),
            _file("b", ("Ind AS 77",) * second or ("x",)),
        ]
        rules = mine_rules(
            fixture_trees(), {1: files}, {sha("a"): "P1/M1/C1", sha("b"): "P1/M1/C2"}
        )
        return next(r.kind for r in rules if r.key == "INDAS:77")

    assert rule(6, 3) == "dominant"
    assert rule(5, 3) == "ambiguous"
    assert rule(3, 3) == "ambiguous"


def test_cross_paper_key_is_ambiguous() -> None:
    p1 = _file("a", ("Ind AS 55 and SA 700",))
    p3 = _file("b", ("SA 700 and SA 701",)).model_copy(update={"paper": 3})
    rules = {
        r.key: r
        for r in mine_rules(
            fixture_trees(),
            {1: [p1], 3: [p3]},
            {sha("a"): "P1/M1/C1", sha("b"): "P3/M1/C1"},
        )
    }
    assert rules["SA:700"].kind == "ambiguous"
    assert rules["SA:700"].paper is None
    assert set(rules["SA:700"].candidates) == {"P1/M1/C1", "P3/M1/C1"}
    assert rules["SA:701"].paper == 3


def test_statutes_only_for_p6() -> None:
    rules = _rules()
    assert {k for k in rules if k.startswith("ACT:")} == {
        "ACT:CA2013",
        "ACT:FEMA",
        "ACT:SEBI",
        "ACT:IBC",
    }
    assert all(
        rules[k].path == "P6/C1" and rules[k].paper == 6 for k in rules if k.startswith("ACT:")
    )  # type: ignore[attr-defined]
    trees = {p: t for p, t in fixture_trees().items() if p != 6}
    assert not any(k.startswith("ACT:") for k in _rules(trees))


def test_body_statute_names_in_p1_to_p5_are_not_mined() -> None:
    page = _file("a", ("under the Companies Act and FEMA, SEBI, Ind AS 5",))
    rules = mine_rules({1: fixture_trees()[1]}, {1: [page]}, {sha("a"): "P1/M1/C1"})
    keys = {r.key for r in rules}
    assert "INDAS:5" in keys
    assert not any(k.startswith("ACT:") for k in keys)


def test_deterministic_and_sorted() -> None:
    first = mine_rules(fixture_trees(), fixture_files(), FILE_MAP)
    assert first == mine_rules(fixture_trees(), fixture_files(), FILE_MAP)
    assert [r.key for r in first] == sorted(r.key for r in first)
