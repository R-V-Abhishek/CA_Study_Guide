"""Concept-tree builder (lane A). Contract frozen in L0; lane A replaces the bodies.

Pure functions: no database, network or clock (contract 2).
"""

from collections.abc import Sequence

from castudy.concepts.models import EDITION, ConceptTree, SourceFile


def build_tree(paper: int, files: Sequence[SourceFile], *, edition: str = EDITION) -> ConceptTree:
    """The paper's tree (P1-P5 from the study material, P6 thin tree from its syllabus).

    `files` holds every held study-material file of the paper (P6: its syllabus file), front
    matter included: the module initial pages (`part` ending in `IP`) carry the detailed
    contents the tree is built from (S2). Paths, kinds and sources follow
    `castudy.concepts.models`. Node page spans are PDF pages of `document_sha256`; a chapter
    split over unit files has no document of its own. Every topic title is checked against
    the text near its page (S1); misses go to `ConceptTree.warnings`.
    """
    raise NotImplementedError("lane A")


def map_files(tree: ConceptTree, files: Sequence[SourceFile]) -> dict[str, str]:
    """sha256 -> the concept path a content file covers (chapter or unit), or a reason
    starting with `not content:` (initial pages, crossword, annexure, appendix, copyright,
    notifications) or `practice:` (practice-question files, whose items carry `meta.group`).
    Every file of the paper gets an entry, so exit criterion 2 can count unexplained files."""
    raise NotImplementedError("lane A")
