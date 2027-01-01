"""Content packs (R1 contract 5): dev-made content moved to another database by natural keys.

A pack carries what `caf2 extract`, `caf2 tag` and `caf2 analyse` cannot rebuild on the target:
the `manual` primary tags (A1 lane D, the owner's picks) and the published revision sheets (R1).
Items are keyed by document SHA-256 plus their number chain, concepts by edition plus path,
examiner comments by document SHA-256, paper and comment number (one comments document covers
every paper, so the number alone repeats) and citations by document SHA-256 plus
page, so the pack survives re-extraction and never depends on database ids. Import touches content
only: never accounts, attempts, logs, plans or notes, and only the flags hanging off a sheet block
it replaces. Version 1 packs (manual tags only) still import.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from castudy.concepts.manual import set_manual_primary
from castudy.db.models import (
    Concept,
    Document,
    ExaminerComment,
    Flag,
    IngestRun,
    Item,
    ItemConcept,
    Sheet,
    SheetBlock,
    SheetCite,
)

PACK_FORMAT: Literal["castudy-content-pack"] = "castudy-content-pack"
PACK_VERSION: Literal[2] = 2
IMPORT_TRIGGER = "caf2 content import"

type ItemKeys = dict[int, tuple[str, tuple[str, ...]]]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ItemKey(_Strict):
    document_sha256: str
    numbers: tuple[str, ...]  # root first: ("Q2", "(b)", "(i)")


class ConceptKey(_Strict):
    edition: str
    path: str


class CommentKey(_Strict):
    document_sha256: str
    paper: int  # the comments document covers every paper: "Q1(a)" repeats across them
    number: str | None  # "Q1(a)"; null: a paper-level comment


class ManualTag(_Strict):
    item: ItemKey
    concept: ConceptKey
    evidence: dict[str, Any]


class PackCite(_Strict):
    document_sha256: str
    page_no: int


class PackOmitted(_Strict):
    topic: ConceptKey
    reason: str


class PackBlock(_Strict):
    ordinal: int
    section_no: int
    kind: str
    # database ids in the drafted body travel as natural keys: `exam_item_ids` as
    # `exam_item_keys` (ItemKey) and `comment_ids` as `comment_keys` (CommentKey)
    body: dict[str, Any]
    verify: dict[str, Any] | None
    cites: tuple[PackCite, ...]


class PackSheet(_Strict):
    concept: ConceptKey
    paper: int
    edition: str
    title: str
    format_version: int
    status: str
    drafted_by: str | None
    verified_by: str | None
    source_signature: str
    checks: dict[str, Any]
    omitted: tuple[PackOmitted, ...]
    # [{number, title, subtitle, cites}]; cite document ids travel as `document_sha256`
    sections: tuple[dict[str, Any], ...] = ()
    drafted_at: datetime
    verified_at: datetime | None
    published_at: datetime | None
    blocks: tuple[PackBlock, ...]


class Pack(_Strict):
    format: Literal["castudy-content-pack"]
    version: Literal[1, 2]  # 1: manual tags only
    created_at: datetime
    manual_tags: tuple[ManualTag, ...]
    sheets: tuple[PackSheet, ...] = ()


@dataclass
class ImportReport:
    applied: int = 0
    unchanged: int = 0
    replaced: int = 0  # a scripted or imported manual tag moved to the pack's concept
    # the owner picked another concept on the target: kept, never overwritten
    kept_target: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    sheets_applied: int = 0
    sheets_unchanged: int = 0
    sheets_replaced: int = 0
    sheet_flags_dropped: int = 0  # flags on the blocks of replaced sheets
    sheets_unresolved: list[str] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return bool(self.unresolved or self.sheets_unresolved)

    def as_json(self) -> dict[str, Any]:
        return {
            "manual_tags": {
                "applied": self.applied,
                "unchanged": self.unchanged,
                "replaced": self.replaced,
                "kept_target": self.kept_target,
                "unresolved": self.unresolved,
            },
            "sheets": {
                "applied": self.sheets_applied,
                "unchanged": self.sheets_unchanged,
                "replaced": self.sheets_replaced,
                "flags_dropped": self.sheet_flags_dropped,
                "unresolved": self.sheets_unresolved,
            },
        }


def _item_numbers(db: Session) -> ItemKeys:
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


def _swap_documents(value: Any, rename: Callable[[Any], tuple[str, Any]], key: str) -> Any:
    """Rewrite `key` in every dict nested anywhere in a body (cites, terms[].cites, ...)."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for name, inner in value.items():
            if name == key:
                new_name, new_value = rename(inner)
                out[new_name] = new_value
            else:
                out[name] = _swap_documents(inner, rename, key)
        return out
    if isinstance(value, list):
        return [_swap_documents(v, rename, key) for v in value]
    return value


