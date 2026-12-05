"""Passage-level BM25 for the tagger's lexical step (B3 contract 4, spike S4).

A passage is a window of two consecutive pages (step one) of a study-material file whose
`file_map` entry is a concept path. It knows its chapter and the deepest tree node that covers
its first page. A chapter's score is its best passage's score; the query is the set of tokens of
the item's question and answer. The inverted index scores only passages that share a term with
the query. BM25 is hand written (k1 1.2, b 0.75): no dependency.
"""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from castudy.concepts.models import ConceptTree, SourceFile, chapter_of

K1 = 1.2
B = 0.75
WINDOW = 2

_TOKEN = re.compile(r"[a-z][a-z0-9]+")
_STOP_WORDS = (
    "the of and to in a is for be by on or as an that which with are any it this from such at "
    "under shall has have was not if its been may his he other where per their there whether "
    "all can also than into these those who will would should said made being given i ii iii "
    "iv v vi b c d e f g h no rs lakh crore question answer marks following explain discuss "
    "state"
)
_STOP = frozenset(_STOP_WORDS.split())


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 2]


@dataclass(frozen=True)
class Passage:
    sha256: str
    page: int  # first page of the window, 1-based
    chapter: str  # chapter path
    node: str  # deepest concept path covering the first page (the file's path if none)


def file_passages(
    file: SourceFile, path: str, tree: ConceptTree | None
) -> list[tuple[Passage, Counter[str]]]:
    """The 2-page windows of one file, mapped to concept `path` (its chapter or deeper)."""
    chapter = chapter_of(path)
    if chapter is None or not file.pages:
        return []
    spans = sorted(
        (
            (len(node.path.split("/")), node.path, node.page_start, node.page_end)
            for node in (tree.nodes() if tree else ())
            if node.document_sha256 == file.sha256
            and node.path.startswith(path)
            and node.page_start is not None
            and node.page_end is not None
        ),
        reverse=True,
    )

    def node_at(page: int) -> str:
        for _, node_path, start, end in spans:
            if start <= page <= end:
                return node_path
        return path

    per_page = [Counter(tokens(text)) for text in file.pages]
    out = []
    for i in range(max(1, len(per_page) - WINDOW + 1)):
        tf: Counter[str] = Counter()
        for counts in per_page[i : i + WINDOW]:
            tf.update(counts)
        out.append((Passage(file.sha256, i + 1, chapter, node_at(i + 1)), tf))
    return out


class LexicalIndex:
    """BM25 over passages with an inverted index."""

    def __init__(self, entries: Sequence[tuple[Passage, Counter[str]]]) -> None:
        self.passages = [passage for passage, _ in entries]
        self._length = [sum(tf.values()) for _, tf in entries]
        self._avg = (sum(self._length) / len(self._length)) if self._length else 1.0
        postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for pid, (_, tf) in enumerate(entries):
            for term, count in tf.items():
                postings[term].append((pid, count))
        self._postings = dict(postings)
        n = len(entries)
        self._idf = {
            term: math.log(1 + (n - len(post) + 0.5) / (len(post) + 0.5))
            for term, post in self._postings.items()
        }

    def __len__(self) -> int:
        return len(self.passages)

    def rank(
        self, query: Iterable[str], skip: Callable[[Passage], bool] | None = None
    ) -> list[tuple[Passage, float]]:
        """Passages sharing a term with the query and their BM25 scores, best first (ties by
        chapter, node, file and page, so the order is deterministic)."""
        scores: dict[int, float] = defaultdict(float)
        for term in set(query):
            post = self._postings.get(term)
            if post is None:
                continue
            idf = self._idf[term]
            for pid, f in post:
                norm = K1 * (1 - B + B * self._length[pid] / self._avg)
                scores[pid] += idf * f * (K1 + 1) / (f + norm)
        hits = [(self.passages[pid], s) for pid, s in scores.items()]
        if skip is not None:
            hits = [hit for hit in hits if not skip(hit[0])]
        hits.sort(key=lambda h: (-h[1], h[0].chapter, h[0].node, h[0].sha256, h[0].page))
        return hits
