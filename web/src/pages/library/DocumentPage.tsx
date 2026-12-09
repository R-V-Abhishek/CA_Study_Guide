import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { practiceHref, sourcePageHref } from "../../lib/links";
import { Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { ItemRows } from "./ItemRows";
import { LinksList } from "./LinksList";
import { categoryLabel } from "./labels";

export function DocumentPage() {
  const id = Number(useParams().id);
  const doc = useQuery({
    queryKey: keys.document(id),
    queryFn: () =>
      unwrap(api.GET("/api/documents/{document_id}", { params: { path: { document_id: id } } })),
    enabled: Number.isInteger(id),
  });
  if (doc.isPending && Number.isInteger(id))
    return (
      <Page title="Document">
        <Skeleton label="Loading document" variant="rows" />
      </Page>
    );
  if (doc.isError || !doc.data)
    return (
      <Page title="Document">
        <ProblemMessage
          error={doc.error ?? new Error("Not a document")}
          onRetry={() => void doc.refetch()}
        />
      </Page>
    );
  const d = doc.data;
  return (
    <Page
      title={d.title}
      margin={[d.paper ? `Paper ${d.paper}` : null, d.attempt].filter(Boolean).join(", ")}
      context={`${categoryLabel(d.category)}, ${d.page_count} pages, ${d.items} items`}
      actions={
        <>
          <Link to={sourcePageHref(d.id, 1)}>Read the source pages</Link>
          <Link to={practiceHref({ document: d.id })}>Practise this document</Link>
          <Link to="/library/documents">All documents</Link>
        </>
      }
    >
      {d.links.length > 0 && (
        <Panel title="Corrigenda and updates">
          <LinksList links={d.links} />
        </Panel>
      )}
      <Panel title="Items">
        <ItemRows filters={{ document: d.id }} label="items" />
      </Panel>
    </Page>
  );
}
