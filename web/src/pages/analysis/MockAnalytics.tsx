import type { Schemas } from "../../api/client";
import { displayTitle, formatNumber } from "../../lib/format";
import { conceptHref } from "../../lib/links";
import { Panel, Table, TextLink } from "../../ui";
import { AnalysisLoaded } from "./AnalysisLoaded";
import { marksText, minutesText } from "./analysisLogic";
import { useMockAnalysis } from "./queries";

type MockAnalysis = Schemas["MockAnalysis"];

/** Whole seconds per mark over the budget: "over", "within", or "" when untimed. */
function paceVerdict(data: MockAnalysis): string {
  if (data.minutes_per_mark === null) return "";
  return data.minutes_per_mark > data.budget_minutes_per_mark
    ? "over the budget"
    : "within the budget";
}

/** Analysis 12 for one finished mock: score by slot and chapter, and time per mark. */
export function MockAnalyticsBody({ data }: { data: MockAnalysis }) {
  return (
    <>
      <p>
        {data.minutes_per_mark === null ? (
          "No answer times were recorded for this mock."
        ) : (
          <>
            <strong>{formatNumber(data.minutes_per_mark, 2)} min per mark</strong> against a budget
            of {formatNumber(data.budget_minutes_per_mark, 1)} ({paceVerdict(data)}).
            {data.seconds !== null && ` Total time ${minutesText(data.seconds)} min.`}
          </>
        )}
      </p>
      <h3 className="analysis-sub">By question</h3>
      <Table
        caption="Score and time by question"
        columns={[
          { key: "number", header: "Question" },
          { key: "scored", header: "Scored", align: "end" },
          { key: "time", header: "Minutes taken", align: "end" },
          { key: "budget", header: "Budget (minutes)", align: "end" },
        ]}
        rows={data.slots.map((s) => ({
          key: s.number,
          cells: {
            number: s.number,
            scored: `${marksText(s.scored)} of ${marksText(s.marks)}`,
            time: minutesText(s.seconds),
            budget: minutesText(s.budget_seconds),
          },
        }))}
        empty="No questions."
      />
      <h3 className="analysis-sub">By chapter</h3>
      <Table
        caption="Score by chapter"
        columns={[
          { key: "chapter", header: "Chapter" },
          { key: "scored", header: "Scored", align: "end" },
        ]}
        rows={data.chapters.map((c, i) => ({
          key: c.chapter?.id ?? `none-${i}`,
          cells: {
            chapter: c.chapter ? (
              <TextLink to={conceptHref(c.chapter.id)}>{displayTitle(c.chapter.title)}</TextLink>
            ) : (
              <span className="text-secondary">Not attributed to a chapter</span>
            ),
            scored: `${marksText(c.scored)} of ${marksText(c.marks)}`,
          },
        }))}
        empty="No chapters."
      />
    </>
  );
}

/** The analytics panel on a finished mock's result; quiet when the analysis is not built. */
export function MockAnalytics({ mockId }: { mockId: number }) {
  const query = useMockAnalysis(mockId);
  return (
    <Panel title="Pace and chapters">
      <AnalysisLoaded query={query} label="Loading mock analytics">
        {(data) => <MockAnalyticsBody data={data} />}
      </AnalysisLoaded>
    </Panel>
  );
}
