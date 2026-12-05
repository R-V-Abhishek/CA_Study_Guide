"""Citation dictionary miner (lane B). Contract frozen in L0; lane B replaces the body."""

from collections.abc import Mapping, Sequence

from castudy.concepts.models import CitationRule, ConceptTree, SourceFile


def mine_rules(
    trees: Mapping[int, ConceptTree],
    files: Mapping[int, Sequence[SourceFile]],
    file_map: Mapping[str, str],
) -> list[CitationRule]:
    """Citation rules for every key found in the study material (S3).

    - `defining`: keys named in a concept title (unit/topic titles of the tree, which come from
      the contents) that resolve to exactly one chapter; `path` is the deepest such concept.
    - `dominant`: other keys whose body mentions (files mapped to a concept by `file_map`)
      concentrate in one chapter: >= 60% of mentions and at least twice the runner-up.
    - `ambiguous`: the rest, with candidate chapter paths ordered by mentions.

    Keys come only from `castudy.concepts.citations.citation_keys`, with `it_act="2025"` for
    P4 (the May 2027 edition). Deterministic order: sorted by key.
    """
    raise NotImplementedError("lane B")
