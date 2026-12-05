from castudy.concepts.lexical import LexicalIndex, file_passages, tokens
from castudy.testing.concepts import P1_C2, P1_U1, fixture_files, fixture_trees


def _entries() -> list:
    trees, files = fixture_trees(), fixture_files()
    out = []
    for file in files[1]:
        if file.sha256 == P1_U1:
            out += file_passages(file, "P1/M1/C1/U1", trees[1])
        elif file.sha256 == P1_C2:
            out += file_passages(file, "P1/M1/C2", trees[1])
    return out


def test_tokens_drop_stopwords_and_short_words() -> None:
    assert tokens("The cost of Ind AS 2 inventories, per the question") == [
        "cost",
        "ind",
        "inventories",
    ]


def test_passages_are_two_page_windows_with_deepest_node_of_first_page() -> None:
    passages = {p.page: p for p, _ in _entries() if p.sha256 == P1_U1}
    assert sorted(passages) == [1, 2, 3]  # 4 pages, windows of 2, step 1
    assert passages[1].node == "P1/M1/C1/U1"  # page 1 is outside the topics
    assert passages[2].node == "P1/M1/C1/U1/T1"
    assert passages[3].node == "P1/M1/C1/U1/T1"
    assert {p.chapter for p in passages.values()} == {"P1/M1/C1"}


def test_rank_scores_only_matching_passages_best_first() -> None:
    index = LexicalIndex(_entries())
    hits = index.rank(tokens("lease liability right-of-use asset lessee"))
    assert hits and hits[0][0].chapter == "P1/M1/C2"
    assert all(score > 0 for _, score in hits)
    assert index.rank(["zzzzqq"]) == []
    assert [h[0] for h in index.rank(tokens("lease liability"), skip=lambda p: True)] == []
    assert index.rank(tokens("lease liability")) == index.rank(tokens("lease liability"))
