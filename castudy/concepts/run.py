"""`caf2 concepts` and `caf2 tag`: offline runs over the database (contracts 8, 9)."""

import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.concepts import golden, metrics, store
from castudy.concepts.metrics import Metrics
from castudy.concepts.mine import mine_rules
from castudy.concepts.models import (
    EDITION,
    CitationRule,
    ConceptNode,
    ConceptTree,
    SourceFile,
    TagItem,
    fingerprint,
)
from castudy.concepts.tagger import TAGGER_VERSION, Tagger
from castudy.concepts.tree import build_tree, map_files
from castudy.concepts.weightage import weightages
from castudy.db.models import CitationRule as CitationRuleRow
from castudy.db.models import Concept, Document, IngestRun

PAPERS = (1, 2, 3, 4, 5, 6)
Progress = Callable[[str], None]


def tree_files(files: Sequence[SourceFile]) -> dict[int, list[SourceFile]]:
    """Per paper: study material for P1-P5, the syllabus for P6 (S7)."""
    out: dict[int, list[SourceFile]] = defaultdict(list)
    for f in files:
        if f.paper is None:
            continue
        if (f.category == "study_material" and f.paper <= 5) or (
            f.category == "syllabus" and f.paper == 6
        ):
            out[f.paper].append(f)
    return dict(out)


def _start(session: Session, trigger: str) -> IngestRun:
    run = IngestRun(trigger=trigger[:64])
    session.add(run)
    session.commit()
    return run


def _finish(session: Session, run: IngestRun, report: dict[str, Any], ok: bool) -> None:
    run.status = "succeeded" if ok else "failed"
    run.report = report
    run.finished_at = datetime.now(UTC)
    session.commit()


# --------------------------------------------------------------------------- concepts


@dataclass
class ConceptsOutcome:
    run_id: int
    seconds: float = 0.0
    trees: dict[int, dict[str, object]] = field(default_factory=dict)
    unexplained_files: list[str] = field(default_factory=list)
    rules: dict[str, int] = field(default_factory=dict)
    weightage_problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def as_json(self) -> dict[str, object]:
        return {
            "seconds": round(self.seconds, 1),
            "trees": {str(k): v for k, v in self.trees.items()},
            "unexplained_files": self.unexplained_files,
            "rules": self.rules,
            "weightage_problems": self.weightage_problems,
            "warnings": self.warnings,
        }


def run_concepts(
    session: Session,
    *,
    trigger: str,
    papers: Sequence[int] = PAPERS,
    progress: Progress | None = None,
) -> ConceptsOutcome:
    started = time.perf_counter()
    run = _start(session, trigger)
    outcome = ConceptsOutcome(run_id=run.id)
    ok = False
    try:
        files = store.load_files(session, ["study_material", "syllabus", "section_weightage"])
        by_paper = tree_files(files)
        doc_ids = {f.sha256: f.document_id for f in files}
        for paper in papers:
            tree = build_tree(paper, by_paper.get(paper, []), edition=EDITION)
            stats = store.upsert_tree(session, tree, doc_ids)
            kinds: dict[str, int] = defaultdict(int)
            for node in tree.nodes():
                kinds[node.kind] += 1
            outcome.trees[paper] = {"nodes": dict(kinds), **stats.as_json()}
            outcome.warnings += [f"P{paper}: {w}" for w in tree.warnings]
            mapping = map_files(tree, by_paper.get(paper, []))
            outcome.unexplained_files += [
                f"P{paper} {f.part}: {f.title}"
                for f in by_paper.get(paper, [])
                if f.category == "study_material" and f.sha256 not in mapping
            ]
            session.commit()
            if progress:
                progress(f"P{paper}: {dict(kinds)}")
        # Rules and weightages always use the full stored trees.
        trees = load_trees(session)
        file_map = {sha: path for paper, t in trees.items() for sha, path in
                    map_files(t, by_paper.get(paper, [])).items()}  # fmt: skip
        rules = mine_rules(trees, by_paper, file_map)
        outcome.rules = store.save_rules(session, EDITION, rules).as_json()
        final = next((f for f in files if f.category == "section_weightage" and
                      f.title.strip().lower() == "final"), None)  # fmt: skip
        found, problems = weightages(trees, final)
        store.save_weightages(session, EDITION, found)
        outcome.weightage_problems = problems
        session.commit()
        ok = True
    except BaseException:
        session.rollback()
        raise
    finally:
        outcome.seconds = time.perf_counter() - started
        _finish(session, run, outcome.as_json(), ok)
    return outcome


def load_trees(session: Session, edition: str = EDITION) -> dict[int, ConceptTree]:
    """Rebuild the stored trees (what tags point at) as contract objects."""
    rows = store.load_tree_rows(session, edition)
    shas = dict(session.execute(select(Document.id, Document.sha256)).all())
    children: dict[int | None, list[Concept]] = defaultdict(list)
    for row in rows:
        if 0 < row.ordinal < 100000:  # vanished-but-kept rows are parked at 100000 + id
            children[row.parent_id].append(row)

    def node(row: Concept) -> ConceptNode:
        kids = sorted(children.get(row.id, []), key=lambda r: r.ordinal)
        return ConceptNode(
            paper=row.paper,
            kind=row.kind,  # type: ignore[arg-type]
            path=row.path,
            title=row.title,
            ordinal=row.ordinal,
            source=row.source,  # type: ignore[arg-type]
            document_sha256=shas.get(row.document_id) if row.document_id else None,
            page_start=row.page_start,
            page_end=row.page_end,
            children=tuple(node(k) for k in kids),
        )

    return {
        root.paper: ConceptTree(edition=edition, paper=root.paper, root=node(root))
        for root in children.get(None, [])
        if root.kind == "paper" and root.ordinal < 100000
    }


