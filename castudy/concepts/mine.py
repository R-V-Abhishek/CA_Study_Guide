"""Citation dictionary miner (lane B): keys from concept titles and from study-material text."""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence

from castudy.concepts.citations import citation_keys
from castudy.concepts.models import (
    PATH_RE,
    CitationRule,
    ConceptTree,
    SourceFile,
    chapter_of,
    paper_of,
)

DOMINANT_SHARE = 0.6
DOMINANT_RATIO = 2
MAX_CANDIDATES = 5
# Statutes named without a section resolve only to the thin P6 tree (S7), never from P1-P5 text.
P6_STATUTES = ("ACT:CA2013", "ACT:FEMA", "ACT:SEBI", "ACT:IBC")
P6_STATUTE_PATH = "P6/C1"


def _keys(text: str, paper: int) -> set[str]:
    # P4 text is the May 2027 edition, written on the Income-tax Act, 2025.
    # 1961-Act keys never resolve (S3): the new edition mentions them only in transition text.
    return {
        k
        for k in citation_keys(text, paper=paper, it_act="2025")
        if not k.startswith(("ACT:", "IT1961:", "ITR1961:"))
    }


def _paper(chapters: Sequence[str]) -> int | None:
    papers = {paper_of(c) for c in chapters}
    return papers.pop() if len(papers) == 1 else None


def mine_rules(
    trees: Mapping[int, ConceptTree],
    files: Mapping[int, Sequence[SourceFile]],
    file_map: Mapping[str, str],
) -> list[CitationRule]:
    """Citation rules for every key found in the study material (S3).

    - `defining`: a key named in the titles of exactly one chapter's concepts; `path` is the
      single titled node naming it, else that chapter.
    - `dominant`: other keys whose body mentions (pages of files mapped to a concept path) hold
      >= 60% of the mentioning pages in one chapter and at least twice the runner-up.
    - `ambiguous`: the rest (including every key seen in more than one paper), with up to five
      candidate chapters.

    Keys are global: one rule per key. `ACT:*` keys are never mined from P1-P5; the P6 statutes
    become `defining` rules to `P6/C1` when the P6 tree has it.
    """
    titled: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for paper, tree in sorted(trees.items()):
        if paper > 5:
            continue
        for node in tree.nodes():
            chapter = chapter_of(node.path)
            if node.kind in ("chapter", "unit", "topic") and chapter:
                for key in _keys(node.title, paper):
                    titled[key][chapter].add(node.path)

    body: dict[str, Counter[str]] = defaultdict(Counter)
    for paper, paper_files in sorted(files.items()):
        if paper > 5:
            continue
        for file in paper_files:
            path = file_map.get(file.sha256)
            chapter = chapter_of(path) if path and PATH_RE.match(path) else None
            if chapter is None:
                continue
            for page in file.pages:
                for key in _keys(page, paper):
                    body[key][chapter] += 1

    rules: list[CitationRule] = []
    for key in sorted(titled.keys() | body.keys()):
        mentions = body[key] if key in body else Counter()
        total = sum(mentions.values())
        named = titled.get(key, {})
        if len(named) == 1:
            ((chapter, nodes),) = named.items()
            path = next(iter(nodes)) if len(nodes) == 1 else chapter
            rules.append(
                CitationRule(
                    key=key,
                    kind="defining",
                    paper=paper_of(chapter),
                    path=path,
                    mentions=total,
                )
            )
            continue
        if named:
            ranked = sorted(named, key=lambda c: (-mentions[c], c))
        else:
            ranked = sorted(mentions, key=lambda c: (-mentions[c], c))
            top = mentions[ranked[0]]
            second = mentions[ranked[1]] if len(ranked) > 1 else 0
            if (
                _paper(ranked) is not None
                and top >= DOMINANT_SHARE * total
                and top >= DOMINANT_RATIO * second
            ):
                rules.append(
                    CitationRule(
                        key=key,
                        kind="dominant",
                        paper=paper_of(ranked[0]),
                        path=ranked[0],
                        mentions=total,
                    )
                )
                continue
        rules.append(
            CitationRule(
                key=key,
                kind="ambiguous",
                paper=_paper(ranked),
                path=None,
                candidates=tuple(ranked[:MAX_CANDIDATES]),
                mentions=total,
            )
        )

    p6 = trees.get(6)
    if p6 is not None and P6_STATUTE_PATH in p6.by_path():
        rules.extend(
            CitationRule(key=key, kind="defining", paper=6, path=P6_STATUTE_PATH)
            for key in P6_STATUTES
        )
    return sorted(rules, key=lambda r: r.key)
