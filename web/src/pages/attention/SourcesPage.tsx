import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { formatDateTime, formatNumber } from "../../lib/format";
import { EmptyState, Page, Panel, ProblemMessage, Skeleton, Table } from "../../ui";
import { categoryLabel } from "../library/labels";

type Cell = Schemas["CompletenessCell"];

const STATE_TEXT: Record<Cell["state"], string> = {
  ok: "ok",
  partial: "partial",
  missing: "missing",
  not_published: "not yet published",
};

function CellText({ cell }: { cell: Cell }) {
  const counts = cell.discovered !== null ? ` ${cell.have ?? 0}/${cell.discovered}` : "";
  return (
    <span className={`cell-${cell.state}`}>
      {STATE_TEXT[cell.state]}
      {counts}
    </span>
  );
}

function Matrix({ category, cells }: { category: string; cells: Cell[] }) {
  const rows = [...new Set(cells.map((c) => c.row))];
  const columns = [...new Set(cells.map((c) => c.column))];
  return (
    <Table
      caption={`${categoryLabel(category)} completeness`}
      columns={[
        { key: "row", header: "Paper or group" },
        ...columns.map((column) => ({ key: `c:${column}`, header: column })),
      ]}
      rows={rows.map((row) => ({
        key: row,
        cells: {
          row,
          ...Object.fromEntries(
            columns.map((column) => {
              const cell = cells.find((c) => c.row === row && c.column === column);
              return [`c:${column}`, cell ? <CellText cell={cell} /> : ""];
            }),
          ),
        },
      }))}
    />
  );
}

function counts(title: string, values: Record<string, number>) {
  return Object.entries(values).map(([name, n]) => ({
    key: `${title}-${name}`,
    cells: { what: `${title}: ${categoryLabel(name)}`, count: formatNumber(n) },
  }));
}

export function SourcesPage() {
  const status = useQuery({
    queryKey: keys.status(),
    queryFn: () => unwrap(api.GET("/api/status")),
  });
  if (status.isPending)
    return (
      <Page title="Sources">
        <Skeleton label="Loading status" variant="rows" />
      </Page>
    );
  if (status.isError)
    return (
      <Page title="Sources">
        <ProblemMessage error={status.error} onRetry={() => void status.refetch()} />
      </Page>
    );
  const s = status.data;
  const byCategory = new Map<string, Cell[]>();
  for (const cell of s.completeness)
    byCategory.set(cell.category, [...(byCategory.get(cell.category) ?? []), cell]);
  return (
    <Page
      title="Sources"
      context="What has been ingested, how recent runs went, and what is still missing."
      actions={<Link to="/attention">Back to Attention</Link>}
    >
      <Panel title="Counts">
        <Table
          caption="Ingest counts"
          captionHidden
          columns={[
            { key: "what", header: "What" },
            { key: "count", header: "Count", align: "end" },
          ]}
          rows={[
            ...counts("Documents", s.documents),
            ...counts("Items", s.items),
            ...counts("Concepts", s.concepts),
            ...counts("Needs attention", s.attention),
          ]}
        />
      </Panel>
      <Panel title="Completeness">
        {byCategory.size === 0 && <EmptyState title="No completeness data yet" />}
        {[...byCategory].map(([category, cells]) => (
          <Matrix key={category} category={category} cells={cells} />
        ))}
      </Panel>
      <Panel title="Recent runs">
        <Table
          caption="Recent ingest runs"
          captionHidden
          empty="No runs yet."
          columns={[
            { key: "id", header: "Run" },
            { key: "trigger", header: "Started by" },
            { key: "status", header: "Status" },
            { key: "started", header: "Started" },
            { key: "finished", header: "Finished" },
          ]}
          rows={s.runs.map((run) => ({
            key: run.id,
            cells: {
              id: run.id,
              trigger: run.trigger,
              status: run.status,
              started: formatDateTime(run.started_at),
              finished: run.finished_at ? formatDateTime(run.finished_at) : "still running",
            },
          }))}
        />
      </Panel>
    </Page>
  );
}
