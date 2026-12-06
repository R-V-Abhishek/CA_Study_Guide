"""Database boundary for B3: load inputs, upsert trees/rules/tags (contracts 1, 7, 9).

Concepts upsert on (edition, path) so ids survive rebuilds. A concept that vanished from a
rebuilt tree is deleted only when nothing points at it (tags, rules, links, study rows);
otherwise it is kept and reported. `manual` tags are never touched.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, insert, select, text, tuple_, update
from sqlalchemy.orm import Session

from castudy.concepts.citations import citation_keys, item_act
from castudy.concepts.models import (
    CitationRule,
    ConceptNode,
    ConceptTree,
    SourceFile,
    Tag,
    TagItem,
    TagResult,
    Weightage,
)
from castudy.db.models import CitationRule as CitationRuleRow
from castudy.db.models import (
    Concept,
    Corrigendum,
    Document,
    DocumentPage,
    Item,
    ItemCitation,
    ItemConcept,
    SourceItem,
)

# --------------------------------------------------------------------------- inputs


def load_files(session: Session, categories: Sequence[str]) -> list[SourceFile]:
    rows = session.execute(
        select(Document, SourceItem)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .where(SourceItem.category.in_(categories))
        .order_by(SourceItem.paper, Document.id)
    ).all()
    ids = [doc.id for doc, _ in rows]
    pages: dict[int, list[str]] = defaultdict(list)
    for document_id, page_no, page_text in session.execute(
        select(DocumentPage.document_id, DocumentPage.page_no, DocumentPage.text)
        .where(DocumentPage.document_id.in_(ids))
        .order_by(DocumentPage.document_id, DocumentPage.page_no)
    ):
        found = pages[document_id]
        found.extend([""] * (page_no - 1 - len(found)))  # keep page_no - 1 == index
        found.append(page_text)
    return [
        SourceFile(
            document_id=doc.id,
            sha256=doc.sha256,
            category=src.category,
            paper=src.paper,
            part=src.part,
            title=src.title,
            edition=src.edition,
            attempt=src.attempt,
            role=src.role,
            extract_status=doc.extract_status,
            pages=tuple(pages[doc.id]),
        )
        for doc, src in rows
    ]


def load_items(session: Session) -> list[TagItem]:
    """Every published item with its manifest facts and number chain."""
    rows = session.execute(
        select(Item, Document.sha256, SourceItem)
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .where(Item.status == "published")
        .order_by(Item.id)
    ).all()
    numbers = dict(session.execute(select(Item.id, Item.number)).all())
    parents = dict(session.execute(select(Item.id, Item.parent_item_id)).all())

    def chain(item_id: int) -> str:
        parts = []
        current: int | None = item_id
        while current is not None:
            parts.append(numbers[current])
            current = parents[current]
        return "/".join(reversed(parts))

    return [
        TagItem(
            item_id=item.id,
            document_sha256=sha,
            number=chain(item.id),
            parent_item_id=item.parent_item_id,
            paper=src.paper,
            category=src.category,
            kind=item.kind,
            attempt=src.attempt,
            edition=src.edition,
            part=(item.blocks or {}).get("part") or src.part,
            meta=(item.blocks or {}).get("meta") or {},
            question_text=item.question_text,
            answer_text=item.answer_text or "",
        )
        for item, sha, src in rows
    ]


# --------------------------------------------------------------------------- trees


@dataclass
class TreeStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: list[str] = field(default_factory=list)
    kept_vanished: list[str] = field(default_factory=list)  # vanished but still referenced

    def as_json(self) -> dict[str, object]:
        return {
            "inserted": self.inserted,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "deleted": self.deleted,
            "kept_vanished": self.kept_vanished,
        }


_REFERENCES = (
    "SELECT 1 FROM castudy.item_concept WHERE concept_id = :id",
    "SELECT 1 FROM castudy.citation_rule WHERE concept_id = :id",
    "SELECT 1 FROM castudy.corrigendum WHERE concept_id = :id",
    "SELECT 1 FROM castudy.plan_entry WHERE concept_id = :id",
    "SELECT 1 FROM castudy.study_log WHERE concept_id = :id OR cascade_root_id = :id",
    "SELECT 1 FROM castudy.note WHERE concept_id = :id",
    "SELECT 1 FROM castudy.concept WHERE parent_id = :id",
)


def _referenced(session: Session, concept_id: int) -> bool:
    return any(
        session.execute(text(sql + " LIMIT 1"), {"id": concept_id}).first() is not None
        for sql in _REFERENCES
    )


def upsert_tree(session: Session, tree: ConceptTree, document_ids: Mapping[str, int]) -> TreeStats:
    """Write one paper's tree. Caller commits."""
    stats = TreeStats()
    existing = {
        row.path: row
        for row in session.scalars(
            select(Concept).where(Concept.edition == tree.edition, Concept.paper == tree.paper)
        )
    }
    wanted: list[tuple[ConceptNode, str | None]] = []

    def visit(node: ConceptNode, parent: str | None) -> None:
        wanted.append((node, parent))
        for child in node.children:
            visit(child, node.path)

    visit(tree.root, None)
    wanted_paths = {node.path for node, _ in wanted}

    # Free (parent, ordinal) slots first, so reordering never trips the unique constraint.
    original = {path: row.ordinal for path, row in existing.items()}
    for row in existing.values():
        row.ordinal = -row.id
    session.flush()

    ids: dict[str, int] = {}
    now = datetime.now(UTC)
    for node, parent in wanted:
        # Paper roots share parent NULL: their ordinal is the paper number (unique per edition).
        ordinal = node.paper if node.kind == "paper" else node.ordinal
        values: dict[str, Any] = {
            "parent_id": ids[parent] if parent else None,
            "depth": node.path.count("/"),
            "paper": node.paper,
            "title": node.title,
            "kind": node.kind,
            "source": node.source,
            "document_id": document_ids.get(node.document_sha256) if node.document_sha256 else None,
            "page_start": node.page_start,
            "page_end": node.page_end,
        }
        found = existing.get(node.path)
        if found is None:
            row = Concept(edition=tree.edition, path=node.path, ordinal=ordinal, **values)
            session.add(row)
            session.flush()
            stats.inserted += 1
        else:
            row = found
            changed = original[node.path] != ordinal or any(
                getattr(row, key) != value for key, value in values.items()
            )
            for key, value in values.items():
                setattr(row, key, value)
            row.ordinal = ordinal
            if changed:
                row.updated_at = now
                stats.updated += 1
            else:
                stats.unchanged += 1
        ids[node.path] = row.id
    session.flush()

    # Vanished concepts, deepest first.
    for path in sorted(set(existing) - wanted_paths, key=lambda p: -p.count("/")):
        row = existing[path]
        if _referenced(session, row.id):
            stats.kept_vanished.append(path)
            row.ordinal = 100000 + row.id  # out of the way of live siblings
        else:
            session.delete(row)
            session.flush()
            stats.deleted.append(path)
    session.flush()
    return stats


