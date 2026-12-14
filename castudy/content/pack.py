"""Content packs (R1 contract 5): dev-made content moved to another database by natural keys.

A pack carries what `caf2 extract`, `caf2 tag` and `caf2 analyse` cannot rebuild on the target:
today the `manual` primary tags (A1 lane D, the owner's picks); revision sheets join in R1.
Items are keyed by document SHA-256 plus their number chain, concepts by edition plus path, so
the pack survives re-extraction and never depends on database ids. Import touches content tags
only: never accounts, attempts, logs, plans, notes or flags.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from castudy.concepts.manual import set_manual_primary
from castudy.db.models import Concept, Document, IngestRun, Item, ItemConcept

PACK_FORMAT: Literal["castudy-content-pack"] = "castudy-content-pack"
PACK_VERSION: Literal[1] = 1
IMPORT_TRIGGER = "caf2 content import"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ItemKey(_Strict):
    document_sha256: str
    numbers: tuple[str, ...]  # root first: ("Q2", "(b)", "(i)")


class ConceptKey(_Strict):
    edition: str
    path: str


class ManualTag(_Strict):
    item: ItemKey
    concept: ConceptKey
    evidence: dict[str, Any]


class Pack(_Strict):
    format: Literal["castudy-content-pack"]
    version: Literal[1]
    created_at: datetime
    manual_tags: tuple[ManualTag, ...]


@dataclass
class ImportReport:
    applied: int = 0
    unchanged: int = 0
    # the target holds its own manual primary on another concept: kept, never overwritten
    kept_target: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)

    def as_json(self) -> dict[str, Any]:
        return {
            "manual_tags": {
                "applied": self.applied,
                "unchanged": self.unchanged,
                "kept_target": self.kept_target,
                "unresolved": self.unresolved,
            }
        }


def _item_numbers(db: Session) -> dict[int, tuple[str, tuple[str, ...]]]:
    """Item id -> (document sha256, number chain) for every item."""
    rows = {
        item_id: (sha, parent, number)
        for item_id, sha, parent, number in db.execute(
            select(Item.id, Document.sha256, Item.parent_item_id, Item.number).join(
                Document, Document.id == Item.document_id
            )
        )
    }

    def chain(item_id: int) -> tuple[str, ...]:
        _, parent, number = rows[item_id]
        return (*chain(parent), number) if parent is not None else (number,)

    return {item_id: (sha, chain(item_id)) for item_id, (sha, _, _) in rows.items()}


def export_pack(db: Session) -> Pack:
    keys = _item_numbers(db)
    tags = []
    for item_id, edition, path, evidence in db.execute(
        select(ItemConcept.item_id, Concept.edition, Concept.path, ItemConcept.evidence)
        .join(Concept, Concept.id == ItemConcept.concept_id)
        .where(ItemConcept.method == "manual", ItemConcept.is_primary)
        .order_by(ItemConcept.item_id)
    ):
        sha, numbers = keys[item_id]
        tags.append(
            ManualTag(
                item=ItemKey(document_sha256=sha, numbers=numbers),
                concept=ConceptKey(edition=edition, path=path),
                evidence=evidence,
            )
        )
    return Pack(
        format=PACK_FORMAT,
        version=PACK_VERSION,
        created_at=datetime.now(UTC).replace(microsecond=0),
        manual_tags=tuple(tags),
    )


def import_pack(db: Session, pack: Pack) -> ImportReport:
    """Apply the pack; the caller commits or rolls back (one transaction)."""
    by_key = {key: item_id for item_id, key in _item_numbers(db).items()}
    concepts = {
        (edition, path): concept_id
        for concept_id, edition, path in db.execute(
            select(Concept.id, Concept.edition, Concept.path)
        )
    }
    manual_primary = {
        item_id: concept_id
        for item_id, concept_id in db.execute(
            select(ItemConcept.item_id, ItemConcept.concept_id).where(
                ItemConcept.method == "manual", ItemConcept.is_primary
            )
        )
    }
    report = ImportReport()
    for tag in pack.manual_tags:
        label = f"{tag.item.document_sha256[:12]}:{'/'.join(tag.item.numbers)}"
        item_id = by_key.get((tag.item.document_sha256, tag.item.numbers))
        concept_id = concepts.get((tag.concept.edition, tag.concept.path))
        if item_id is None or concept_id is None:
            missing = "item" if item_id is None else f"concept {tag.concept.path}"
            report.unresolved.append(f"{label}: no {missing}")
            continue
        current = manual_primary.get(item_id)
        if current == concept_id:
            report.unchanged += 1
        elif current is not None:
            report.kept_target.append(label)
        else:
            set_manual_primary(db, item_id, concept_id, {**tag.evidence, "imported": True})
            report.applied += 1
    return report


def record_import(
    db: Session, report: ImportReport, started: datetime, status: str = "succeeded"
) -> IngestRun:
    run = IngestRun(
        trigger=IMPORT_TRIGGER,
        status=status,
        report=report.as_json(),
        started_at=started,
        finished_at=datetime.now(UTC),
    )
    db.add(run)
    return run
