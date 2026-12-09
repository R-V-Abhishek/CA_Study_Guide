"""Library, reader, search and ingest status (lane A). Signatures are frozen (L0)."""

from typing import Annotated

import pymupdf
from fastapi import APIRouter, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from castudy.acquire.report import build_report, completeness_cells
from castudy.api.deps import AppSettings, CurrentAccount, Db
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, encode_cursor
from castudy.api.problems import ApiError, not_found
from castudy.api.schemas import (
    BlockOut,
    CompletenessCell,
    ConceptDetail,
    ConceptTree,
    DocumentDetail,
    DocumentList,
    DocumentSummary,
    IngestStatus,
    ItemDetail,
    ItemKind,
    ItemList,
    Paper,
    RunOut,
    SearchResult,
    StudyMark,
    TagOut,
)
from castudy.db.models import (
    Concept,
    Corrigendum,
    Document,
    Flag,
    IngestRun,
    Item,
    ItemCitation,
    ItemConcept,
    Note,
    SourceItem,
    StudyLog,
)
from castudy.extract.render import render_page
from castudy.library import query as lib
from castudy.library import search as srch
from castudy.library.attention import attention_counts
from castudy.library.tree import load_paper_tree
from castudy.practice.blueprint import mockable_ids
from castudy.store.blob_store import BlobStore

router = APIRouter(tags=["library"])

PaperNo = Annotated[int, Query(ge=1, le=6)]


@router.get("/papers", response_model=list[Paper])
def list_papers(db: Db, account: CurrentAccount) -> list[Paper]:
    roots = db.scalars(select(Concept).where(Concept.depth == 0).order_by(Concept.paper)).all()
    chapters = dict(
        db.execute(
            select(Concept.paper, func.count())
            .where(Concept.kind == "chapter")
            .group_by(Concept.paper)
        ).all()
    )
    pages = dict(
        db.execute(
            select(Concept.paper, func.sum(Concept.page_end - Concept.page_start + 1))
            .where(Concept.kind == "chapter", Concept.page_start.is_not(None))
            .group_by(Concept.paper)
        ).all()
    )
    items = dict(
        db.execute(
            select(Concept.paper, func.count())
            .select_from(ItemConcept)
            .join(Concept, Concept.id == ItemConcept.concept_id)
            .join(Item, Item.id == ItemConcept.item_id)
            .where(ItemConcept.is_primary.is_(True), Item.status == "published")
            .group_by(Concept.paper)
        ).all()
    )
    return [
        Paper(
            paper=root.paper,
            title=root.title,
            concept_id=root.id,
            chapters=chapters.get(root.paper, 0),
            items=items.get(root.paper, 0),
            pages=int(pages.get(root.paper, 0) or 0),
        )
        for root in roots
    ]


@router.get("/concepts/tree", response_model=ConceptTree)
def concept_tree(paper: PaperNo, db: Db, account: CurrentAccount) -> ConceptTree:
    """One paper's tree with weightage, item counts and the account's progress per pass."""
    loaded = load_paper_tree(db, account.id, paper)
    if loaded is None:
        raise not_found("paper", paper)
    return ConceptTree(
        paper=paper, edition=loaded.edition, nodes=[loaded.nodes[i] for i in loaded.order]
    )


@router.get("/concepts/{concept_id}", response_model=ConceptDetail)
def concept_detail(concept_id: int, db: Db, account: CurrentAccount) -> ConceptDetail:
    row = lib.get_concept(db, concept_id)
    loaded = load_paper_tree(db, account.id, row.paper)
    assert loaded is not None
    node = loaded.nodes[concept_id]
    marks = db.scalars(
        select(StudyLog)
        .where(StudyLog.account_id == account.id, StudyLog.concept_id == concept_id)
        .order_by(StudyLog.pass_no)
    ).all()
    return ConceptDetail(
        **node.model_dump(),
        ancestors=[
            lib.concept_ref(loaded.rows[a]) for a in reversed(loaded.tree.ancestors(concept_id))
        ],
        children=[loaded.nodes[c] for c in loaded.tree.children.get(concept_id, [])],
        marks=[
            StudyMark(
                concept=lib.concept_ref(row),
                pass_no=m.pass_no,  # type: ignore[arg-type]
                day=m.day,
                via=m.via,  # type: ignore[arg-type]
                cascade_root_id=m.cascade_root_id,
            )
            for m in marks
        ],
        links=lib.links_for(db, Corrigendum.concept_id == concept_id),
    )


def _document_summaries(db: Db, rows: list[tuple[Document, SourceItem]]) -> list[DocumentSummary]:
    ids = [d.id for d, _ in rows]
    counts = dict(
        db.execute(
            select(Item.document_id, func.count())
            .where(Item.document_id.in_(ids), Item.status == "published")
            .group_by(Item.document_id)
        ).all()
    )
    mockable = mockable_ids(db, [d for d, _ in rows])
    return [
        DocumentSummary(
            **lib.document_ref(d, s).model_dump(),
            sha256=d.sha256,
            edition=s.edition,
            role=s.role,
            page_count=d.page_count,
            items=counts.get(d.id, 0),
            extract_status=d.extract_status,
            mockable=d.id in mockable,
        )
        for d, s in rows
    ]


