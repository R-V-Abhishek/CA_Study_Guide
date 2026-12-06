"""A pure index over one edition's concept rows, shared by the API and the study rules (L0).

Progress counts leaves: for a node and a pass, `done` is how many leaf concepts under it
(itself when it is a leaf) have that pass logged, out of `total` leaves.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

PASSES = (1, 2, 3, 4)


@dataclass(frozen=True)
class Node:
    id: int
    parent_id: int | None
    path: str
    paper: int
    ordinal: int
    pages: int  # page_end - page_start + 1, or 0 without a span


@dataclass
class StudyTree:
    nodes: dict[int, Node]
    children: dict[int, list[int]] = field(default_factory=lambda: defaultdict(list))

    @classmethod
    def build(cls, nodes: Iterable[Node]) -> "StudyTree":
        tree = cls(nodes={node.id: node for node in nodes})
        for node in sorted(tree.nodes.values(), key=lambda n: (n.parent_id or 0, n.ordinal)):
            if node.parent_id is not None and node.parent_id in tree.nodes:
                tree.children[node.parent_id].append(node.id)
        return tree

    def roots(self) -> list[int]:
        return sorted(
            (n.id for n in self.nodes.values() if n.parent_id not in self.nodes),
            key=lambda i: self.nodes[i].paper,
        )

    def is_leaf(self, node_id: int) -> bool:
        return not self.children.get(node_id)

    def ancestors(self, node_id: int) -> list[int]:
        """Parent first, root last."""
        found: list[int] = []
        parent = self.nodes[node_id].parent_id
        while parent is not None and parent in self.nodes:
            found.append(parent)
            parent = self.nodes[parent].parent_id
        return found

    def descendants(self, node_id: int) -> Iterator[int]:
        """Depth first in printed order, excluding the node itself."""
        for child in self.children.get(node_id, ()):
            yield child
            yield from self.descendants(child)

    def subtree(self, node_id: int) -> list[int]:
        return [node_id, *self.descendants(node_id)]

    def leaves(self, node_id: int) -> list[int]:
        return [i for i in self.subtree(node_id) if self.is_leaf(i)]

    def walk(self) -> Iterator[int]:
        """Every node, depth first in printed order, papers in order."""
        for root in self.roots():
            yield from self.subtree(root)


def leaf_progress(
    tree: StudyTree, done: Iterable[tuple[int, int]]
) -> dict[int, dict[int, tuple[int, int]]]:
    """node id -> pass -> (done leaves, total leaves), from logged (concept id, pass) pairs."""
    logged: defaultdict[int, set[int]] = defaultdict(set)
    for concept_id, pass_no in done:
        logged[pass_no].add(concept_id)
    result: dict[int, dict[int, tuple[int, int]]] = {}

    def visit(node_id: int) -> dict[int, tuple[int, int]]:
        kids = tree.children.get(node_id, ())
        if not kids:
            counts = {p: (int(node_id in logged.get(p, ())), 1) for p in PASSES}
        else:
            counts = {p: (0, 0) for p in PASSES}
            for kid in kids:
                for p, (d, t) in visit(kid).items():
                    counts[p] = (counts[p][0] + d, counts[p][1] + t)
        result[node_id] = counts
        return counts

    for root in tree.roots():
        visit(root)
    return result