def concept_ids(session: Session, edition: str) -> dict[str, int]:
    rows = session.execute(select(Concept.path, Concept.id).where(Concept.edition == edition))
    return {path: concept_id for path, concept_id in rows}


def load_tree_rows(session: Session, edition: str) -> list[Concept]:
    return list(
        session.scalars(select(Concept).where(Concept.edition == edition).order_by(Concept.path))
    )


def save_weightages(session: Session, edition: str, weightages: Iterable[Weightage]) -> int:
    ids = concept_ids(session, edition)
    count = 0
    for w in weightages:
        session.execute(
            update(Concept)
            .where(Concept.id == ids[w.path])
            .values(
                weightage_section=w.section,
                weightage_low=Decimal(str(w.low)),
                weightage_high=Decimal(str(w.high)),
                weightage=Decimal(f"{w.share:.2f}"),
            )
        )
        count += 1
    return count


# --------------------------------------------------------------------------- rules


@dataclass
class RuleStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0

    def as_json(self) -> dict[str, int]:
        return self.__dict__.copy()


def save_rules(session: Session, edition: str, rules: Sequence[CitationRule]) -> RuleStats:
    ids = concept_ids(session, edition)
    stats = RuleStats()
    existing = {
        row.pattern: row
        for row in session.scalars(
            select(CitationRuleRow).where(CitationRuleRow.edition == edition)
        )
    }
    for rule in rules:
        values: dict[str, Any] = {
            "concept_id": ids[rule.path] if rule.path else None,
            "kind": rule.kind,
            "paper": rule.paper,
            "candidates": list(rule.candidates),
            "mentions": rule.mentions,
        }
        row = existing.pop(rule.key, None)
        if row is None:
            session.add(CitationRuleRow(edition=edition, pattern=rule.key, **values))
            stats.inserted += 1
        elif any(getattr(row, k) != v for k, v in values.items()):
            for k, v in values.items():
                setattr(row, k, v)
            stats.updated += 1
        else:
            stats.unchanged += 1
    for row in existing.values():
        session.delete(row)
        stats.deleted += 1
    session.flush()
    return stats