def _to_document_id(
    documents: dict[str, int], missing: list[str], where: str, sha_: str
) -> tuple[str, Any]:
    found = documents.get(sha_)
    if found is None:
        missing.append(f"{where}: no document {sha_[:12]}")
    return "document_id", found


def _export_body(
    body: dict[str, Any],
    items: ItemKeys,
    comments: dict[int, CommentKey],
    shas: dict[int, str],
) -> dict[str, Any]:
    out: dict[str, Any] = _swap_documents(
        body, lambda i: ("document_sha256", shas[i]), "document_id"
    )
    if "exam_item_ids" in out:
        out["exam_item_keys"] = [
            ItemKey(document_sha256=items[i][0], numbers=items[i][1]).model_dump(mode="json")
            for i in out.pop("exam_item_ids")
        ]
    if "comment_ids" in out:
        out["comment_keys"] = [comments[i].model_dump(mode="json") for i in out.pop("comment_ids")]
    return out


def _export_sheets(db: Session, items: ItemKeys) -> tuple[PackSheet, ...]:
    concepts = {
        cid: ConceptKey(edition=edition, path=path)
        for cid, edition, path in db.execute(select(Concept.id, Concept.edition, Concept.path))
    }
    shas = {did: sha for did, sha in db.execute(select(Document.id, Document.sha256))}
    comments = {
        cid: CommentKey(document_sha256=shas[doc_id], paper=paper, number=number)
        for cid, doc_id, paper, number in db.execute(
            select(
                ExaminerComment.id,
                ExaminerComment.document_id,
                ExaminerComment.paper,
                ExaminerComment.number,
            )
        )
    }
    sheets = []
    for sheet in db.scalars(select(Sheet).where(Sheet.status == "published")):
        cites: dict[int, list[PackCite]] = {}
        for block_id, doc_id, page_no in db.execute(
            select(SheetCite.block_id, SheetCite.document_id, SheetCite.page_no)
            .join(SheetBlock, SheetBlock.id == SheetCite.block_id)
            .where(SheetBlock.sheet_id == sheet.id)
            .order_by(SheetCite.block_id, SheetCite.document_id, SheetCite.page_no)
        ):
            cites.setdefault(block_id, []).append(
                PackCite(document_sha256=shas[doc_id], page_no=page_no)
            )
        blocks = tuple(
            PackBlock(
                ordinal=b.ordinal,
                section_no=b.section_no,
                kind=b.kind,
                body=_export_body(b.body, items, comments, shas),
                verify=b.verify,
                cites=tuple(
                    sorted(cites.get(b.id, []), key=lambda c: (c.document_sha256, c.page_no))
                ),
            )
            for b in db.scalars(
                select(SheetBlock)
                .where(SheetBlock.sheet_id == sheet.id)
                .order_by(SheetBlock.ordinal)
            )
        )
        sheets.append(
            PackSheet(
                concept=concepts[sheet.concept_id],
                paper=sheet.paper,
                edition=sheet.edition,
                title=sheet.title,
                format_version=sheet.format_version,
                status=sheet.status,
                drafted_by=sheet.drafted_by,
                verified_by=sheet.verified_by,
                source_signature=sheet.source_signature,
                checks=sheet.checks,
                sections=tuple(
                    _swap_documents(sec, lambda i: ("document_sha256", shas[i]), "document_id")
                    for sec in sheet.sections
                ),
                omitted=tuple(
                    PackOmitted(topic=concepts[o["topic_id"]], reason=o["reason"])
                    for o in sheet.omitted
                ),
                drafted_at=sheet.drafted_at,
                verified_at=sheet.verified_at,
                published_at=sheet.published_at,
                blocks=blocks,
            )
        )
    sheets.sort(key=lambda s: (s.concept.edition, s.concept.path))
    return tuple(sheets)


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
        sheets=_export_sheets(db, keys),
    )


