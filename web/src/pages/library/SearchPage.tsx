import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { conceptHref } from "../../lib/links";
import { EmptyState, MarginRow, Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { ItemRow } from "./ItemRows";
import { SearchForm } from "./SearchForm";
import { apiQuery } from "./searchQuery";

export function SearchPage() {
  const q = (useSearchParams()[0].get("q") ?? "").trim();
  const result = useQuery({
    queryKey: keys.search(apiQuery(q)),
    queryFn: () =>
      unwrap(api.GET("/api/search", { params: { query: { q: apiQuery(q), limit: 20 } } })),
    enabled: q.length > 0,
  });
  return (
    <Page
      title="Search"
      context={q ? `Results for "${q}"` : "Search concepts and questions."}
      actions={<Link to="/library">Back to the Library</Link>}
    >
      <SearchForm key={q} initial={q} />
      {q === "" && <EmptyState title="Type a word or a section to search" />}
      {q !== "" && result.isPending && <Skeleton label="Searching" variant="rows" />}
      {result.isError && (
        <ProblemMessage error={result.error} onRetry={() => void result.refetch()} />
      )}
      {result.data && (
        <>
          {result.data.keys.length > 0 && (
            <p className="page-context">
              Matched keys:{" "}
              {result.data.keys.map((key) => (
                <span key={key} className="key-chip">
                  {key}
                </span>
              ))}
            </p>
          )}
          <Panel title="Concepts" aside={`${result.data.concepts.length} found`}>
            {result.data.concepts.length === 0 && <EmptyState title="No concepts match" />}
            {result.data.concepts.map((concept) => (
              <MarginRow key={concept.id} note={concept.path}>
                <Link to={conceptHref(concept.id)}>{concept.title}</Link>{" "}
                <span className="item-row-concept">Paper {concept.paper}</span>
              </MarginRow>
            ))}
          </Panel>
          <Panel title="Questions" aside={`${result.data.items.length} found`}>
            {result.data.items.length === 0 && <EmptyState title="No questions match" />}
            {result.data.items.map((hit) => (
              <ItemRow
                key={hit.item.id}
                item={hit.item}
                showDocument
                matchedKeys={hit.matched_keys}
              />
            ))}
          </Panel>
        </>
      )}
    </Page>
  );
}
