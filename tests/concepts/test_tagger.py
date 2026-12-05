from castudy.concepts.models import CitationRule, ConceptTree, TagItem, TagResult
from castudy.concepts.tagger import TAGGER_VERSION, Tagger
from castudy.testing.concepts import (
    P1_C2,
    P1_PRACTICE,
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
    P1_PRACTICE: "practice: M1",  # map_files also yields non-path entries
    "0" * 64: "not content: initial pages",
}
INVENTORIES = "Net realisable value of inventories, cost formulas FIFO weighted average cost."
LEASES = "Lessee lease liability, right-of-use asset, lease payments and sale and leaseback."


def rule(
    key: str, kind: str, path: str | None, paper: int | None = 1, **kw: object
) -> CitationRule:
    return CitationRule(key=key, kind=kind, paper=paper, path=path, **kw)  # type: ignore[arg-type]


RULES = [
    rule("INDAS:2", "defining", "P1/M1/C1/U1"),
    rule("INDAS:16", "defining", "P1/M1/C1/U2"),
    rule("INDAS:116", "defining", "P1/M1/C2"),
    rule("INDAS:115", "ambiguous", None, candidates=("P1/M1/C1/U1", "P1/M1/C2")),
    rule("IT2025:67", "defining", "P4/M1/C1/T1", paper=4),
    rule("IT2025:393", "defining", "P4/M1/C2/T1", paper=4),
    rule("ACT:CA2013", "defining", "P6/C1", paper=6),
]


def make(margin: float = 0.10, rules: list[CitationRule] | None = None, trees=None) -> Tagger:
    return Tagger(
        trees or fixture_trees(),
        RULES if rules is None else rules,
        fixture_files(),
        FILE_MAP,
        margin=margin,
    )


def item(
    item_id: int,
    question: str,
    *,
    paper: int | None = 1,
    sha_: str | None = None,
    answer: str = "",
    kind: str = "question",
    parent: int | None = None,
    category: str = "mtp",
    attempt: str | None = "2027-05",
    part: str | None = None,
    meta: dict | None = None,
) -> TagItem:
    return TagItem(
        item_id=item_id,
        document_sha256=sha_ or sha(f"exam-{paper}"),
        number=str(item_id),
        parent_item_id=parent,
        paper=paper,
        category=category,
        kind=kind,
        attempt=attempt,
        edition=attempt,
        part=part,
        meta=meta or {},
        question_text=question,
        answer_text=answer,
    )


def tag_one(tagger: Tagger, it: TagItem) -> TagResult:
    return tagger.tag_all([it])[0]


def test_source_step_uses_the_file_map() -> None:
    result = tag_one(make(), item(1, "anything", sha_=P1_C2, category="study_material"))
    tag = result.primary()
    assert tag and (tag.path, tag.method) == ("P1/M1/C2", "source")
    assert len(result.tags) == 1


def test_practice_group_resolves_through_key_then_title() -> None:
    practice = {"sha_": P1_PRACTICE, "part": "practice-questions-M1"}
    by_key = item(1, "Q", meta={"group": "INDIAN ACCOUNTING STANDARD 2: INVENTORIES"}, **practice)
    tag = tag_one(make(), by_key).primary()
    assert tag and (tag.path, tag.method) == ("P1/M1/C1/U1", "source")
    by_title = item(2, "Q", meta={"group": "PROPERTY, PLANT AND EQUIPMENT"}, **practice)
    tag = tag_one(make(rules=[]), by_title).primary()
    assert tag and (tag.path, tag.method) == ("P1/M1/C1/U2", "source")


def test_citation_picks_deepest_shared_path() -> None:
    result = tag_one(make(), item(1, "Tax under section 393 of the Income-tax Act, 2025", paper=4))
    tag = result.primary()
    assert tag and (tag.path, tag.method) == ("P4/M1/C2/T1", "citation")
    assert tag.evidence["keys"] == ["IT2025:393"]


