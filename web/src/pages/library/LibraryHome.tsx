import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { ConceptTree } from "../../features";
import { reviseHref, topicsHref } from "../../lib/links";
import { Page, ProblemMessage, Skeleton } from "../../ui";

/** `/library`: the papers, and the chosen paper's chapters. */
export function LibraryHome() {
  const [params] = useSearchParams();
  const papers = useQuery({
    queryKey: keys.papers(),
    queryFn: () => unwrap(api.GET("/api/papers")),
  });
  const asked = Number(params.get("paper"));
  const chosen = papers.data?.find((p) => p.paper === asked) ?? papers.data?.[0];
  return (
    <Page
      title="Study"
      actions={
        <nav className="view-links" aria-label="Study tools">
          <Link to={reviseHref()}>Summaries</Link>
          <Link to="/library/documents">Documents</Link>
          <Link to={topicsHref()}>Mark topics</Link>
        </nav>
      }
    >
      {papers.isPending && <Skeleton label="Loading papers" variant="rows" />}
      {papers.isError && (
        <ProblemMessage error={papers.error} onRetry={() => void papers.refetch()} />
      )}
      {papers.data && chosen && (
        <div className="chapter">
          <nav aria-label="Papers">
            <ul className="topic-list">
              {papers.data.map((p) => (
                <li key={p.paper}>
                  <Link
                    to={`/library?paper=${p.paper}`}
                    aria-current={p === chosen ? "true" : undefined}
                  >
                    <span className="topic-tick">{p.paper}</span>
                    <span>{p.title}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <div className="column">
            <h2 className="sr-only">
              Paper {chosen.paper}: {chosen.title}
            </h2>
            <ConceptTree
              key={chosen.paper}
              paper={chosen.paper}
              openModules
              label={`Paper ${chosen.paper} chapters`}
            />
          </div>
        </div>
      )}
    </Page>
  );
}
