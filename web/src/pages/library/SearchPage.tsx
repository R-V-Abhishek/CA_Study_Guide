import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { displayTitle } from "../../lib/format";
import { conceptHref } from "../../lib/links";
import { EmptyState, Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { ItemRow } from "./ItemRows";
import { SearchForm } from "./SearchForm";
import { apiQuery, matchedCitations } from "./searchQuery";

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
          {matchedCitations(result.data).length > 0 && (
            <p className="page-context">
              Found by citation: {matchedCitations(result.data).join("; ")}
            </p>
          )}
          <Panel title="Concepts" aside={`${result.data.concepts.length} found`}>
            {result.data.concepts.length === 0 && <EmptyState title="No concepts match" />}
            {result.data.concepts.map((concept) => (
              <div key={concept.id} className="search-hit margin-row">
                <div className="margin-cell">Paper {concept.paper}</div>
                <div className="margin-content">
                  <Link to={conceptHref(concept.id)}>{displayTitle(concept.title)}</Link>
                </div>
              </div>
            ))}
          </Panel>
          <Panel title="Questions" aside={`${result.data.items.length} found`}>
            {result.data.items.length === 0 && <EmptyState title="No questions match" />}
            {result.data.items.map((hit) => (
              <ItemRow key={hit.item.id} item={hit.item} showDocument />
            ))}
          </Panel>
        </>
      )}
    </Page>
  );
}
