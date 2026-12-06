from castudy.study.tree import Node, StudyTree, leaf_progress


def _tree() -> StudyTree:
    # P1 > C1 > (U1 > (T1, T2), U2) ; P1 > C2
    rows = [
        Node(1, None, "P1", 1, 1, 0),
        Node(2, 1, "P1/C1", 1, 1, 10),
        Node(3, 2, "P1/C1/U1", 1, 1, 6),
        Node(4, 3, "P1/C1/U1/T1", 1, 1, 3),
        Node(5, 3, "P1/C1/U1/T2", 1, 2, 3),
        Node(6, 2, "P1/C1/U2", 1, 2, 4),
        Node(7, 1, "P1/C2", 1, 2, 5),
    ]
    return StudyTree.build(reversed(rows))


def test_walk_and_relations() -> None:
    tree = _tree()
    assert list(tree.walk()) == [1, 2, 3, 4, 5, 6, 7]
    assert tree.ancestors(5) == [3, 2, 1]
    assert tree.leaves(2) == [4, 5, 6]
    assert tree.is_leaf(7) and not tree.is_leaf(3)


def test_leaf_progress_counts_leaves_per_pass() -> None:
    progress = leaf_progress(_tree(), [(4, 1), (6, 1), (7, 1), (4, 2)])
    assert progress[1][1] == (3, 4)
    assert progress[2][1] == (2, 3)
    assert progress[3][2] == (1, 2)
    assert progress[7][1] == (1, 1)
    assert progress[1][4] == (0, 4)
