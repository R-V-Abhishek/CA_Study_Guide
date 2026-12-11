import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { ConceptTree } from "../../features";
import { Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { paperLine } from "./paperLine";
import { SearchForm } from "./SearchForm";

type PaperSummary = Schemas["Paper"];

/** One paper's tree under a line that counts what the tree lists. */
function PaperPanel({ paper }: { paper: PaperSummary }) {
  // The same query as the tree below, so it is fetched once.
  const tree = useQuery({
    queryKey: keys.conceptTree(paper.paper),
    queryFn: () =>
      unwrap(api.GET("/api/concepts/tree", { params: { query: { paper: paper.paper } } })),
  });
  return (
    <Panel
      title={`Paper ${paper.paper}: ${paper.title}`}
      aside={tree.data ? paperLine(tree.data.nodes, paper.items) : undefined}
    >
      <ConceptTree paper={paper.paper} label={`Paper ${paper.paper} chapters`} />
    </Panel>
  );
}

export function LibraryHome() {
  const papers = useQuery({
    queryKey: keys.papers(),
    queryFn: () => unwrap(api.GET("/api/papers")),
  });
  return (
    <Page
      title="Library"
      context="Every paper's chapters and topics, and the questions filed under them."
      actions={<Link to="/library/documents">All documents</Link>}
    >
      <SearchForm />
      {papers.isPending && <Skeleton label="Loading papers" variant="rows" />}
      {papers.isError && (
        <ProblemMessage error={papers.error} onRetry={() => void papers.refetch()} />
      )}
      {papers.data?.map((paper) => (
        <PaperPanel key={paper.paper} paper={paper} />
      ))}
    </Page>
  );
}
