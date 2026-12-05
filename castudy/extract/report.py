"""Extraction section of `caf2 status`, and the needs-attention list (`caf2 attention`)."""

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from castudy.db.models import Document, Item, SourceItem


@dataclass
class ExtractionSummary:
    documents: dict[str, dict[str, int]] = field(default_factory=dict)  # category -> outcome
    items: dict[str, dict[str, int]] = field(default_factory=dict)  # category -> "kind/status"

    def as_json(self) -> dict[str, Any]:
        return asdict(self)


def extraction_summary(session: Session) -> ExtractionSummary:
    summary = ExtractionSummary()
    rows = session.execute(
        select(SourceItem.category, Document.extract_status, func.count())
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .group_by(SourceItem.category, Document.extract_status)
    ).all()
    for category, status, count in rows:
        summary.documents.setdefault(category, {})[status or "not extracted"] = count
    item_rows = session.execute(
        select(SourceItem.category, Item.kind, Item.status, func.count())
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .group_by(SourceItem.category, Item.kind, Item.status)
    ).all()
    for category, kind, status, count in item_rows:
        summary.items.setdefault(category, {})[f"{kind}/{status}"] = count
    return summary


def render_summary(summary: ExtractionSummary) -> str:
    lines = ["", "Extraction (documents by outcome):"]
    totals: Counter[str] = Counter()
    for category in sorted(summary.documents):
        counts = summary.documents[category]
        totals.update(counts)
        lines.append(f"  {category:22} " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    lines.append(f"  {'total':22} " + ", ".join(f"{k} {v}" for k, v in sorted(totals.items())))
    lines.append("Items (kind/status):")
    item_totals: Counter[str] = Counter()
    for category in sorted(summary.items):
        counts = summary.items[category]
        item_totals.update(counts)
        lines.append(f"  {category:22} " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    lines.append(f"  {'total':22} " + ", ".join(f"{k} {v}" for k, v in sorted(item_totals.items())))
    return "\n".join(lines) + "\n"


@dataclass
class AttentionEntry:
    document_id: int
    category: str
    title: str
    outcome: str | None
    note: str | None
    item: str | None = None  # "Q2/(b)" when the entry is an item
    item_id: int | None = None
    pages: str | None = None
    reasons: list[str] = field(default_factory=list)


def attention_list(session: Session) -> list[AttentionEntry]:
    entries: list[AttentionEntry] = []
    docs = session.execute(
        select(Document, SourceItem)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .where(Document.extract_status.in_(("attention", "failed")))
        .order_by(SourceItem.category, Document.id)
    ).all()
    for doc, src in docs:
        entries.append(
            AttentionEntry(doc.id, src.category, src.title, doc.extract_status, doc.extract_note)
        )
    parent = aliased(Item)
    items = session.execute(
        select(Item, Document, SourceItem, parent.number)
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .outerjoin(parent, Item.parent_item_id == parent.id)
        .where(Item.status == "attention")
        .order_by(SourceItem.category, Document.id, Item.id)
    ).all()
    for item, doc, src, parent_number in items:
        failed = item.checks.get("failed", [])
        entries.append(
            AttentionEntry(
                document_id=doc.id,
                category=src.category,
                title=src.title,
                outcome=doc.extract_status,
                note=None,
                item=f"{parent_number}/{item.number}" if parent_number else item.number,
                item_id=item.id,
                pages=f"{item.page_start}-{item.page_end}",
                reasons=[f"{c['name']}: {c['detail']}" for c in failed],
            )
        )
    # B3: published items the tagging cascade left without a concept (one-click pick in F1).
    leftovers = session.execute(
        select(Item, Document, SourceItem, parent.number)
        .join(Document, Item.document_id == Document.id)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .outerjoin(parent, Item.parent_item_id == parent.id)
        .where(Item.status == "published", Item.tag_status == "leftover")
        .order_by(SourceItem.category, Document.id, Item.id)
    ).all()
    for item, doc, src, parent_number in leftovers:
        entries.append(
            AttentionEntry(
                document_id=doc.id,
                category=src.category,
                title=src.title,
                outcome=doc.extract_status,
                note=None,
                item=f"{parent_number}/{item.number}" if parent_number else item.number,
                item_id=item.id,
                pages=f"{item.page_start}-{item.page_end}",
                reasons=[f"untagged: {item.tag_note}"],
            )
        )
    return entries


def render_attention(entries: list[AttentionEntry]) -> str:
    if not entries:
        return "Nothing needs attention.\n"
    reasons: Counter[str] = Counter()
    lines = []
    for e in entries:
        if e.item is None:
            reasons[f"document {e.outcome}"] += 1
            lines.append(
                f"[doc {e.document_id}] {e.category} {e.title[:60]}: {e.outcome}: {e.note}"
            )
        else:
            for reason in e.reasons:
                reasons[reason.split(":")[0]] += 1
            lines.append(
                f"[doc {e.document_id} item {e.item_id}] {e.category} {e.item} p{e.pages}: "
                + "; ".join(e.reasons)
            )
    head = ["By reason: " + ", ".join(f"{k} {v}" for k, v in reasons.most_common())]
    return "\n".join(head + lines) + "\n"
