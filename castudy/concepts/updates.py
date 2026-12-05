"""Statutory and judicial update parser (lane B). Contract frozen in L0."""

from collections.abc import Mapping, Sequence

from castudy.concepts.models import ConceptTree, SourceFile, UpdateBlock


def parse_updates(
    files: Sequence[SourceFile], trees: Mapping[int, ConceptTree]
) -> list[UpdateBlock]:
    """Amendment/update blocks of every `statutory_update` and `judicial_update` file (S6).

    Updates group their content under study-material chapter headings ("CHAPTER 2"; P5 also
    "PART I: GOODS AND SERVICES TAX" / "PART II: CUSTOMS ..."), which resolve to chapter
    paths in the current tree by number (P5 Part II -> module 4). Each numbered block under a
    chapter becomes one `UpdateBlock` with the citation keys it names (`citation_keys`, with
    the Act the update is written under). The attempt is the file's `attempt`, else its
    `edition`. Blocks whose chapter cannot be resolved keep `path=None`.
    """
    raise NotImplementedError("lane B")
