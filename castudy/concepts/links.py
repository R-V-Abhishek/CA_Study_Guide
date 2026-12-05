"""After tagging: outdated labels (D6) and corrigenda/update links (integration step)."""

from collections.abc import Mapping, Sequence

from sqlalchemy.orm import Session

from castudy.concepts.models import ConceptTree, TagItem


def after_tags(
    session: Session, trees: Mapping[int, ConceptTree], items: Sequence[TagItem]
) -> dict[str, object]:
    """Apply the D6 outdated rule and link corrigenda and updates to concepts; return counts."""
    return {}
