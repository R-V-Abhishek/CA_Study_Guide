"""Tagging cascade (lane C). Contract frozen in L0; lane C replaces the bodies.

Pure: built once per run from the trees, rules and study-material pages; no database.
"""

from collections.abc import Mapping, Sequence

from castudy.concepts.models import CitationRule, ConceptTree, SourceFile, TagItem, TagResult

TAGGER_VERSION = "0"
DEFAULT_MARGIN = 0.10  # S4; calibrated on the golden labels at integration


class Tagger:
    def __init__(
        self,
        trees: Mapping[int, ConceptTree],
        rules: Sequence[CitationRule],
        files: Mapping[int, Sequence[SourceFile]],
        file_map: Mapping[str, str],
        *,
        margin: float = DEFAULT_MARGIN,
    ) -> None:
        """`files` are the study-material files per paper (the lexical index's text);
        `file_map` is `tree.map_files` over all papers (source structure)."""
        raise NotImplementedError("lane C")

    def fingerprint(self, paper: int | None) -> str:
        """Everything a tag of an item of this paper depends on besides the item: the trees,
        rules and index text it uses, TAGGER_VERSION and the margin. P6 (and None) cover
        P1-P6. Unchanged inputs give the same value."""
        raise NotImplementedError("lane C")

    def tag_all(self, items: Sequence[TagItem]) -> list[TagResult]:
        """One result per item, in input order. The cascade (contract 4, S3/S4):

        1. source: the item's file maps to a concept (`file_map`), or a practice question's
           `meta.group` names one (through its title's citation key)
        2. citation: `defining`/`dominant` rules of the item's keys agree on one chapter
        3. lexical: passage BM25 over the paper's index (P6: P1-P5), accepted when it agrees
           with a citation candidate or the RTP printed topic, or its relative margin over
           the runner-up chapter is >= `margin`
        4. otherwise `leftover` with a reason

        Every tagged result has exactly one primary tag at chapter level or deeper (unit and
        topic only when they pass their own acceptance, D2). Case children without a tag of
        their own inherit their case's tags (D5); evidence records the inheritance.
        """
        raise NotImplementedError("lane C")
