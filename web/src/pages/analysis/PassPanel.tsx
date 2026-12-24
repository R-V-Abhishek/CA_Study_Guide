import { useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { formatNumber } from "../../lib/format";
import {
  EmptyState,
  MarginRow,
  PASS_LABELS,
  Panel,
  ProblemMessage,
  Skeleton,
  Table,
  TextLink,
} from "../../ui";
import { SETTINGS_PATH, useStudySettings } from "../plan/shared";

type Progress = Schemas["Progress"];

const PASS_COLUMNS = [1, 2, 3, 4] as const;

function ProgressLines({ progress, papers }: { progress: Progress; papers: number[] }) {
  const shown = progress.papers.filter((p) => papers.includes(p.paper));
  if (shown.length === 0) {
    return (
      <EmptyState title="No papers selected.">
        Choose your papers in <TextLink to={SETTINGS_PATH}>Settings</TextLink>.
      </EmptyState>
    );
  }
  return (
    <MarginRow>
      <Table
        caption="Topics studied in each pass, and pages read, by paper"
        columns={[
          { key: "paper", header: "Paper" },
          ...PASS_COLUMNS.map((pass) => ({
            key: `pass${pass}` as const,
            header: PASS_LABELS[pass],
            align: "end" as const,
          })),
          { key: "pages", header: "Pages read", align: "end" as const },
        ]}
        rows={shown.map((paper) => ({
          key: paper.paper,
          cells: {
            paper: `Paper ${paper.paper}`,
            ...Object.fromEntries(
              PASS_COLUMNS.map((no) => {
                const pass = paper.passes.find((p) => p.pass_no === no);
                return [
                  `pass${no}`,
                  pass ? `${formatNumber(pass.done)} of ${formatNumber(pass.total)} topics` : "",
                ];
              }),
            ),
            pages:
              paper.pages_total === 0
                ? "cited by section, no page count"
                : `${formatNumber(paper.pages_done)} of ${formatNumber(paper.pages_total)} pages`,
          } as Record<"paper" | "pass1" | "pass2" | "pass3" | "pass4" | "pages", string>,
        }))}
      />
    </MarginRow>
  );
}

/** Topics studied in each pass and pages read, by paper: the detail behind the bars. */
export function PassPanel() {
  const progress = useQuery({
    queryKey: keys.progress(),
    queryFn: () => unwrap(api.GET("/api/progress")),
  });
  const settings = useStudySettings();
  return (
    <Panel title="Topics studied">
      {progress.isPending || settings.isPending ? (
        <Skeleton label="Loading progress" variant="rows" lines={2} />
      ) : progress.isError || settings.isError ? (
        <ProblemMessage
          error={progress.error ?? settings.error}
          onRetry={() => {
            void progress.refetch();
            void settings.refetch();
          }}
        />
      ) : (
        <ProgressLines progress={progress.data} papers={settings.data.papers} />
      )}
    </Panel>
  );
}
