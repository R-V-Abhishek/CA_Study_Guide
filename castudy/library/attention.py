"""The needs-attention queue: extract problems, tag leftovers and open flags (lane A)."""

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from castudy.api.pagination import decode_cursor, encode_cursor
from castudy.api.problems import ApiError
from castudy.api.schemas import AttentionEntry, AttentionKind, ConceptRef, FlagOut
from castudy.db.models import Concept, Document, Flag, Item, SourceItem
from castudy.library.query import concept_ref, summaries, summary_select

KINDS: tuple[AttentionKind, ...] = ("extract", "leftover", "flag")
BEST_GUESS = re.compile(r"\bP[1-6](?:/[MCUT]\d+[a-z]?)+")


def best_guess_path(note: str | None) -> str | None:
    """The first concept path in a leftover note ("best P3/M3/C19/T8", "P1/M1/C2 vs ...")."""
    found = BEST_GUESS.search(note or "")
    return found.group(0) if found else None


def failed_reason(checks: dict[str, Any]) -> str:
    failed = checks.get("failed") or []
    return "; ".join(f"{c['name']}: {c['detail']}" for c in failed) or "needs attention"


def flag_out(flag: Flag) -> FlagOut:
    return FlagOut(
        id=flag.id,
        item_id=flag.item_id,
        sheet_block_id=flag.sheet_block_id,
        reason=flag.reason,
        created_at=flag.created_at,
        resolved_at=flag.resolved_at,
    )


def _stmt(
    kind: AttentionKind, account_id: int, paper: int | None, family: str | None
) -> Select[int, int]:
    """(sort id, item id) rows of one kind."""
    stmt: Select[int, int]
    if kind == "flag":
        stmt = (
            select(Flag.id, Item.id)  # item flags only; sheet-block flags join no item
            .join(Item, Item.id == Flag.item_id)
            .where(Flag.account_id == account_id, Flag.resolved_at.is_(None))
        )
    else:
        stmt = select(Item.id, Item.id.label("item_id")).select_from(Item)
        if kind == "extract":
            stmt = stmt.where(Item.status == "attention")
        else:
            stmt = stmt.where(Item.status == "published", Item.tag_status == "leftover")
    if paper or family:
        stmt = stmt.join(Document, Document.id == Item.document_id).join(
            SourceItem, SourceItem.id == Document.source_item_id
        )
        if paper:
            stmt = stmt.where(SourceItem.paper == paper)
        if family:
            stmt = stmt.where(SourceItem.category == family)
    return stmt


def attention_counts(
    db: Session, account_id: int, paper: int | None = None, family: str | None = None
) -> dict[str, int]:
    return {
        kind: db.scalar(
            select(func.count()).select_from(_stmt(kind, account_id, paper, family).subquery())
        )
        or 0
        for kind in KINDS
    }


@dataclass
class Page:
    entries: list[AttentionEntry]
    next_cursor: str | None


def attention_page(
    db: Session,
    account_id: int,
    *,
    kind: AttentionKind | None,
    paper: int | None,
    family: str | None,
    cursor: str | None,
    limit: int,
) -> Page:
    position = decode_cursor(cursor)
    start_rank, start_id = 0, 0
    if position is not None:
        try:
            start_rank, start_id = int(position[0]), int(position[1])
        except (IndexError, TypeError, ValueError) as exc:
            raise ApiError(400, "bad_cursor", "the cursor is not valid") from exc
    picked: list[tuple[int, int, int]] = []  # (kind rank, sort id, item id)
    for rank, name in enumerate(KINDS):
        if (kind and name != kind) or rank < start_rank or len(picked) > limit:
            continue
        stmt = _stmt(name, account_id, paper, family)
        sort_column = stmt.selected_columns[0]
        if rank == start_rank:
            stmt = stmt.where(sort_column > start_id)
        rows = db.execute(stmt.order_by(sort_column).limit(limit + 1 - len(picked))).all()
        picked.extend((rank, row[0], row[1]) for row in rows)
    page = picked[:limit]
    next_cursor = encode_cursor([page[-1][0], page[-1][1]]) if len(picked) > limit else None
    if not page:
        return Page([], None)

    by_item = {
        s.id: s for s in summaries(db, summary_select().where(Item.id.in_({p[2] for p in page})))
    }
    items = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_({p[2] for p in page})))}
    flags = {
        f.id: f
        for f in db.scalars(select(Flag).where(Flag.id.in_([p[1] for p in page if p[0] == 2])))
    }
    paths = {
        path
        for _, _, item_id in page
        if (path := best_guess_path(items[item_id].tag_note)) is not None
    }
    concepts: dict[str, ConceptRef] = {}
    if paths:
        concepts = {
            c.path: concept_ref(c)
            for c in db.scalars(select(Concept).where(Concept.path.in_(paths)))
        }
    entries: list[AttentionEntry] = []
    for rank, sort_id, item_id in page:
        item = items[item_id]
        name = KINDS[rank]
        if name == "extract":
            entry = AttentionEntry(
                kind=name,
                item=by_item[item_id],
                reason=failed_reason(item.checks),
                best_guess=None,
                flag=None,
            )
        elif name == "leftover":
            path = best_guess_path(item.tag_note)
            entry = AttentionEntry(
                kind=name,
                item=by_item[item_id],
                reason=item.tag_note or "no accepted tag",
                best_guess=concepts.get(path) if path else None,
                flag=None,
            )
        else:
            flag = flags[sort_id]
            entry = AttentionEntry(
                kind=name,
                item=by_item[item_id],
                reason=flag.reason,
                best_guess=None,
                flag=flag_out(flag),
            )
        entries.append(entry)
    return Page(entries, next_cursor)