@router.get("/documents", response_model=DocumentList)
def list_documents(
    db: Db,
    account: CurrentAccount,
    category: str | None = None,
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
    attempt: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
    mockable: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> DocumentList:
    stmt = (
        select(Document, SourceItem)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .order_by(Document.id)
    )
    if category:
        stmt = stmt.where(SourceItem.category == category)
    if paper:
        stmt = stmt.where(SourceItem.paper == paper)
    if attempt:
        stmt = stmt.where(SourceItem.attempt == attempt)
    if mockable is not None:
        candidates = db.scalars(select(Document).where(Document.max_marks.is_not(None))).all()
        ok = mockable_ids(db, list(candidates))
        stmt = stmt.where(Document.id.in_(ok) if mockable else Document.id.not_in(ok))
    position = decode_cursor(cursor)
    if position:
        stmt = stmt.where(Document.id > int(position[0]))
    found = [(d, s) for d, s in db.execute(stmt.limit(limit + 1))]
    more = len(found) > limit
    found = found[:limit]
    return DocumentList(
        items=_document_summaries(db, found),
        next_cursor=encode_cursor([found[-1][0].id]) if more else None,
    )


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def document_detail(document_id: int, db: Db, account: CurrentAccount) -> DocumentDetail:
    row = db.execute(
        select(Document, SourceItem)
        .join(SourceItem, SourceItem.id == Document.source_item_id)
        .where(Document.id == document_id)
    ).first()
    if row is None:
        raise not_found("document", document_id)
    document, source = row
    summary = _document_summaries(db, [(document, source)])[0]
    own_items = select(Item.id).where(Item.document_id == document_id)
    return DocumentDetail(
        **summary.model_dump(),
        source_url=source.url,
        max_marks=document.max_marks,
        links=lib.links_for(
            db, (Corrigendum.document_id == document_id) | Corrigendum.item_id.in_(own_items)
        ),
    )


@router.get(
    "/documents/{document_id}/pages/{page_no}",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "The rendered page (150 dpi)"}},
)
def document_page(
    document_id: int, page_no: int, db: Db, account: CurrentAccount, settings: AppSettings
) -> Response:
    document = db.get(Document, document_id)
    if document is None:
        raise not_found("document", document_id)
    if not 1 <= page_no <= document.page_count:
        raise not_found("page", f"{page_no} of document {document_id}")
    blob = BlobStore(settings.blob_root).path_for(document.sha256)
    if not blob.exists():
        raise ApiError(404, "blob_missing", f"the file of document {document_id} is not stored")
    try:
        png = render_page(blob, document.sha256, page_no, settings.cache_root)
    except (ValueError, RuntimeError, pymupdf.FileDataError) as exc:
        raise ApiError(404, "page_unavailable", str(exc)) from exc
    return Response(
        png.read_bytes(),
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.get("/items", response_model=ItemList)
def list_items(
    db: Db,
    account: CurrentAccount,
    concept: int | None = Query(None, description="Primary tag in this concept's subtree"),
    document: int | None = None,
    kind: ItemKind | None = None,
    status: str | None = Query(None, pattern="^(published|attention)$"),
    tag_status: str | None = Query(None, pattern="^(tagged|leftover)$"),
    outdated: bool | None = None,
    q: str | None = Query(None, description="Words and citation keys, as in /search"),
    top_level: bool = Query(False, description="Only items without a parent"),
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> ItemList:
    stmt = lib.summary_select().order_by(Item.id)
    if concept is not None:
        root = lib.get_concept(db, concept)
        other = aliased(Concept)
        in_subtree = (
            select(ItemConcept.item_id)
            .join(other, other.id == ItemConcept.concept_id)
            .where(ItemConcept.is_primary.is_(True), lib.subtree_filter(root, other))
        )
        stmt = stmt.where(Item.id.in_(in_subtree))
    if document is not None:
        stmt = stmt.where(Item.document_id == document)
    if kind:
        stmt = stmt.where(Item.kind == kind)
    if status:
        stmt = stmt.where(Item.status == status)
    if tag_status:
        stmt = stmt.where(Item.tag_status == tag_status)
    if outdated is not None:
        stmt = stmt.where(Item.outdated.is_(outdated))
    if top_level:
        stmt = stmt.where(Item.parent_item_id.is_(None))
    if q:
        parsed = srch.parse_query(q)
        stmt = stmt.where(Item.id.in_(_matching_items(parsed)))
    position = decode_cursor(cursor)
    if position:
        stmt = stmt.where(Item.id > int(position[0]))
    found = lib.summaries(db, stmt.limit(limit + 1))
    more = len(found) > limit
    found = found[:limit]
    return ItemList(items=found, next_cursor=encode_cursor([found[-1].id]) if more else None)


def _matching_items(parsed: srch.Parsed):  # type: ignore[no-untyped-def]
    """Item ids matching a parsed query (filter only; /search ranks)."""
    if parsed.keys:
        return select(ItemCitation.item_id).where(ItemCitation.key.in_(parsed.keys))
    tsq = func.websearch_to_tsquery("english", parsed.query)
    return select(Item.id).where(Item.search.op("@@")(tsq))


@router.get("/items/{item_id}", response_model=ItemDetail)
def item_detail(item_id: int, db: Db, account: CurrentAccount) -> ItemDetail:
    return build_item_detail(db, account.id, item_id)


def build_item_detail(db: Db, account_id: int, item_id: int) -> ItemDetail:
    summary = lib.get_summary(db, item_id)
    item = db.get_one(Item, item_id)
    answer_doc = item.answer_document_id or item.document_id
    refs = item.blocks.get("refs", [])
    qp = item.blocks.get("qp", {}).get("document_id")
    slots = {"primary": item.document_id, "answer": item.answer_document_id, "qp": qp}
    blocks = [
        BlockOut(document_id=slots[b["doc"]], page_no=b["page"], bbox=tuple(b["bbox"]))
        for b in refs
        if slots.get(b.get("doc")) is not None
    ]
    tags = db.execute(
        select(ItemConcept, Concept)
        .join(Concept, Concept.id == ItemConcept.concept_id)
        .where(ItemConcept.item_id == item_id)
        .order_by(
            ItemConcept.is_primary.desc(), ItemConcept.score.desc().nulls_last(), Concept.path
        )
    )
    return ItemDetail(
        **summary.model_dump(),
        question_text=item.question_text,
        answer_text=item.answer_text,
        mcq_options=item.mcq_options,
        mcq_key=item.mcq_key,
        pages=lib.page_span(item.document_id, item.page_start, item.page_end),
        answer_pages=(
            lib.page_span(answer_doc, item.answer_page_start, item.answer_page_end)
            if item.answer_page_start is not None and item.answer_page_end is not None
            else None
        ),
        blocks=blocks,
        children=lib.summaries(
            db, lib.summary_select().where(Item.parent_item_id == item_id).order_by(Item.ordinal)
        ),
        tags=[
            TagOut(
                concept=lib.concept_ref(concept),
                method=tag.method,  # type: ignore[arg-type]
                score=tag.score,
                primary=tag.is_primary,
                evidence=tag.evidence,
            )
            for tag, concept in tags
        ],
        tag_note=item.tag_note,
        outdated_reason=item.outdated_reason,
        links=lib.links_for(db, Corrigendum.item_id == item_id),
        open_flags=db.scalar(
            select(func.count()).where(
                Flag.item_id == item_id, Flag.account_id == account_id, Flag.resolved_at.is_(None)
            )
        )
        or 0,
        notes=db.scalar(
            select(func.count()).where(Note.item_id == item_id, Note.account_id == account_id)
        )
        or 0,
    )


@router.get("/search", response_model=SearchResult)
def search(
    db: Db,
    account: CurrentAccount,
    q: Annotated[str, Query(min_length=1)],
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
    limit: Limit = 20,
) -> SearchResult:
    """Citation keys in the query filter (e.g. "section 194J", "Ind AS 115"); words rank."""
    parsed = srch.parse_query(q, paper)
    return SearchResult(
        query=q,
        keys=parsed.keys,
        words=parsed.words,
        items=srch.search_items(db, parsed, paper, limit),
        concepts=srch.search_concepts(db, parsed, paper, limit),
    )


@router.get("/status", response_model=IngestStatus)
def ingest_status(db: Db, account: CurrentAccount) -> IngestStatus:
    documents = dict(
        db.execute(
            select(SourceItem.category, func.count())
            .select_from(Document)
            .join(SourceItem, SourceItem.id == Document.source_item_id)
            .group_by(SourceItem.category)
            .order_by(SourceItem.category)
        ).all()
    )
    items = {
        "published": func.count().filter(Item.status == "published"),
        "attention": func.count().filter(Item.status == "attention"),
        "tagged": func.count().filter(Item.tag_status == "tagged"),
        "leftover": func.count().filter(Item.tag_status == "leftover"),
        "outdated": func.count().filter(Item.outdated.is_(True)),
    }
    counts = db.execute(select(*[c.label(k) for k, c in items.items()])).mappings().one()
    concepts = dict(
        db.execute(
            select(Concept.paper, func.count()).group_by(Concept.paper).order_by(Concept.paper)
        ).all()
    )
    runs = db.scalars(select(IngestRun).order_by(IngestRun.id.desc()).limit(10)).all()
    return IngestStatus(
        documents=documents,
        items=dict(counts),
        concepts={f"P{paper}": n for paper, n in concepts.items()},
        attention=attention_counts(db, account.id),
        runs=[RunOut.model_validate(r, from_attributes=True) for r in runs],
        completeness=[CompletenessCell(**cell) for cell in completeness_cells(build_report(db))],
    )