def load_rules(session: Session, edition: str = EDITION) -> list[CitationRule]:
    paths = dict(session.execute(select(Concept.id, Concept.path)).all())
    return [
        CitationRule(
            key=row.pattern,
            kind=row.kind,  # type: ignore[arg-type]
            paper=row.paper,
            path=paths[row.concept_id] if row.concept_id else None,
            candidates=tuple(row.candidates),
            mentions=row.mentions,
        )
        for row in session.scalars(
            select(CitationRuleRow)
            .where(CitationRuleRow.edition == edition)
            .order_by(CitationRuleRow.pattern)
        )
    ]


# --------------------------------------------------------------------------- tag


@dataclass
class TagOutcome:
    run_id: int
    seconds: float = 0.0
    items: int = 0
    tags: dict[str, object] = field(default_factory=dict)
    metrics: dict[str, object] = field(default_factory=dict)
    previous: dict[str, object] | None = None
    extra: dict[str, object] = field(default_factory=dict)  # outdated flags, links (integration)
    scored: Metrics | None = None

    def as_json(self) -> dict[str, object]:
        return {
            "seconds": round(self.seconds, 1),
            "items": self.items,
            "tags": self.tags,
            "metrics": self.metrics,
            "previous_overall": self.previous,
            **self.extra,
        }


def item_signatures(items: Sequence[TagItem], tagger: Tagger) -> dict[int, str]:
    by_id = {item.item_id: item for item in items}
    prints = {paper: tagger.fingerprint(paper) for paper in {item.paper for item in items}}
    signatures = {}
    for item in items:
        parent = by_id.get(item.parent_item_id) if item.parent_item_id else None
        signatures[item.item_id] = fingerprint(
            prints[item.paper], item.text_sha(), parent.text_sha() if parent else None
        )
    return signatures


def _previous_overall(session: Session, before: int) -> dict[str, object] | None:
    for report in session.scalars(
        select(IngestRun.report)
        .where(
            IngestRun.trigger.like("caf2 tag%"),
            IngestRun.status == "succeeded",
            IngestRun.id < before,
        )
        .order_by(IngestRun.id.desc())
        .limit(1)
    ):
        overall = (report.get("metrics") or {}).get("overall")
        return overall if isinstance(overall, dict) else None
    return None


def run_tag(
    session: Session,
    *,
    trigger: str,
    families: Sequence[str] | None = None,
    force: bool = False,
    progress: Progress | None = None,
    after_tags: Callable[[Session, Mapping[int, ConceptTree], Sequence[TagItem]], dict[str, object]]
    | None = None,
) -> TagOutcome:
    """Tag every published item (or those of `families`), then score against golden labels.

    `after_tags` runs in the same transaction once tags are saved (outdated labels and
    update links, added at integration)."""
    started = time.perf_counter()
    run = _start(session, trigger)
    outcome = TagOutcome(run_id=run.id)
    ok = False
    try:
        trees = load_trees(session)
        if not trees:
            raise RuntimeError("no concept tree stored: run `caf2 concepts` first")
        rules = load_rules(session)
        files = store.load_files(session, ["study_material", "syllabus"])
        by_paper = tree_files(files)
        file_map = {sha: path for paper, t in trees.items() for sha, path in
                    map_files(t, by_paper.get(paper, [])).items()}  # fmt: skip
        tagger = Tagger(trees, rules, by_paper, file_map)
        if progress:
            progress(f"index built in {time.perf_counter() - started:.0f}s")
        all_items = store.load_items(session)
        items = [i for i in all_items if not families or i.category in families]
        # Parents travel with their children so inheritance sees them.
        wanted = {i.item_id for i in items} | {i.parent_item_id for i in items if i.parent_item_id}
        items = [i for i in all_items if i.item_id in wanted]
        results = tagger.tag_all(items)
        signatures = item_signatures(items, tagger)
        stats = store.save_tags(
            session, EDITION, items, results, signatures, TAGGER_VERSION, force=force
        )
        outcome.items = len(items)
        outcome.tags = stats.as_json()
        added, removed = store.save_citations(session, items)
        outcome.tags["citations"] = {"added": added, "removed": removed}
        if after_tags:
            outcome.extra = after_tags(session, trees, all_items)
        session.flush()
        labels = golden.load_labels()
        stored = store.load_tags(session, all_items)
        present = {(i.document_sha256, i.number) for i in all_items}
        scored = metrics.compute(labels, stored, present, stats.leftover)
        outcome.metrics = scored.as_json()
        outcome.scored = scored
        outcome.previous = _previous_overall(session, run.id)
        session.commit()
        ok = True
    except BaseException:
        session.rollback()
        raise
    finally:
        outcome.seconds = time.perf_counter() - started
        _finish(session, run, outcome.as_json(), ok)
    return outcome


def run_citations(session: Session) -> tuple[int, int]:
    """Fill `item_citation` for every published item without re-tagging (no version bump)."""
    added, removed = store.save_citations(session, store.load_items(session))
    session.commit()
    return added, removed
