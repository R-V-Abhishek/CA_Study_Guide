"""Map v1 textbook nodes onto v2 concepts (the S1 mapper): path, title, parent, unmapped.

`path`: paper plus normalised title, scoped to the mapped parent's chapter (exact, unique).
`title`: fuzzy title (>= 0.85) in the same scope. `parent`: the nearest mapped ancestor
(subtopics always land here, on their topic). `unmapped`: no mapped ancestor.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from castudy.v1import.models import V1Node

Kind = Literal["path", "title", "parent", "unmapped"]
FUZZY = 0.85
LEVELS = ("module", "chapter", "unit", "topic", "subtopic")


@dataclass(frozen=True)
class ConceptRef:
    id: int
    path: str
    title: str
    kind: str
    paper: int


@dataclass(frozen=True)
class Mapping:
    kind: Kind
    concept_id: int | None  # the concept itself, or the nearest mapped ancestor's


def normalise(title: str, level: str = "topic") -> str:
    t = title.lower()
    if level == "module":  # "Module 1" must keep its number
        return re.sub(r"[^a-z0-9]+", " ", t).strip()
    t = re.sub(r"^(chapter|unit|module)\s*\d+\s*[:.\-]?\s*", "", t)
    t = re.sub(r"^\d+(\.\d+)*\s*", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _chapter_scope(path: str) -> str:
    found = re.match(r"P\d(?:/M\d+)?/C\d+", path)
    return found.group(0) if found else path


def _paper_number(paper_id: str, codes: dict[str, str]) -> int | None:
    code = codes.get(paper_id) or paper_id.rsplit(".", 1)[-1]
    found = re.fullmatch(r"P(\d)", code)
    return int(found.group(1)) if found else None


def map_nodes(
    nodes: list[V1Node], papers: dict[str, str], concepts: list[ConceptRef]
) -> dict[str, Mapping]:
    """node id -> mapping. `papers` is paper id -> code ("P1")."""
    by_paper: dict[int, list[ConceptRef]] = {}
    for concept in concepts:
        by_paper.setdefault(concept.paper, []).append(concept)
    roots = {c.paper: c for c in concepts if c.kind == "paper"}
    mapped: dict[str, Mapping] = {}
    for level in LEVELS:
        for node in sorted((n for n in nodes if n.level == level), key=lambda n: (n.seq, n.id)):
            parent = mapped.get(node.parent_id) if node.parent_id else None
            paper = _paper_number(node.paper_id, papers)
            parent_id = parent.concept_id if parent and parent.kind != "unmapped" else None
            if level == "subtopic":  # app-authored leaf under its topic
                mapped[node.id] = Mapping("parent", parent_id) if parent_id else _none(roots, paper)
                continue
            name = normalise(node.name, level)
            cands = [
                c
                for c in by_paper.get(paper or 0, [])
                if c.kind == level or (level == "topic" and c.kind == "unit")
            ]
            parent_concept = next((c for c in concepts if c.id == parent_id), None)
            if parent_concept is not None and parent_concept.kind != "paper":
                scope = (
                    parent_concept.path
                    if level == "chapter"
                    else _chapter_scope(parent_concept.path)
                )
                cands = [c for c in cands if c.path.startswith(scope + "/")] or cands
            exact = [c for c in cands if normalise(c.title, c.kind) == name]
            if len(exact) == 1:
                mapped[node.id] = Mapping("path", exact[0].id)
                continue
            best = max(cands, key=lambda c: _ratio(c, name), default=None)
            if best is not None and _ratio(best, name) >= FUZZY:
                mapped[node.id] = Mapping("title", best.id)
            elif parent_id:
                mapped[node.id] = Mapping("parent", parent_id)
            else:
                mapped[node.id] = _none(roots, paper)
    return mapped


def _ratio(concept: ConceptRef, name: str) -> float:
    return SequenceMatcher(None, normalise(concept.title, concept.kind), name).ratio()


def _none(roots: dict[int, ConceptRef], paper: int | None) -> Mapping:
    """Unmapped; the paper's root concept is only where a note may still land."""
    root = roots.get(paper or 0)
    return Mapping("unmapped", root.id if root else None)