# --------------------------------------------------------------------------- tags


@dataclass
class TagStats:
    changed: int = 0
    unchanged: int = 0
    tagged: int = 0
    leftover: Counter[str] = field(default_factory=Counter)  # family -> count
    methods: Counter[str] = field(default_factory=Counter)  # method of the primary tag
    family_methods: Counter[str] = field(default_factory=Counter)

    def as_json(self) -> dict[str, object]:
        return {
            "changed": self.changed,
            "unchanged": self.unchanged,
            "tagged": self.tagged,
            "leftover": dict(sorted(self.leftover.items())),
            "methods": dict(sorted(self.methods.items())),
            "family_methods": dict(sorted(self.family_methods.items())),
        }


def _tag_rows(result: TagResult, ids: Mapping[str, int]) -> dict[int, Tag]:
    rows: dict[int, Tag] = {}
    for tag in result.tags:
        concept_id = ids[tag.path]
        if concept_id not in rows or (tag.primary and not rows[concept_id].primary):
            rows[concept_id] = tag
    return rows


def save_tags(
    session: Session,
    edition: str,
    items: Sequence[TagItem],
    results: Sequence[TagResult],
    signatures: Mapping[int, str],
    tagger_version: str,
    *,
    force: bool = False,
) -> TagStats:
    """Replace each item's automatic tags when its signature changed (or with `force`).

    Unchanged signatures are skipped, so a rerun changes 0 rows. Manual tags stay; when an
    item has a manual primary, automatic tags are written as non-primary.
    """
    ids = concept_ids(session, edition)
    family = {item.item_id: item.category for item in items}
    stored = dict(session.execute(select(Item.id, Item.tag_signature)).all())
    manual: dict[int, list[ItemConcept]] = defaultdict(list)
    for row in session.scalars(select(ItemConcept).where(ItemConcept.method == "manual")):
        manual[row.item_id].append(row)
    stats = TagStats()
    for result in results:
        item_id = result.item_id
        fam = family[item_id]
        has_manual_primary = any(row.is_primary for row in manual[item_id])
        primary = result.primary()
        method = "manual" if has_manual_primary else (primary.method if primary else None)
        if method is None and not manual[item_id]:
            stats.leftover[fam] += 1
        else:
            stats.tagged += 1
            stats.methods[method or "manual"] += 1
            stats.family_methods[f"{fam}/{method or 'manual'}"] += 1
        if not force and stored.get(item_id) == signatures[item_id]:
            stats.unchanged += 1
            continue
        stats.changed += 1
        session.execute(
            delete(ItemConcept).where(
                ItemConcept.item_id == item_id, ItemConcept.method != "manual"
            )
        )
        manual_ids = {row.concept_id for row in manual[item_id]}
        for concept_id, tag in _tag_rows(result, ids).items():
            if concept_id in manual_ids:
                continue
            session.add(
                ItemConcept(
                    item_id=item_id,
                    concept_id=concept_id,
                    method=tag.method,
                    score=tag.score,
                    is_primary=tag.primary and not has_manual_primary,
                    evidence=tag.evidence,
                    tagger_version=tagger_version,
                )
            )
        tagged = primary is not None or bool(manual[item_id])
        session.execute(
            update(Item)
            .where(Item.id == item_id)
            .values(
                tag_signature=signatures[item_id],
                tag_status="tagged" if tagged else "leftover",
                tag_note=None if tagged else (result.leftover or "no accepted tag"),
            )
        )
    session.flush()
    return stats


