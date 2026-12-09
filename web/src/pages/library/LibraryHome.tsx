import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { ConceptTree } from "../../features";
import { formatNumber } from "../../lib/format";
import { Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { SearchForm } from "./SearchForm";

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
        <Panel
          key={paper.paper}
          title={`Paper ${paper.paper}: ${paper.title}`}
          margin={`Paper ${paper.paper}`}
          aside={`${formatNumber(paper.chapters)} chapters, ${formatNumber(paper.items)} items`}
        >
          <ConceptTree paper={paper.paper} label={`Paper ${paper.paper} chapters`} />
        </Panel>
      ))}
    </Page>
  );
}
