"""After tagging: the D6 outdated rule and corrigendum/update links (integration step).

D6 (S6): an item is flagged "may be outdated" only on deterministic evidence:

- `amended`: it cites a key that the heading of a statutory-update amendment block names, and
  that update is for a later attempt than the item's. Body keys never count: the audit found
  half the body-key flags incidental (a section quoted inside an unrelated amendment).
- `repealed_act`: a P4 or P6 item from an attempt before May 2027 cites an Income-tax Act,
  1961 provision (or names that Act): the May 2027 edition is written on the Income-tax
  Act, 2025, which repealed it.

Study-material items are the current edition and never flagged. An item's attempt is its
`attempt`, else its booklet `edition`, else its IBS digest edition (from the May 2027
applicability notice). Every flag carries its reason codes and evidence in `outdated_reason`.

Links: statutory/judicial update blocks link to their chapter; a corrigendum links to the
primary chapters of the items it names (matched in its unit by question number), with
`item_id` when it names exactly one.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from castudy.concepts import store
from castudy.concepts.citations import citation_keys, item_act
from castudy.concepts.models import EDITION, ConceptTree, TagItem, UpdateBlock, chapter_of
from castudy.concepts.updates import parse_updates
from castudy.db.models import Concept, Document, DocumentPage, Item, ItemConcept, SourceItem

CURRENT = "2027-05"
# IBS digests carry no attempt; the May 2027 applicability notice names their editions.
IBS_EDITIONS = {"ibs case study digest": "2024-07", "ibs case study digest volume-ii": "2025-07"}


def item_attempt(item: TagItem, ibs: Mapping[str, str]) -> str | None:
    return item.attempt or item.edition or ibs.get(item.document_sha256)


def _ibs_editions(session: Session) -> dict[str, str]:
    rows = session.execute(
        select(Document.sha256, SourceItem.title)
        .join(SourceItem, Document.source_item_id == SourceItem.id)
        .where(SourceItem.category == "ibs_case_digest")
    ).all()
    return {
        sha: edition
        for sha, title in rows
        if (edition := IBS_EDITIONS.get(re.sub(r"\s+", " ", title).strip().lower()))
    }


def _wrong_part(key: str, path: str | None) -> bool:
    """A GST-family key under a P5 Customs heading (Part II, module 4) or the reverse: the
    heading's bare "rule 10" defaulted to the wrong statute."""
    if path is None or not path.startswith("P5/"):
        return False
    customs = path.startswith("P5/M4/")
    return key.startswith(("GST", "IGST")) == customs


def outdated_flags(
    items: Sequence[TagItem], blocks: Sequence[UpdateBlock], ibs: Mapping[str, str]
) -> dict[int, str]:
    """item id -> reason, for every item the D6 rule flags."""
    by_paper: dict[int, list[tuple[frozenset[str], UpdateBlock]]] = defaultdict(list)
    for block in blocks:
        if block.kind != "statutory_update":
            continue
        act = item_act(block.attempt, None, block.title)
        # D6: only provisions named in the update's own heading; body keys are incidental.
        keys = {
            k
            for k in citation_keys(block.title, paper=block.paper, it_act=act)
            if not k.startswith("ACT:") and not _wrong_part(k, block.path)
        }
        if keys:
            by_paper[block.paper].append((frozenset(keys), block))
    flags: dict[int, str] = {}
    for item in items:
        if item.category == "study_material" or item.paper is None:
            continue
        attempt = item_attempt(item, ibs)
        if attempt is None or attempt >= CURRENT:
            continue
        text = f"{item.question_text}\n{item.answer_text}"
        act = item_act(attempt, None, text)
        keys = citation_keys(text, paper=item.paper, it_act=act)
        reasons: list[str] = []
        hits = sorted(
            {
                f"{key} (statutory update {block.attempt}, {block.document_sha256[:12]}"
                f" p{block.page_start})"
                for block_keys, block in by_paper.get(item.paper, [])
                if block.attempt > attempt
                for key in keys & block_keys
            }
        )
        if hits:
            reasons.append("amended: " + "; ".join(hits[:5]) + ("; …" if len(hits) > 5 else ""))
        if item.paper in (4, 6):
            old = sorted(k for k in keys if k.startswith(("IT1961:", "ITR1961:")))
            names_act = bool(re.search(r"Income[\s-]?tax\s+Act,?\s*1961", text, re.I))
            if old or names_act:
                cited = ", ".join(old[:5]) or "the Income-tax Act, 1961"
                reasons.append(
                    f"repealed_act: cites {cited}; the May 2027 edition follows the"
                    " Income-tax Act, 2025"
                )
        if reasons:
            flags[item.item_id] = f"may be outdated (attempt {attempt}): " + " | ".join(reasons)
    return flags


