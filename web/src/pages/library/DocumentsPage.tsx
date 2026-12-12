import { useQuery } from "@tanstack/react-query";
import { useSearchParams, Link } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { documentHref } from "../../lib/links";
import {
  Button,
  EmptyState,
  Page,
  Panel,
  ProblemMessage,
  SelectField,
  Skeleton,
  Table,
  TextField,
} from "../../ui";
import { formatNumber } from "../../lib/format";
import { attemptLabel } from "../practice/practiceLogic";
import { categoryLabel, PAPERS } from "./labels";

export function DocumentsPage() {
  const [params, setParams] = useSearchParams();
  const category = params.get("category") ?? "";
  const paper = params.get("paper") ?? "";
  const attempt = params.get("attempt") ?? "";
  const set = (name: string, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(name, value);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  const status = useQuery({
    queryKey: keys.status(),
    queryFn: () => unwrap(api.GET("/api/status")),
  });
  const categories = Object.keys(status.data?.documents ?? {}).sort();
  const filters = { category, paper, attempt };
  const list = useCursorList(keys.documents(filters), (cursor) =>
    unwrap(
      api.GET("/api/documents", {
        params: {
          query: {
            category: category || null,
            paper: paper ? Number(paper) : null,
            attempt: attempt.trim() || null,
            cursor: cursor ?? null,
            limit: 50,
          },
        },
      }),
    ),
  );
  return (
    <Page
      title="Documents"
      context="The source files behind the library."
      actions={<Link to="/library">Back to the Library</Link>}
    >
      <div className="filters">
        <SelectField
          label="Category"
          name="category"
          value={category}
          options={[
            { value: "", label: "All categories" },
            ...categories.map((c) => ({ value: c, label: categoryLabel(c) })),
          ]}
          onChange={(value) => set("category", value)}
        />
        <SelectField
          label="Paper"
          name="paper"
          value={paper}
          options={[
            { value: "", label: "All papers" },
            ...PAPERS.map((n) => ({ value: String(n), label: `Paper ${n}` })),
          ]}
          onChange={(value) => set("paper", value)}
        />
        <TextField
          label="Attempt"
          name="attempt"
          value={attempt}
          placeholder="2026-11"
          onChange={(value) => set("attempt", value)}
        />
      </div>
      <Panel title="Documents" aside={list.isPending ? undefined : `${list.items.length} shown`}>
        {list.isPending && <Skeleton label="Loading documents" variant="rows" />}
        {list.error !== null && <ProblemMessage error={list.error} onRetry={list.refetch} />}
        {!list.isPending && list.error === null && list.items.length === 0 && (
          <EmptyState title="No documents match these filters" />
        )}
        {list.items.length > 0 && (
          <Table
            caption="Documents"
            captionHidden
            columns={[
              { key: "document", header: "Document" },
              { key: "kind", header: "Kind" },
              { key: "paper", header: "Paper" },
              { key: "attempt", header: "Attempt" },
              { key: "items", header: "Items", align: "end" },
              { key: "pages", header: "Pages", align: "end" },
            ]}
            rows={list.items.map((doc) => ({
              key: doc.id,
              cells: {
                document: <Link to={documentHref(doc.id)}>{doc.title}</Link>,
                kind: categoryLabel(doc.category),
                paper: doc.paper ? `Paper ${doc.paper}` : "",
                attempt: doc.attempt ? attemptLabel(doc.attempt) : "",
                items: formatNumber(doc.items),
                pages: formatNumber(doc.page_count),
              },
            }))}
          />
        )}
        {list.hasMore && (
          <Button busy={list.isFetchingMore} onClick={list.loadMore}>
            Show more documents
          </Button>
        )}
      </Panel>
    </Page>
  );
}