def _owner_pick(evidence: dict[str, Any] | None) -> bool:
    """A pick made in Attention on this database: scripted tags name a `source`, and tags from an
    earlier pack are marked `imported`."""
    return not evidence or ("source" not in evidence and "imported" not in evidence)


def import_pack(db: Session, pack: Pack) -> ImportReport:
    """Apply the pack; the caller commits or rolls back (one transaction).

    Sheets are written only when every key in the pack resolved, so a failed import leaves the
    sheets alone (the caller rolls the tags back too).
    """
    by_key = {key: item_id for item_id, key in _item_numbers(db).items()}
    concepts = {
        (edition, path): concept_id
        for concept_id, edition, path in db.execute(
            select(Concept.id, Concept.edition, Concept.path)
        )
    }
    manual_primary = {
        item_id: (concept_id, evidence)
        for item_id, concept_id, evidence in db.execute(
            select(ItemConcept.item_id, ItemConcept.concept_id, ItemConcept.evidence).where(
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
        current, evidence = manual_primary.get(item_id, (None, None))
        if current == concept_id:
            report.unchanged += 1
            continue
        if current is not None and _owner_pick(evidence):
            report.kept_target.append(label)
            continue
        set_manual_primary(db, item_id, concept_id, {**tag.evidence, "imported": True})
        if current is None:
            report.applied += 1
        else:
            report.replaced += 1
    _import_sheets(db, pack, by_key, concepts, report)
    return report


@dataclass
class _Resolved:
    sheet: PackSheet
    concept_id: int
    omitted: list[dict[str, Any]]
    sections: list[dict[str, Any]]
    blocks: list[tuple[PackBlock, dict[str, Any], list[tuple[int, int]]]]  # block, body, cites


def _import_sheets(
    db: Session,
    pack: Pack,
    items: dict[tuple[str, tuple[str, ...]], int],
    concepts: dict[tuple[str, str], int],
    report: ImportReport,
) -> None:
    """Resolve every key first; write only when nothing in the pack is unresolved."""
    if not pack.sheets:
        return
    documents = {sha: did for did, sha in db.execute(select(Document.id, Document.sha256))}
    shas = {did: sha for sha, did in documents.items()}
    comment_ids: dict[tuple[str, int, str | None], list[int]] = {}
    for cid, doc_id, paper, number in db.execute(
        select(
            ExaminerComment.id,
            ExaminerComment.document_id,
            ExaminerComment.paper,
            ExaminerComment.number,
        )
    ):
        comment_ids.setdefault((shas[doc_id], paper, number), []).append(cid)

    missing = report.sheets_unresolved
    resolved: list[_Resolved] = []
    for sheet in pack.sheets:
        label = f"sheet {sheet.concept.edition}:{sheet.concept.path}"

        def concept(key: ConceptKey, what: str, label: str = label) -> int | None:
            found = concepts.get((key.edition, key.path))
            if found is None:
                missing.append(f"{label}: no {what} {key.edition}:{key.path}")
            return found

        concept_id = concept(sheet.concept, "concept")
        omitted: list[dict[str, Any]] = []
        for gap in sheet.omitted:
            topic_id = concept(gap.topic, "omitted topic")
            if topic_id is not None:
                omitted.append({"topic_id": topic_id, "reason": gap.reason})
        sections = [
            _swap_documents(
                sec,
                partial(_to_document_id, documents, missing, f"{label} section"),
                "document_sha256",
            )
            for sec in sheet.sections
        ]
        blocks = []
        for block in sheet.blocks:
            where = f"{label} block {block.ordinal}"

            # the item and comment keys carry `document_sha256` too: set them aside first
            body = dict(block.body)
            item_keys = body.pop("exam_item_keys", None)
            comment_keys = body.pop("comment_keys", None)
            body = _swap_documents(
                body, partial(_to_document_id, documents, missing, where), "document_sha256"
            )
            if item_keys is not None:
                item_ids = []
                for raw in item_keys:
                    item_key = ItemKey.model_validate(raw)
                    item_id = items.get((item_key.document_sha256, item_key.numbers))
                    if item_id is None:
                        missing.append(
                            f"{where}: no item {item_key.document_sha256[:12]}:"
                            f"{'/'.join(item_key.numbers)}"
                        )
                    else:
                        item_ids.append(item_id)
                body["exam_item_ids"] = item_ids
            if comment_keys is not None:
                found_ids = []
                for raw in comment_keys:
                    comment_key = CommentKey.model_validate(raw)
                    found = comment_ids.get(
                        (comment_key.document_sha256, comment_key.paper, comment_key.number), []
                    )
                    name = (
                        f"{comment_key.document_sha256[:12]}:P{comment_key.paper}:"
                        f"{comment_key.number}"
                    )
                    if len(found) != 1:
                        missing.append(
                            f"{where}: {'no' if not found else 'ambiguous'} comment {name}"
                        )
                    else:
                        found_ids.append(found[0])
                body["comment_ids"] = found_ids
            cites = []
            for cite in block.cites:
                cited = documents.get(cite.document_sha256)
                if cited is None:
                    missing.append(f"{where}: no document {cite.document_sha256[:12]}")
                else:
                    cites.append((cited, cite.page_no))
            blocks.append((block, body, sorted(cites)))
        if concept_id is not None:
            resolved.append(_Resolved(sheet, concept_id, omitted, sections, blocks))
    if missing:
        return
    for done in resolved:
        _apply_sheet(db, done, report)


def _stored_blocks(db: Session, sheet_id: int) -> list[tuple[Any, ...]]:
    cites: dict[int, list[tuple[int, int]]] = {}
    for block_id, doc_id, page_no in db.execute(
        select(SheetCite.block_id, SheetCite.document_id, SheetCite.page_no)
        .join(SheetBlock, SheetBlock.id == SheetCite.block_id)
        .where(SheetBlock.sheet_id == sheet_id)
    ):
        cites.setdefault(block_id, []).append((doc_id, page_no))
    return [
        (b.ordinal, b.section_no, b.kind, b.body, b.verify, sorted(cites.get(b.id, [])))
        for b in db.scalars(
            select(SheetBlock).where(SheetBlock.sheet_id == sheet_id).order_by(SheetBlock.ordinal)
        )
    ]


def _apply_sheet(db: Session, entry: _Resolved, report: ImportReport) -> None:
    pack_sheet = entry.sheet
    wanted = [
        (b.ordinal, b.section_no, b.kind, body, b.verify, cites) for b, body, cites in entry.blocks
    ]
    existing = db.scalars(select(Sheet).where(Sheet.concept_id == entry.concept_id)).one_or_none()
    if existing is not None:
        if (
            existing.source_signature == pack_sheet.source_signature
            and existing.sections == entry.sections
            and _stored_blocks(db, existing.id) == wanted
        ):
            report.sheets_unchanged += 1
            return
        # the replaced blocks take their flags with them (also `ON DELETE CASCADE`)
        block_ids = select(SheetBlock.id).where(SheetBlock.sheet_id == existing.id)
        flags = Flag.sheet_block_id.in_(block_ids)
        report.sheet_flags_dropped += db.scalar(select(func.count()).where(flags)) or 0
        db.execute(delete(Flag).where(flags))
        db.execute(delete(SheetBlock).where(SheetBlock.sheet_id == existing.id))
        report.sheets_replaced += 1
        sheet = existing
    else:
        sheet = Sheet(concept_id=entry.concept_id)
        db.add(sheet)
        report.sheets_applied += 1
    sheet.paper = pack_sheet.paper
    sheet.edition = pack_sheet.edition
    sheet.title = pack_sheet.title
    sheet.format_version = pack_sheet.format_version
    sheet.status = pack_sheet.status
    sheet.drafted_by = pack_sheet.drafted_by
    sheet.verified_by = pack_sheet.verified_by
    sheet.source_signature = pack_sheet.source_signature
    sheet.checks = pack_sheet.checks
    sheet.omitted = entry.omitted
    sheet.sections = entry.sections
    sheet.drafted_at = pack_sheet.drafted_at
    sheet.verified_at = pack_sheet.verified_at
    sheet.published_at = pack_sheet.published_at
    db.flush()
    for block, body, cites in entry.blocks:
        row = SheetBlock(
            sheet_id=sheet.id,
            ordinal=block.ordinal,
            section_no=block.section_no,
            kind=block.kind,
            body=body,
            verify=block.verify,
        )
        db.add(row)
        db.flush()
        db.add_all(SheetCite(block_id=row.id, document_id=d, page_no=p) for d, p in cites)
    db.flush()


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
