"""Search over items (S3): citation keys filter, words rank; concepts match by title.

The query is parsed with B3's `citation_keys`. A bare "section 194J" names no Act, so the
keys are read under each plausible paper default and both Income-tax Acts; an item matches
when it holds any of them (`item_citation`). Words only rank when keys are present, and
filter (websearch, English stemming) when there are none.
"""

import re
from dataclasses import dataclass

from sqlalchemy import Text, cast, desc, func, literal, literal_column, or_, select
from sqlalchemy.dialects.postgresql import ARRAY, array
from sqlalchemy.orm import Session

from castudy.api.schemas import ConceptRef, ItemHit
from castudy.concepts.citations import citation_keys
from castudy.db.models import Concept, Document, Item, ItemCitation, SourceItem
from castudy.library.query import concept_ref, summaries, summary_select

# Words that only introduce a citation; they stay out of the ranking words.
NOISE = frozenset(
    {
        "section",
        "sections",
        "sec",
        "s",
        "ind",
        "as",
        "sa",
        "standard",
        "standards",
        "rule",
        "rules",
        "act",
        "the",
        "of",
        "and",
        "or",
        "in",
        "on",
        "to",
        "for",
        "a",
        "an",
        "under",
    }
)
_WORD = re.compile(r"[A-Za-z][A-Za-z-]*")
PAPER_DEFAULTS = (4, 5, 1, 3)  # papers whose bare "section N" has a default Act


@dataclass
class Parsed:
    query: str
    keys: list[str]
    words: list[str]


def parse_query(query: str, paper: int | None = None) -> Parsed:
    papers = (paper,) if paper else (*PAPER_DEFAULTS, None)
    keys: set[str] = set()
    for p in papers:
        for act in ("2025", "1961"):
            keys |= citation_keys(query, paper=p, it_act=act)
    words = [w.lower() for w in _WORD.findall(query)]
    words = [w for w in words if w not in NOISE and len(w) > 1]
    if keys:  # a word that is part of a key ("Ind AS 115") is not a ranking word
        words = [w for w in words if not any(w == k.split(":")[0].lower() for k in keys)]
    return Parsed(query, sorted(keys), words)


RANK = "rank"


def search_items(db: Session, parsed: Parsed, paper: int | None, limit: int) -> list[ItemHit]:
    if not parsed.keys and not parsed.words:
        return []
    if parsed.keys:
        word_rank = (
            func.ts_rank(
                Item.search, func.websearch_to_tsquery("english", " or ".join(parsed.words))
            )
            if parsed.words
            else literal(0.0)
        )
        matched = (
            select(
                ItemCitation.item_id.label("item_id"),
                func.array_agg(ItemCitation.key).label("matched"),
            )
            .where(ItemCitation.key.in_(parsed.keys))
            .group_by(ItemCitation.item_id)
            .subquery()
        )
        stmt = select(
            Item.id,
            (func.cardinality(matched.c.matched) + word_rank).label(RANK),
            matched.c.matched,
        ).join(matched, matched.c.item_id == Item.id)
    else:
        ts_query = func.websearch_to_tsquery("english", parsed.query)
        stmt = select(
            Item.id,
            func.ts_rank(Item.search, ts_query).label(RANK),
            cast(array([]), ARRAY(Text)),
        ).where(Item.search.op("@@")(ts_query))
    stmt = stmt.where(Item.status == "published")
    if paper:
        stmt = (
            stmt.join(Document, Document.id == Item.document_id)
            .join(SourceItem, SourceItem.id == Document.source_item_id)
            .where(SourceItem.paper == paper)
        )
    rows = db.execute(stmt.order_by(desc(literal_column(RANK)), Item.id).limit(limit)).all()
    if not rows:
        return []
    by_id = {
        s.id: s for s in summaries(db, summary_select().where(Item.id.in_([r[0] for r in rows])))
    }
    return [
        ItemHit(item=by_id[item_id], rank=float(rank), matched_keys=sorted(keys))
        for item_id, rank, keys in rows
    ]


def search_concepts(db: Session, parsed: Parsed, paper: int | None, limit: int) -> list[ConceptRef]:
    terms = [w for w in parsed.words if len(w) >= 3]
    if not terms and parsed.keys:
        return _concepts_by_key(db, parsed.keys, paper, limit)
    if not terms:
        terms = [parsed.query.strip()]
    stmt = select(Concept)
    for term in terms:
        stmt = stmt.where(Concept.title.ilike(f"%{term}%"))
    if paper:
        stmt = stmt.where(Concept.paper == paper)
    stmt = stmt.order_by(Concept.depth, Concept.paper, Concept.path).limit(limit)
    return [concept_ref(c) for c in db.scalars(stmt)]


def _concepts_by_key(
    db: Session, keys: list[str], paper: int | None, limit: int
) -> list[ConceptRef]:
    """Concepts whose title cites one of `keys` ("Ind AS 115"), read by the same key parser.

    Titles are narrowed in SQL by each key's number ("115"), then parsed with the title's paper.
    """
    numbers = {key.split(":", 1)[1] for key in keys}
    stmt = select(Concept).where(or_(*(Concept.title.ilike(f"%{n}%") for n in numbers)))
    if paper:
        stmt = stmt.where(Concept.paper == paper)
    stmt = stmt.order_by(Concept.depth, Concept.paper, Concept.path)
    wanted = set(keys)
    hits = [c for c in db.scalars(stmt) if citation_keys(c.title, paper=c.paper) & wanted]
    return [concept_ref(c) for c in hits[:limit]]