def test_citation_chapter_when_paths_differ_and_needs_two_to_one() -> None:
    both_units = tag_one(
        make(), item(1, "Ind AS 2 and Ind AS 16 and Ind AS 116 compared")
    ).primary()
    assert both_units and (both_units.path, both_units.method) == ("P1/M1/C1", "citation")
    tie = tag_one(make(), item(2, f"Ind AS 2 versus Ind AS 116. {INVENTORIES}")).primary()
    assert tie and tie.method == "lexical"  # 2 vs 2 votes: no citation winner


def test_1961_keys_never_resolve() -> None:
    old = item(1, "Tax under section 393", paper=4, attempt="2026-11")
    result = tag_one(make(), old)  # item_act: 1961 -> IT1961:393, no rule
    assert result.primary() is None or result.primary().method != "citation"  # type: ignore[union-attr]


def test_lexical_accepts_on_margin_and_descends_by_d2() -> None:
    tag = tag_one(make(), item(1, INVENTORIES)).primary()
    assert tag and tag.method == "lexical"
    assert tag.path.startswith("P1/M1/C1")
    assert tag.evidence["accepted_by"] == "margin"
    assert len(tag.evidence["top"]) <= 3
    assert tag_one(make(), item(2, LEASES)).primary().path.startswith("P1/M1/C2")  # type: ignore[union-attr]


def test_lexical_stays_at_chapter_when_sub_levels_fail_margin() -> None:
    chapter_only = tag_one(make(margin=1.5), item(1, INVENTORIES, paper=1))
    assert chapter_only.primary() is None  # chapter margin itself fails, see below
    tagger = make(margin=0.10)
    path, levels = tagger._descend("P1/M1/C1", {"P1/M1/C1/U1": 5.0, "P1/M1/C1/U2": 4.8})
    assert (path, levels) == ("P1/M1/C1", [])
    path, levels = tagger._descend("P1/M1/C1", {"P1/M1/C1/U1/T1": 5.0, "P1/M1/C1/U1/T2": 1.0})
    assert path == "P1/M1/C1/U1/T1" and len(levels) == 2


def test_margin_abstention_gives_precise_reason() -> None:
    result = tag_one(make(margin=1.5), item(1, f"{INVENTORIES} {LEASES}"))
    assert result.primary() is None and result.tags == ()
    assert result.leftover and result.leftover.startswith("lexical margin")
    assert " vs P1/M1/C" in result.leftover
    assert tag_one(make(), item(2, "zzzzqq xxyyzz")).leftover == "no lexical match"


def test_citation_candidate_accepts_a_low_margin_top_chapter() -> None:
    text = f"Ind AS 115 applies. {INVENTORIES} {LEASES}"
    low = tag_one(make(margin=1.5, rules=[]), item(1, text))
    assert low.leftover
    top = low.leftover.split(": ")[1].split(" vs ")[0]
    rules = [rule("INDAS:115", "ambiguous", None, candidates=(top,))]
    tag = tag_one(make(margin=1.5, rules=rules), item(1, text)).primary()
    assert tag and tag.evidence["accepted_by"] == "citation"


def test_rtp_topic_is_support_only() -> None:
    meta = {"topic": "Ind AS 116 Leases"}
    text = "Lessee lease liability right-of-use asset"
    result = tag_one(make(margin=1.5, rules=[]), item(1, text, category="rtp", meta=meta))
    tag = result.primary()
    assert tag and tag.path.startswith("P1/M1/C2")
    assert tag.evidence["accepted_by"] == "topic" and tag.evidence["topic_support"]
    unrelated = tag_one(make(), item(2, "zzzzqq xxyyzz", category="rtp", meta=meta))
    assert unrelated.primary() is None  # topic alone never tags


