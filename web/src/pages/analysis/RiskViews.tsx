import type { Schemas } from "../../api/client";
import { displayTitle, formatNumber } from "../../lib/format";
import { analysisHref, conceptHref, practiceHref } from "../../lib/links";
import { EmptyState, MarginRow, Panel, Table, TextLink } from "../../ui";
import { AnalysisLoaded } from "./AnalysisLoaded";
import { HISTORY_NOTE, marksText, percentText } from "./analysisLogic";
import { useRisk } from "./queries";

type MarksAtRisk = Schemas["MarksAtRisk"];

/** How many chapters the Today card lists. */
export const CARD_SIZE = 4;

/** Analysis 11, in full: coverage by paper and every chapter by marks at risk. */
export function RiskList({ data }: { data: MarksAtRisk }) {
  return (
    <>
      <p>
        <strong>Rule.</strong> {data.mastery_rule}
      </p>
      <h3 className="analysis-sub">Coverage by paper</h3>
      <Table
        caption="Expected marks covered, by paper"
        columns={[
          { key: "paper", header: "Paper" },
          { key: "expected", header: "Expected marks", align: "end" },
          { key: "covered", header: "Covered", align: "end" },
          { key: "coverage", header: "Coverage", align: "end" },
        ]}
        rows={data.papers.map((p) => ({
          key: p.paper,
          cells: {
            paper: <TextLink to={analysisHref(p.paper)}>Paper {p.paper}</TextLink>,
            expected: formatNumber(p.expected_marks, 1),
            covered: formatNumber(p.covered_marks, 1),
            coverage: percentText(p.coverage),
          },
        }))}
        empty="No papers analysed."
      />
      <h3 className="analysis-sub">Highest value next</h3>
      <Table
        caption="Chapters by marks at risk"
        columns={[
          { key: "chapter", header: "Chapter" },
          { key: "expected", header: "Expected marks", align: "end" },
          { key: "mastery", header: "Mastery", align: "end" },
          { key: "attempts", header: "Graded attempts", align: "end" },
          { key: "risk", header: "Marks at risk", align: "end" },
          { key: "go", header: "" },
        ]}
        rows={data.next.map((c) => ({
          key: c.chapter.id,
          cells: {
            chapter: (
              <>
                <TextLink to={conceptHref(c.chapter.id)}>{displayTitle(c.chapter.title)}</TextLink>{" "}
                <span className="text-secondary">Paper {c.chapter.paper}</span>
              </>
            ),
            expected: formatNumber(c.expected_marks, 1),
            mastery: c.first_pass || c.attempts > 0 ? percentText(c.mastery) : "none yet",
            attempts: formatNumber(c.attempts),
            risk: <strong>{formatNumber(c.marks_at_risk, 1)}</strong>,
            go: <TextLink to={practiceHref({ concept: c.chapter.id })}>Practise</TextLink>,
          },
        }))}
        empty="Nothing at risk."
      />
    </>
  );
}

/** The compact "highest value next" card on Today (O6). */
export function RiskCardBody({ data }: { data: MarksAtRisk }) {
  const top = data.next.slice(0, CARD_SIZE);
  if (top.length === 0) {
    return (
      <MarginRow>
        <EmptyState title="Nothing at risk yet.">
          Chapters appear here once exam history is analysed.
        </EmptyState>
      </MarginRow>
    );
  }
  return (
    <>
      {top.map((c) => (
        <MarginRow key={c.chapter.id} note={<b>{formatNumber(c.marks_at_risk, 1)}</b>}>
          <TextLink to={conceptHref(c.chapter.id)}>{displayTitle(c.chapter.title)}</TextLink>{" "}
          <span className="text-secondary">
            Paper {c.chapter.paper}, {marksText(c.expected_marks)} expected marks, covered{" "}
            {percentText(c.mastery)}
          </span>
        </MarginRow>
      ))}
      <MarginRow>
        <p className="text-secondary">
          Marks at risk are expected marks times what you have not yet covered. {HISTORY_NOTE}{" "}
          <TextLink to={analysisHref()}>See the full list</TextLink>
        </p>
      </MarginRow>
    </>
  );
}

/** Today's card: quiet when the analysis is not built, so Today never shows an error for it. */
export function RiskCard() {
  const query = useRisk();
  return (
    <Panel title="Highest value next" aside={<TextLink to={analysisHref()}>Analysis</TextLink>}>
      <AnalysisLoaded query={query} label="Loading marks at risk">
        {(data) => <RiskCardBody data={data} />}
      </AnalysisLoaded>
    </Panel>
  );
}