def item_keys(item: TagItem) -> set[str]:
    """The citation keys of an item's text, as the tagger reads them."""
    text = f"{item.question_text}\n{item.answer_text}"
    act = item_act(item.attempt, item.edition, text)
    return citation_keys(text, paper=item.paper, it_act=act)


def save_citations(session: Session, items: Sequence[TagItem]) -> tuple[int, int]:
    """Make `item_citation` match the keys of `items` (search filters on it); idempotent.

    Returns (rows added, rows removed). Items not in `items` are left alone.
    """
    wanted = {(item.item_id, key) for item in items for key in item_keys(item)}
    ids = [item.item_id for item in items]
    stored: set[tuple[int, int | str]] = set()
    for start in range(0, len(ids), 5000):
        chunk = ids[start : start + 5000]
        stored.update(
            (row[0], row[1])
            for row in session.execute(
                select(ItemCitation.item_id, ItemCitation.key).where(
                    ItemCitation.item_id.in_(chunk)
                )
            )
        )
    add = sorted(wanted - stored)
    remove = sorted(stored - wanted)
    for start in range(0, len(add), 5000):
        session.execute(
            insert(ItemCitation),
            [{"item_id": i, "key": k} for i, k in add[start : start + 5000]],
        )
    for start in range(0, len(remove), 2000):
        session.execute(
            delete(ItemCitation).where(
                tuple_(ItemCitation.item_id, ItemCitation.key).in_(remove[start : start + 2000])
            )
        )
    session.flush()
    return len(add), len(remove)


def load_tags(session: Session, items: Sequence[TagItem]) -> dict[tuple[str, str], tuple[Tag, ...]]:
    """Stored tags keyed like golden labels: (document sha256, number chain)."""
    key = {item.item_id: (item.document_sha256, item.number) for item in items}
    paths = dict(session.execute(select(Concept.id, Concept.path)).all())
    found: dict[tuple[str, str], list[Tag]] = defaultdict(list)
    for row in session.scalars(select(ItemConcept)):
        if row.item_id in key:
            found[key[row.item_id]].append(
                Tag(
                    path=paths[row.concept_id],
                    method=row.method,  # type: ignore[arg-type]
                    score=row.score,
                    primary=row.is_primary,
                    evidence=row.evidence,
                )
            )
    return {k: tuple(v) for k, v in found.items()}


def tag_counts(session: Session) -> dict[str, Any]:
    """For `caf2 status`: tag status per family and primary method per family."""
    status = session.execute(
        select(SourceItem.category, Item.tag_status, func.count())
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .where(Item.status == "published")
        .group_by(SourceItem.category, Item.tag_status)
    ).all()
    methods = session.execute(
        select(SourceItem.category, ItemConcept.method, func.count())
        .join(Item, ItemConcept.item_id == Item.id)
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .where(ItemConcept.is_primary)
        .group_by(SourceItem.category, ItemConcept.method)
    ).all()
    concepts = session.execute(
        select(Concept.paper, Concept.kind, func.count()).group_by(Concept.paper, Concept.kind)
    ).all()
    return {
        "status": [list(r) for r in status],
        "methods": [list(r) for r in methods],
        "concepts": [list(r) for r in concepts],
    }


# --------------------------------------------------------------------------- links


def save_links(
    session: Session,
    edition: str,
    links: Iterable[tuple[int, str, str, str | None, int | None]],
) -> int:
    """Replace document -> concept links. Each link: (document id, path, kind, note, item id)."""
    ids = concept_ids(session, edition)
    session.execute(delete(Corrigendum))
    count = 0
    seen: set[tuple[int, int]] = set()
    for document_id, path, kind, note, item_id in links:
        concept_id = ids[path]
        if (document_id, concept_id) in seen:
            continue
        seen.add((document_id, concept_id))
        session.add(
            Corrigendum(
                document_id=document_id,
                concept_id=concept_id,
                kind=kind,
                note=note,
                item_id=item_id,
            )
        )
        count += 1
    session.flush()
    return count
