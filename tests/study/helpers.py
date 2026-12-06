from castudy.study.tree import Node, StudyTree

# P1(1) > C1(2) > U1(3) > T1(4), T2(5); C1 > U2(6); P1 > C2(7)
KINDS = {1: "paper", 2: "chapter", 3: "unit", 4: "topic", 5: "topic", 6: "unit", 7: "chapter"}


def sample_tree() -> StudyTree:
    rows = [
        Node(1, None, "P1", 1, 1, 0),
        Node(2, 1, "P1/C1", 1, 1, 10),
        Node(3, 2, "P1/C1/U1", 1, 1, 6),
        Node(4, 3, "P1/C1/U1/T1", 1, 1, 3),
        Node(5, 3, "P1/C1/U1/T2", 1, 2, 3),
        Node(6, 2, "P1/C1/U2", 1, 2, 4),
        Node(7, 1, "P1/C2", 1, 2, 5),
    ]
    return StudyTree.build(rows)
