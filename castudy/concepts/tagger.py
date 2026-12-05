"""Tagging cascade (lane C, contract 4): source, citation, lexical, else leftover.

Pure: built once per run from the trees, rules and study-material pages; no database.

Rules as built (S3, S4, D2, D5):

* source: the item's file maps to a concept path in `file_map`; a practice-question item
  (`part` starts with "practice") resolves `meta["group"]` through its citation key and a
  `defining` rule, else a unique normalised title match against the paper's unit/chapter titles.
* citation: keys of question + answer (`item_act` picks the Income-tax Act). `defining` rules
  weigh 2 and `dominant` rules 1 per chapter; a chapter wins with >= 2x the runner-up and the
  tag path is the deepest rule path all its votes share. Losing chapters and `ambiguous`
  candidates only support the lexical step.
* lexical: BM25 over 2-page passages (P6 and paperless items search P1-P5); a chapter scores as
  its best passage. The top chapter is accepted when its relative margin over the runner-up
  `(s1 - s2) / s1 >= margin`, or it is a citation vote/candidate, or the RTP printed topic
  (`meta["topic"]`) matches its title (topic alone never tags). Items searched on the union
  index (P6, paperless) never take a lexical tag: they stay leftover with the best guess in the
  reason (golden lexical precision on P6/IBS items was 0.63; owner decision 2026-12-05).
  D2: below the chapter the tagger descends one level at a time (unit, then topic) only while
  the best group's margin over the second group inside the current node also passes `margin`.
* leftover: a reason such as `lexical margin 0.04 < 0.10: P1/M1/C3 vs P1/M1/C5`.
* case scenarios (D5): children are tagged from their own text; the case is tagged with the
  union of its children's chapters (primary: the most frequent, ties by path) plus its own
  cascade result; a child without a tag of its own carries the case's tags as non-primary
  tags and stays on the leftover queue.
* P6 statute rules (`ACT:*` keys with a `paper=6` rule) add a non-primary tag to P6 items.
"""

import hashlib
import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from castudy.concepts.citations import citation_keys, item_act
from castudy.concepts.lexical import LexicalIndex, Passage, file_passages, tokens
from castudy.concepts.models import (
    PATH_RE,
    CitationRule,
    ConceptNode,
    ConceptTree,
    SourceFile,
    Tag,
    TagItem,
    TagResult,
    chapter_of,
    fingerprint,
    normalise_title,
    paper_of,
)

TAGGER_VERSION = "4"
# S4 margin. Integration (U4/U5, owner 2026-12-05): no margin reaches 0.95 on the golden labels;
# 0.10 is kept for P1-P5 items and P6 items never tag lexically (see `_cascade`).
DEFAULT_MARGIN = 0.10

_WEIGHT = {"defining": 2, "dominant": 1}
_STANDARD = re.compile(r"INDIAN ACCOUNTING STANDARD\s*(\d+)", re.I)
_NUMBERING = re.compile(r"^(?:chapter|unit|part|module|topic)\s*\d+\s*")
_CASE_HEADER = re.compile(r"ABOUT CASE STUDY(.*?)(?:Company Background|\Z)", re.S)
_HEADER_CHARS = 900
_MIN_TOPIC = 10  # shortest title a printed topic may match by containment


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", normalise_title(text).lower()).strip()


def _title_norm(title: str) -> str:
    return _NUMBERING.sub("", _norm(title)).strip()


def _common_prefix(paths: Sequence[str]) -> str:
    split = [p.split("/") for p in paths]
    out = []
    for parts in zip(*split, strict=False):
        if len(set(parts)) != 1:
            break
        out.append(parts[0])
    return "/".join(out)


