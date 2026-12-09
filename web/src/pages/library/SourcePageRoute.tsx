import { useQueries, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { SourcePage } from "../../features";
import { documentHref, sourcePageHref } from "../../lib/links";
import { Button, EmptyState, Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { ItemRow, type RowItem } from "./ItemRows";

/** `/library/documents/:id/pages/:page`: one rendered page and the items that sit on it. */
export function SourcePageRoute() {
  const params = useParams();
  const id = Number(params.id);
  const page = Number(params.page);
  const navigate = useNavigate();
  const valid = Number.isInteger(id) && Number.isInteger(page) && page >= 1;
  const doc = useQuery({
    queryKey: keys.document(id),
    queryFn: () =>
      unwrap(api.GET("/api/documents/{document_id}", { params: { path: { document_id: id } } })),
    enabled: valid,
  });
  // The API has no page filter and ItemSummary no page span, so a document's items are listed
  // and (when there are few enough) their details fetched to find those on this page.
  const items = useQuery({
    queryKey: keys.items({ document: id, all: true }),
    queryFn: () =>
      unwrap(api.GET("/api/items", { params: { query: { document: id, limit: 200 } } })),
    enabled: valid,
  });
  if (!valid)
    return (
      <Page title="Source page">
        <EmptyState title="Not a page address" />
      </Page>
    );
  if (doc.isPending)
    return (
      <Page title="Source page">
        <Skeleton label="Loading document" variant="rows" />
      </Page>
    );
  if (doc.isError)
    return (
      <Page title="Source page">
        <ProblemMessage error={doc.error} onRetry={() => void doc.refetch()} />
      </Page>
    );
  const d = doc.data;
  if (page > d.page_count)
    return (
      <Page title={d.title}>
        <EmptyState
          title={`${d.title} has ${d.page_count} pages`}
          action={<Link to={sourcePageHref(d.id, d.page_count)}>Go to the last page</Link>}
        />
      </Page>
    );
  const go = (n: number) => void navigate(sourcePageHref(d.id, n));
  return (
    <Page
      title={d.title}
      context={`Page ${page} of ${d.page_count}`}
      actions={<Link to={documentHref(d.id)}>Back to the document</Link>}
    >
      <nav className="page-nav" aria-label="Source page navigation">
        <Button size="sm" disabled={page <= 1} onClick={() => go(page - 1)}>
          Previous page
        </Button>
        <span className="page-nav-where">
          Page {page} of {d.page_count}
        </span>
        <Button size="sm" disabled={page >= d.page_count} onClick={() => go(page + 1)}>
          Next page
        </Button>
      </nav>
      <SourcePage
        documentId={d.id}
        page={page}
        pageCount={d.page_count}
        label={`Source page ${page} of ${d.title}`}
      />
      <Panel title="Items on this page">
        {items.isPending && <Skeleton label="Loading items" />}
        {items.data && (
          <ItemsOnPage
            items={items.data.items}
            page={page}
            more={items.data.next_cursor !== null}
          />
        )}
      </Panel>
    </Page>
  );
}

const DETAIL_LIMIT = 60;

function ItemsOnPage({ items, page, more }: { items: RowItem[]; page: number; more: boolean }) {
  const small = !more && items.length <= DETAIL_LIMIT;
  const details = useQueries({
    queries: items.map((item) => ({
      queryKey: keys.item(item.id),
      queryFn: () =>
        unwrap(api.GET("/api/items/{item_id}", { params: { path: { item_id: item.id } } })),
      enabled: small,
    })),
  });
  if (!small)
    return (
      <EmptyState title="Too many items to place by page">
        Open the document to see its items; each opens beside its own source page.
      </EmptyState>
    );
  if (details.some((d) => d.isPending)) return <Skeleton label="Loading items" />;
  const here = items.filter((_, i) => {
    const span = details[i]?.data?.pages;
    return span !== undefined && span.start <= page && page <= span.end;
  });
  if (here.length === 0) return <EmptyState title="No items start on this page" />;
  return (
    <>
      {here.map((item) => (
        <ItemRow key={item.id} item={item} />
      ))}
    </>
  );
}
