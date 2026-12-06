"""Library, reader, search and ingest status (lane A). Signatures are frozen (L0)."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from castudy.api.deps import AppSettings, CurrentAccount, Db
from castudy.api.pagination import DEFAULT_LIMIT, Cursor, Limit
from castudy.api.problems import not_implemented
from castudy.api.schemas import (
    ConceptDetail,
    ConceptTree,
    DocumentDetail,
    DocumentList,
    IngestStatus,
    ItemDetail,
    ItemKind,
    ItemList,
    Paper,
    SearchResult,
)

router = APIRouter(tags=["library"])

PaperNo = Annotated[int, Query(ge=1, le=6)]


@router.get("/papers", response_model=list[Paper])
def list_papers(db: Db, account: CurrentAccount) -> list[Paper]:
    raise not_implemented()


@router.get("/concepts/tree", response_model=ConceptTree)
def concept_tree(paper: PaperNo, db: Db, account: CurrentAccount) -> ConceptTree:
    """One paper's tree with weightage, item counts and the account's progress per pass."""
    raise not_implemented()


@router.get("/concepts/{concept_id}", response_model=ConceptDetail)
def concept_detail(concept_id: int, db: Db, account: CurrentAccount) -> ConceptDetail:
    raise not_implemented()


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
    raise not_implemented()


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def document_detail(document_id: int, db: Db, account: CurrentAccount) -> DocumentDetail:
    raise not_implemented()


@router.get(
    "/documents/{document_id}/pages/{page_no}",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "The rendered page (150 dpi)"}},
)
def document_page(
    document_id: int, page_no: int, db: Db, account: CurrentAccount, settings: AppSettings
) -> Response:
    raise not_implemented()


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
    raise not_implemented()


@router.get("/items/{item_id}", response_model=ItemDetail)
def item_detail(item_id: int, db: Db, account: CurrentAccount) -> ItemDetail:
    raise not_implemented()


@router.get("/search", response_model=SearchResult)
def search(
    db: Db,
    account: CurrentAccount,
    q: Annotated[str, Query(min_length=1)],
    paper: Annotated[int | None, Query(ge=1, le=6)] = None,
    limit: Limit = 20,
) -> SearchResult:
    """Citation keys in the query filter (e.g. "section 194J", "Ind AS 115"); words rank."""
    raise not_implemented()


@router.get("/status", response_model=IngestStatus)
def ingest_status(db: Db, account: CurrentAccount) -> IngestStatus:
    raise not_implemented()