@dataclass
class _Votes:
    weight: Counter[str] = field(default_factory=Counter)  # chapter -> weight
    paths: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    keys: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    support: set[str] = field(default_factory=set)  # ambiguous candidate chapters
    statute: list[tuple[str, str]] = field(default_factory=list)  # (key, P6 path)

    def ranked(self) -> list[tuple[str, int]]:
        return sorted(self.weight.items(), key=lambda kv: (-kv[1], kv[0]))

    def chapters(self) -> set[str]:
        return set(self.weight) | self.support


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
        self.trees = dict(trees)
        self.margin = margin
        self.file_map = dict(file_map)
        self.rules = tuple(
            sorted(rules, key=lambda r: (r.key, r.kind, r.paper or 0, r.path or "", r.candidates))
        )
        self._nodes: dict[str, ConceptNode] = {}
        for tree in self.trees.values():
            self._nodes.update(tree.by_path())
        self._by_key: dict[str, list[CitationRule]] = defaultdict(list)
        for rule in self.rules:
            self._by_key[rule.key].append(rule)

        entries: dict[int, list[tuple[Passage, Any]]] = defaultdict(list)
        self._indexed: dict[int, list[tuple[str, str, str]]] = defaultdict(list)
        for paper in sorted(files):
            for file in sorted(files[paper], key=lambda f: (f.sha256, f.document_id)):
                path = self.file_map.get(file.sha256)
                if file.category != "study_material" or path is None or not PATH_RE.match(path):
                    continue
                text_hash = hashlib.sha256("\x00".join(file.pages).encode()).hexdigest()
                self._indexed[paper_of(path)].append((file.sha256, path, text_hash))
                entries[paper_of(path)].extend(
                    file_passages(file, path, self.trees.get(paper_of(path)))
                )
        self._index = {paper: LexicalIndex(entries[paper]) for paper in range(1, 6)}
        self._union = LexicalIndex([e for paper in range(1, 6) for e in entries[paper]])
        self._unit_titles = {
            paper: [
                (node, _title_norm(node.title))
                for kind in ("unit", "chapter")
                for node in tree.nodes()
                if node.kind == kind
            ]
            for paper, tree in self.trees.items()
        }

    # ------------------------------------------------------------------ fingerprint

    def fingerprint(self, paper: int | None) -> str:
        """Everything a tag of an item of this paper depends on besides the item: the trees,
        rules and index text it uses, TAGGER_VERSION and the margin. P6 (and None) cover
        P1-P6. Unchanged inputs give the same value."""
        papers = [paper] if paper is not None and 1 <= paper <= 5 else [1, 2, 3, 4, 5, 6]
        rules = [
            r.model_dump(mode="json")
            for r in self.rules
            if len(papers) > 1 or r.paper in (None, paper)
        ]
        mapped = sorted(
            (sha, path)
            for sha, path in self.file_map.items()
            if not PATH_RE.match(path) or paper_of(path) in papers  # "practice: M1" etc. too
        )
        return fingerprint(
            TAGGER_VERSION,
            self.margin,
            [(p, self.trees[p].fingerprint() if p in self.trees else None) for p in papers],
            rules,
            mapped,
            [sorted(self._indexed[p]) for p in papers],
        )

    # ------------------------------------------------------------------ cascade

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
        own = {item.item_id: self._cascade(item) for item in items}
        kinds = {item.item_id: item.kind for item in items}
        papers = {item.item_id: item.paper for item in items}
        children: dict[int, list[TagItem]] = defaultdict(list)
        for item in items:
            if (
                item.parent_item_id is not None
                and kinds.get(item.parent_item_id) == "case_scenario"
            ):
                children[item.parent_item_id].append(item)
        final = dict(own)
        for case_id, kids in children.items():
            case_result = self._case(
                own[case_id],
                [own[k.item_id] for k in kids],
                union_primary=papers[case_id] != 6,
            )
            final[case_id] = case_result
            for kid in kids:
                if own[kid.item_id].primary() is None and case_result.tags:
                    # D5: the child carries its case's tags, but never as its primary: in
                    # B3 integration inherited primaries were right on 8 of 44 golden labels.
                    final[kid.item_id] = TagResult(
                        item_id=kid.item_id,
                        tags=tuple(
                            tag.model_copy(
                                update={"primary": False, "evidence": {"inherited_from": case_id}}
                            )
                            for tag in case_result.tags
                        ),
                        leftover=f"{own[kid.item_id].leftover}; carries case {case_id}'s tags",
                        notes=(f"inherited from case {case_id}",),
                    )
        return [final[item.item_id] for item in items]

    def _case(
        self, own: TagResult, kid_results: Sequence[TagResult], *, union_primary: bool = True
    ) -> TagResult:
        """D5 union of the children's chapters. P6 cases (`union_primary=False`) keep the union
        as non-primary tags: their winner is usually one child of many (audit: 6 of 17 right),
        so only the case's own citation tag can be primary, else the case stays leftover."""
        counts: Counter[str] = Counter()
        first: dict[str, Tag] = {}
        for result in kid_results:
            primary = result.primary()
            chapter = chapter_of(primary.path) if primary else None
            if primary and chapter:
                counts[chapter] += 1
                first.setdefault(chapter, primary)
        if not counts:
            return own
        winner = min(counts, key=lambda c: (-counts[c], c))
        tags = [
            Tag(
                path=chapter,
                method=first[chapter].method,
                score=counts[chapter] / len(kid_results),
                primary=union_primary and chapter == winner,
                evidence={"children": counts[chapter], "of": len(kid_results)},
            )
            for chapter in sorted(counts, key=lambda c: (c != winner, c))
        ]
        if not union_primary:
            own_paths = {t.path for t in own.tags}
            tags = [*own.tags, *(t for t in tags if t.path not in own_paths)]
            leftover = "" if own.primary() else f"P6 case: {own.leftover}; children's chapters"
            return TagResult(own.item_id, tuple(tags), leftover=leftover, notes=own.notes)
        seen = {t.path for t in tags}
        for tag in own.tags:
            if tag.path not in seen and chapter_of(tag.path) not in seen:
                tags.append(tag.model_copy(update={"primary": False}))
                seen.add(tag.path)
        return TagResult(own.item_id, tuple(tags), notes=own.notes)

    def _cascade(self, item: TagItem) -> TagResult:
        text = f"{item.question_text}\n{item.answer_text}"
        source = self._source(item)
        if source is not None:
            return TagResult(item.item_id, (source,))

        paper = item.paper
        act = item_act(item.attempt, item.edition, text)
        key_text = text
        header = _CASE_HEADER.search(item.question_text) if paper == 6 else None
        if header and item.kind == "case_scenario":
            key_text = header.group(0)[:_HEADER_CHARS]
        keys = sorted(citation_keys(key_text, paper=paper, it_act=act))
        votes = self._votes(keys, paper)

        tags: list[Tag] = []
        reason = ""
        cited = self._resolve(votes)
        if cited is not None:
            tags.append(cited)
        else:
            lexical, reason = self._lexical(item, text, votes)
            if lexical is not None and paper is not None and 1 <= paper <= 5:
                tags.append(lexical)
            elif lexical is not None:  # U6 fallback: the P1-P5 union index cannot see P6 chapters
                reason = (
                    f"P6 item: lexical never tags alone; best {lexical.path} "
                    f"margin {lexical.score:.2f}"
                )
        if not tags:
            return TagResult(item.item_id, leftover=reason)

        primary = tags[0]
        if header and item.kind == "case_scenario":  # the header's subjects belong to the case
            for chapter, weight in votes.ranked():
                if chapter_of(primary.path) != chapter:
                    tags.append(
                        Tag(
                            path=chapter,
                            method="citation",
                            score=float(weight),
                            evidence={"header_keys": votes.keys[chapter]},
                        )
                    )
        seen = {t.path for t in tags}
        for key, path in sorted(set(votes.statute)):
            if path not in seen:
                tags.append(
                    Tag(path=path, method="citation", evidence={"keys": [key], "statute": True})
                )
                seen.add(path)
        return TagResult(item.item_id, tuple(tags))

    # ------------------------------------------------------------------ 1. source

    def _source(self, item: TagItem) -> Tag | None:
        path = self.file_map.get(item.document_sha256)
        if path is not None and PATH_RE.match(path) and chapter_of(path):
            return Tag(
                path=path,
                method="source",
                score=1.0,
                primary=True,
                evidence={"document_sha256": item.document_sha256},
            )
        group = item.meta.get("group")
        if not group or not (item.part or "").startswith("practice") or item.paper is None:
            return None
        return self._practice(item, str(group))

    def _practice(self, item: TagItem, group: str) -> Tag | None:
        assert item.paper is not None
        text = _STANDARD.sub(r"Ind AS \1", group)
        keys = sorted(citation_keys(text, paper=item.paper, it_act=item_act(None, item.edition)))
        votes = self._votes(keys, item.paper, kinds=("defining",))
        cited = self._resolve(votes)
        if cited is not None:
            return Tag(
                path=cited.path,
                method="source",
                score=1.0,
                primary=True,
                evidence={"group": group, "keys": cited.evidence["keys"]},
            )
        full = _norm(group)
        tail = _norm(group.split(":", 1)[1]) if ":" in group else full
        for kind in ("unit", "chapter"):
            hits = [
                node
                for node, title in self._unit_titles.get(item.paper, ())
                if node.kind == kind
                and title
                and (
                    title in (full, tail)
                    or (len(tail) >= _MIN_TOPIC and tail in title)
                    or (len(title) >= _MIN_TOPIC and title in full)
                )
            ]
            if len(hits) == 1:
                return Tag(
                    path=hits[0].path,
                    method="source",
                    score=1.0,
                    primary=True,
                    evidence={"group": group, "title": hits[0].title},
                )
            if hits:
                return None  # ambiguous at the finest level that matches
        return None

    # ------------------------------------------------------------------ 2. citation

    def _applicable(self, rule: CitationRule, paper: int | None) -> bool:
        if paper is None or paper == 6:
            return True
        return rule.paper in (None, paper)

    def _votes(
        self,
        keys: Sequence[str],
        paper: int | None,
        kinds: Sequence[str] = ("defining", "dominant"),
    ) -> _Votes:
        votes = _Votes()
        for key in keys:
            for rule in self._by_key.get(key, ()):
                if not self._applicable(rule, paper):
                    continue
                if rule.kind == "ambiguous":
                    votes.support.update(
                        c for p in rule.candidates if (c := chapter_of(p)) is not None
                    )
                    continue
                if rule.kind not in kinds or rule.path is None or rule.path not in self._nodes:
                    continue
                if paper == 6 and rule.paper == 6:
                    votes.statute.append((key, rule.path))
                    continue
                chapter = chapter_of(rule.path)
                if chapter is None:
                    continue
                votes.weight[chapter] += _WEIGHT[rule.kind]
                votes.paths[chapter].append(rule.path)
                votes.keys[chapter].append(key)
        return votes

    def _resolve(self, votes: _Votes) -> Tag | None:
        ranked = votes.ranked()
        if not ranked:
            return None
        chapter, top = ranked[0]
        runner = ranked[1][1] if len(ranked) > 1 else 0
        if top < 2 * runner:
            return None
        path = _common_prefix(votes.paths[chapter])
        if chapter_of(path) != chapter:
            path = chapter
        return Tag(
            path=path,
            method="citation",
            score=top / sum(w for _, w in ranked),
            primary=True,
            evidence={
                "keys": sorted(set(votes.keys[chapter])),
                "votes": dict(ranked),
                "ambiguous_candidates": sorted(votes.support),
            },
        )

    # ------------------------------------------------------------------ 3. lexical

    def _rank(
        self, item: TagItem, query: set[str], index: LexicalIndex
    ) -> list[tuple[Passage, float]]:
        """Passage hits for an item (a seam for development-time exclusions)."""
        return index.rank(query)

    def _lexical(self, item: TagItem, text: str, votes: _Votes) -> tuple[Tag | None, str]:
        paper = item.paper
        index = self._index[paper] if paper is not None and 1 <= paper <= 5 else self._union
        if not len(index):
            return None, "no lexical index for the paper"
        hits = self._rank(item, set(tokens(text)), index)
        if not hits:
            return None, "no lexical match"
        best: dict[str, float] = {}
        for passage, score in hits:
            best.setdefault(passage.chapter, score)  # hits are best first
        ranked = sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))
        top, s1 = ranked[0]
        s2 = ranked[1][1] if len(ranked) > 1 else 0.0
        margin = (s1 - s2) / s1
        candidates = votes.chapters()
        topic = item.meta.get("topic")
        topic_hit = self._topic_matches(str(topic), top) if topic else False
        if margin >= self.margin:
            by = "margin"
        elif top in candidates:
            by = "citation"
        elif topic_hit:
            by = "topic"
        else:
            runner = ranked[1][0] if len(ranked) > 1 else "-"
            return None, f"lexical margin {margin:.2f} < {self.margin:.2f}: {top} vs {runner}"
        node_scores: dict[str, float] = {}
        for passage, score in hits:
            if passage.chapter == top:
                node_scores.setdefault(passage.node, score)
        path, levels = self._descend(top, node_scores)
        evidence: dict[str, Any] = {
            "accepted_by": by,
            "margin": round(margin, 4),
            "top": [[p, round(s, 3)] for p, s in ranked[:3]],
            "citation_chapters": sorted(candidates),
            "topic_support": topic_hit,
        }
        if levels:
            evidence["levels"] = levels
        return (
            Tag(
                path=path, method="lexical", score=round(margin, 4), primary=True, evidence=evidence
            ),
            "",
        )

    def _topic_matches(self, topic: str, chapter: str) -> bool:
        """The RTP printed topic equals/contains-or-is-contained-in the chapter's title, or
        equals the title of a unit/topic inside it. Support only, never a tag alone."""
        wanted = _title_norm(topic)
        if not wanted:
            return False
        node = self._nodes.get(chapter)
        if node is None:
            return False
        title = _title_norm(node.title)
        if wanted == title or (
            min(len(wanted), len(title)) >= _MIN_TOPIC and (wanted in title or title in wanted)
        ):
            return True
        return any(_title_norm(n.title) == wanted for n in node.walk() if n is not node)

    def _descend(self, chapter: str, node_scores: Mapping[str, float]) -> tuple[str, list[Any]]:
        """D2: go below the chapter one level at a time while the best group beats the
        second by `margin` (second = 0 when only one group has hits)."""
        current = chapter
        levels: list[Any] = []
        scores = dict(node_scores)
        while True:
            depth = len(current.split("/")) + 1
            groups: dict[str, float] = {}
            for node, score in scores.items():
                if node == current:
                    key = current
                elif node.startswith(current + "/"):
                    key = "/".join(node.split("/")[:depth])
                else:
                    continue
                groups[key] = max(groups.get(key, 0.0), score)
            ranked = sorted(groups.items(), key=lambda kv: (-kv[1], kv[0]))
            if not ranked or ranked[0][0] == current:
                return current, levels
            s1 = ranked[0][1]
            s2 = ranked[1][1] if len(ranked) > 1 else 0.0
            level_margin = (s1 - s2) / s1
            if level_margin < self.margin:
                return current, levels
            current = ranked[0][0]
            levels.append([current, round(level_margin, 4)])
            scores = {
                n: s for n, s in scores.items() if n == current or n.startswith(current + "/")
            }
