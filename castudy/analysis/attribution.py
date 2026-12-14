"""Mark attribution over one slot's item tree (contract 2, `rule_version` 1), as pure functions.

A leaf (an item without children) carries its printed marks. A parent with printed marks whose
descendants carry none passes its marks evenly to its children, counting each OR set as one
unit and each choice group ("pick 2 of 3") as its pick. Alternatives of an OR group within one
parent share an `alt_set`.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CENT = Decimal("0.01")


@dataclass
class Node:
    item_id: int
    number: str
    kind: str
    marks: Decimal | None
    published: bool
    or_group: str | None = None
    choices: list[Any] = field(default_factory=list)  # item-level `blocks.choices`
    children: list["Node"] = field(default_factory=list)


@dataclass(frozen=True)
class LeafMark:
    item_id: int
    marks: Decimal | None  # None: the paper prints no marks for this leaf
    alt_set: str | None  # "<parent item id>:<or_group>"; OR alternatives share it
    published: bool


def build_trees(nodes: list[Node], parents: dict[int, int | None]) -> list[Node]:
    """Link `nodes` (siblings in paper order) into trees; returns the top-level nodes."""
    by_id = {n.item_id: n for n in nodes}
    roots: list[Node] = []
    for node in nodes:
        parent = parents.get(node.item_id)
        if parent is None:
            roots.append(node)
        else:
            by_id[parent].children.append(node)
    return roots


def _carries_marks(node: Node) -> bool:
    return any(c.marks is not None or _carries_marks(c) for c in node.children)


def _units(node: Node) -> int:
    grouped = {n for g in node.choices for n in g["numbers"]}
    keys = {
        ("or", c.or_group) if c.or_group else ("item", c.item_id)
        for c in node.children
        if c.number not in grouped
    }
    picks = sum(
        min(g["pick"], sum(1 for c in node.children if c.number in g["numbers"]))
        for g in node.choices
    )
    return max(1, len(keys) + int(picks))


def leaf_marks(root: Node) -> list[LeafMark]:
    """Every leaf under `root` (or `root` itself) with its attributed marks."""
    out: list[LeafMark] = []

    def walk(node: Node, inherited: Decimal | None, alt: str | None) -> None:
        own = node.marks if node.marks is not None else inherited
        if not node.children:
            out.append(LeafMark(node.item_id, own, alt, node.published))
            return
        share: Decimal | None = None
        if own is not None and not _carries_marks(node):
            share = (own / _units(node)).quantize(CENT, ROUND_HALF_UP)
        sizes: dict[str, int] = {}
        for child in node.children:
            if child.or_group:
                sizes[child.or_group] = sizes.get(child.or_group, 0) + 1
        for child in node.children:
            child_alt = alt
            if alt is None and child.or_group and sizes[child.or_group] > 1:
                child_alt = f"{node.item_id}:{child.or_group}"
            walk(child, share, child_alt)

    walk(root, None, None)
    return out