def test_case_gets_union_of_children_and_orphans_inherit() -> None:
    items = [
        item(10, "Case: inventories and leases", paper=1, kind="case_scenario"),
        item(11, INVENTORIES, paper=1, kind="mcq", parent=10),
        item(12, INVENTORIES + " weighted average", paper=1, kind="mcq", parent=10),
        item(13, LEASES, paper=1, kind="mcq", parent=10),
        item(14, "zzzzqq xxyyzz", paper=1, kind="mcq", parent=10),
    ]
    results = {r.item_id: r for r in make().tag_all(items)}
    case = results[10]
    assert case.primary() and case.primary().path == "P1/M1/C1"  # type: ignore[union-attr]
    assert {t.path for t in case.tags} == {"P1/M1/C1", "P1/M1/C2"}
    assert sum(t.primary for t in case.tags) == 1
    orphan = results[14]
    assert {t.path for t in orphan.tags} == {"P1/M1/C1", "P1/M1/C2"}
    assert all(t.evidence == {"inherited_from": 10} for t in orphan.tags)
    assert orphan.primary() is None and orphan.leftover  # inherited tags are never primary
    assert results[13].primary().path.startswith("P1/M1/C2")  # type: ignore[union-attr]


def test_p6_statute_tag_is_never_primary() -> None:
    text = f"Under the Companies Act, 2013 and Ind AS 2: {INVENTORIES}"
    result = tag_one(make(), item(1, text, paper=6))
    by_path = {t.path: t for t in result.tags}
    assert by_path["P6/C1"].primary is False
    assert result.primary() and result.primary().path.startswith("P1/")  # type: ignore[union-attr]
    only_statute = tag_one(make(margin=1.5), item(2, "Companies Act, 2013 zzzzqq", paper=6))
    assert only_statute.primary() is None and only_statute.leftover


def test_one_primary_and_deterministic_in_any_order() -> None:
    items = [
        item(1, INVENTORIES),
        item(2, LEASES),
        item(3, "Ind AS 2 and Ind AS 16", paper=1),
        item(4, "section 67", paper=4),
        item(5, "zzzzqq"),
    ]
    first = make().tag_all(items)
    assert first == make().tag_all(items)
    reordered = {r.item_id: r for r in make().tag_all(items[::-1])}
    assert all(reordered[r.item_id] == r for r in first)
    for result in first:
        assert sum(t.primary for t in result.tags) == (1 if result.tags else 0)


def test_fingerprint_tracks_trees_rules_and_version() -> None:
    base = make()
    assert base.fingerprint(1) == make().fingerprint(1)
    trees = fixture_trees()
    p1 = trees[1]
    renamed_root = p1.root.model_copy(update={"title": "Financial Reporting (new)"})
    changed = {**trees, 1: ConceptTree(edition=p1.edition, paper=1, root=renamed_root)}
    other = make(trees=changed)
    assert other.fingerprint(1) != base.fingerprint(1)
    assert other.fingerprint(6) != base.fingerprint(6)  # P6 covers P1-P6
    assert other.fingerprint(4) == base.fingerprint(4)
    assert make(rules=RULES[:-1]).fingerprint(6) != base.fingerprint(6)
    assert make(margin=0.2).fingerprint(1) != base.fingerprint(1)
    assert base.fingerprint(None) == base.fingerprint(6)
    assert TAGGER_VERSION == "4"


def test_p6_items_never_tag_lexically() -> None:
    assert tag_one(make(), item(1, INVENTORIES)).primary() is not None
    result = tag_one(make(), item(1, INVENTORIES, paper=6))
    assert result.primary() is None
    assert result.leftover.startswith("P6 item: lexical never tags alone; best P1/M1/C1")


def test_p6_case_union_is_never_primary() -> None:
    items = [
        item(20, "Case: inventories and leases", paper=6, kind="case_scenario"),
        item(21, f"Ind AS 2 applies. {INVENTORIES}", paper=6, kind="mcq", parent=20),
        item(22, "zzzzqq xxyyzz", paper=6, kind="mcq", parent=20),
    ]
    results = {r.item_id: r for r in make().tag_all(items)}
    assert results[21].primary() is not None  # the child's own citation
    case = results[20]
    assert case.primary() is None and case.leftover.startswith("P6 case:")
    assert {t.path for t in case.tags} == {"P1/M1/C1"}
    assert results[22].primary() is None and results[22].tags  # inherits, non-primary
