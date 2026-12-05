"""Section-wise weightage (lane B). Contract frozen in L0; lane B replaces the body."""

from collections.abc import Mapping

from castudy.concepts.models import ConceptTree, SourceFile, Weightage


def weightages(
    trees: Mapping[int, ConceptTree], document: SourceFile | None
) -> tuple[list[Weightage], list[str]]:
    """Chapter weightages from the committed section table (S5) and the problems found.

    Every chapter of P1-P5 is in exactly one section. `share` splits the paper's normalised
    section midpoints by chapter page count, so the shares of a paper sum to 100. When the
    "Final" section-weightage document is given, every range in the table must appear in its
    normalised text; a range that does not is a problem, as is a chapter in no section.
    """
    raise NotImplementedError("lane B")