def save_flags(session: Session, flags: Mapping[int, str]) -> dict[str, int]:
    current = {
        row.id: row.outdated_reason
        for row in session.execute(select(Item.id, Item.outdated_reason).where(Item.outdated))
    }
    changed = 0
    for item_id in set(current) - set(flags):
        session.execute(
            update(Item).where(Item.id == item_id).values(outdated=False, outdated_reason=None)
        )
        changed += 1
    for item_id, reason in flags.items():
        if current.get(item_id) != reason:
            session.execute(
                update(Item).where(Item.id == item_id).values(outdated=True, outdated_reason=reason)
            )
            changed += 1
    session.flush()
    return {"changed": changed}


_NUM = r"\d{1,3}(?:\s*\([a-z]{1,4}\))?"
_REFS = re.compile(
    rf"\b(MCQ|Question|Answer|Q)s?\.?\s*(?:Nos?\.?\s*)?({_NUM}(?:\s*(?:,|&|and)\s*{_NUM})*)", re.I
)


def corrigendum_targets(text: str, numbers: Mapping[int, str]) -> list[int]:
    """Items of the unit the corrigendum names: `Question No. 2(a)` and `Answer 2(a)` -> Q2,
    `MCQ No.10`, `Question No. 8,9 & 12` -> each; a question number the unit has no Qn for
    falls back to MCQ n (Division A case-scenario MCQs are "questions" too)."""
    index: dict[tuple[str, int], list[int]] = defaultdict(list)
    for item_id, chain in numbers.items():
        m = re.fullmatch(r"(MCQ|Q)\s*(\d+)(?: alt\d?)?", chain.split("/")[-1])
        if m:
            index[m.group(1), int(m.group(2))].append(item_id)
    found: set[int] = set()
    for kind, refs in _REFS.findall(text):
        for n in map(int, re.findall(r"(\d{1,3})(?:\s*\([a-z]{1,4}\))?", refs)):
            if kind.upper() == "MCQ":
                found.update(index.get(("MCQ", n), []))
            else:
                found.update(index.get(("Q", n)) or index.get(("MCQ", n), []))
    return sorted(found)


def corrigendum_links(
    session: Session, items: Sequence[TagItem]
) -> tuple[list[tuple[int, str, str, str | None, int | None]], list[str]]:
    chain = {item.item_id: item.number for item in items}
    primary = {
        item_id: path
        for item_id, path in session.execute(
            select(ItemConcept.item_id, Concept.path)
            .join(Concept, ItemConcept.concept_id == Concept.id)
            .where(ItemConcept.is_primary)
        )
    }
    unit_items: dict[int, dict[int, str]] = defaultdict(dict)
    for item_id, blocks in session.execute(
        select(Item.id, Item.blocks).where(Item.blocks.has_key("corrigenda"))
    ):
        for doc_id in blocks.get("corrigenda", []):
            if item_id in chain:
                unit_items[doc_id][item_id] = chain[item_id]
    links: list[tuple[int, str, str, str | None, int | None]] = []
    unresolved: list[str] = []
    for doc_id, numbers in sorted(unit_items.items()):
        text = " ".join(
            session.scalars(
                select(DocumentPage.text)
                .where(DocumentPage.document_id == doc_id)
                .order_by(DocumentPage.page_no)
            )
        )
        targets = [i for i in corrigendum_targets(text, numbers) if i in primary]
        if not targets:
            unresolved.append(f"doc {doc_id}: no named item resolved")
            continue
        chapters: dict[str, list[int]] = defaultdict(list)
        for item_id in targets:
            chapter = chapter_of(primary[item_id]) or primary[item_id]
            chapters[chapter].append(item_id)
        for path, ids in sorted(chapters.items()):
            note = "items " + ", ".join(numbers[i] for i in ids)
            links.append((doc_id, path, "corrigendum", note, ids[0] if len(targets) == 1 else None))
    return links, unresolved


def after_tags(
    session: Session, trees: Mapping[int, ConceptTree], items: Sequence[TagItem]
) -> dict[str, object]:
    update_files = store.load_files(session, ["statutory_update", "judicial_update"])
    blocks = parse_updates(update_files, trees)
    doc_ids = {f.sha256: f.document_id for f in update_files}
    ibs = _ibs_editions(session)

    flags = outdated_flags(items, blocks, ibs)
    saved = save_flags(session, flags)
    codes: Counter[str] = Counter()
    for reason in flags.values():
        codes.update(code for code in ("amended", "repealed_act") if f"{code}:" in reason)
    families = Counter(i.category for i in items if i.item_id in flags)

    links: list[tuple[int, str, str, str | None, int | None]] = [
        (doc_ids[b.document_sha256], b.path, b.kind, f"p{b.page_start}: {b.title}"[:300], None)
        for b in blocks
        if b.path is not None
    ]
    corrigenda, unresolved = corrigendum_links(session, items)
    links += corrigenda
    count = store.save_links(session, EDITION, links)
    kinds = Counter(kind for _, _, kind, _, _ in links)
    return {
        "outdated": {
            "flagged": len(flags),
            "by_reason": dict(codes),
            "by_family": dict(sorted(families.items())),
            **saved,
        },
        "links": {
            "saved": count,
            "by_kind": dict(kinds),
            "update_blocks": len(blocks),
            "unresolved_update_blocks": sum(b.path is None for b in blocks),
            "unresolved_corrigenda": unresolved,
        },
    }
