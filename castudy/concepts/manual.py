"""Set an item's manual primary tag: the owner's pick in Attention, or an imported one."""

from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from castudy.db.models import Item, ItemConcept


def set_manual_primary(
    db: Session, item_id: int, concept_id: int, evidence: dict[str, Any]
) -> None:
    """Make `concept_id` the item's manual primary; automatic tags stay as non-primary.

    One primary per item (partial unique index): demote before promoting, and drop an earlier
    manual primary, which this tag replaces. The caller commits.
    """
    db.execute(
        update(ItemConcept)
        .where(ItemConcept.item_id == item_id, ItemConcept.is_primary.is_(True))
        .values(is_primary=False)
    )
    db.execute(
        ItemConcept.__table__.delete().where(  # type: ignore[attr-defined]
            ItemConcept.item_id == item_id,
            ItemConcept.method == "manual",
            ItemConcept.concept_id != concept_id,
            ~ItemConcept.is_primary,
        )
    )
    row = db.get(ItemConcept, (item_id, concept_id))
    if row is None:
        db.add(
            ItemConcept(
                item_id=item_id,
                concept_id=concept_id,
                method="manual",
                score=None,
                is_primary=True,
                evidence=evidence,
            )
        )
    else:
        row.evidence = {**evidence, "replaced": {"method": row.method, "score": row.score}}
        row.method, row.score, row.is_primary, row.tagger_version = "manual", None, True, None
    db.execute(update(Item).where(Item.id == item_id).values(tag_status="tagged", tag_note=None))
