import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { useSheetList } from "../../api/sheets";
import { displayTitle, formatDate, formatNumber } from "../../lib/format";
import { reviseHref, sheetHref } from "../../lib/links";
import { EmptyState, Page, Panel, ProblemMessage, Skeleton, Table } from "../../ui";

const STATUS: Record<string, string> = {
  published: "Published",
  withdrawn: "Withdrawn",
  verified: "Verified",
  checked: "Checked",
  draft: "Draft",
};

function Units({ paper }: { paper: number }) {
  const sheets = useSheetList(paper);
  if (sheets.isPending) return <Skeleton label="Loading sheets" variant="rows" />;
  if (sheets.isError)
    return <ProblemMessage error={sheets.error} onRetry={() => void sheets.refetch()} />;
  return (
    <Table
      caption={`Revision sheets for paper ${paper}`}
      captionHidden
      columns={[
        { key: "unit", header: "Unit" },
        { key: "status", header: "Status" },
        { key: "exam", header: "Asked in the exam" },
        { key: "blocks", header: "Blocks", align: "end" },
        { key: "updated", header: "Updated", align: "end" },
      ]}
      empty={
        <EmptyState title="No sheets for this paper yet">
          Sheets appear here once they are drafted, checked and published.
        </EmptyState>
      }
      rows={sheets.data.entries.map((entry) => ({
        key: entry.id,
        cells: {
          unit: (
            <>
              <Link to={sheetHref(entry.id)}>{displayTitle(entry.title)}</Link>
              <br />
              <span className="text-secondary">{entry.concept.path}</span>
            </>
          ),
          status: STATUS[entry.status] ?? entry.status,
          exam:
            entry.exam_attempts > 0
              ? `${entry.exam_attempts} ${entry.exam_attempts === 1 ? "attempt" : "attempts"}, ${formatNumber(entry.exam_marks)} marks`
              : "Not asked",
          blocks: formatNumber(entry.blocks),
          updated: formatDate(entry.updated_at),
        },
      }))}
    />
  );
}

/** `/revise`: the papers, then each paper's units with their status and exam frequency. */
export function ReviseHome() {
  const [params] = useSearchParams();
  const papers = useQuery({
    queryKey: keys.papers(),
    queryFn: () => unwrap(api.GET("/api/papers")),
  });
  const requested = Number(params.get("paper"));
  const chosen = papers.data?.find((p) => p.paper === requested) ?? papers.data?.[0] ?? null;
  return (
    <Page
      title="Revise"
      context="One short summary for each study unit, drafted from its own pages and labelled as drafted. Every block cites the page it comes from."
    >
      {papers.isPending && <Skeleton label="Loading papers" variant="rows" />}
      {papers.isError && (
        <ProblemMessage error={papers.error} onRetry={() => void papers.refetch()} />
      )}
      {papers.data && chosen && (
        <>
          <nav className="sheet-chips" aria-label="Papers">
            {papers.data.map((p) => (
              <Link
                key={p.paper}
                className="chip"
                to={reviseHref(p.paper)}
                {...(p.paper === chosen.paper ? { "aria-current": "true" as const } : {})}
              >
                Paper {p.paper}
              </Link>
            ))}
          </nav>
          <Panel title={`Paper ${chosen.paper}: ${chosen.title}`}>
            <Units paper={chosen.paper} />
          </Panel>
        </>
      )}
    </Page>
  );
}
