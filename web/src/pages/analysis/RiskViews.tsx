import { Link } from "react-router";
import type { Schemas } from "../../api/client";
import { displayTitle, formatNumber } from "../../lib/format";
import { analysisHref, conceptHref, practiceHref } from "../../lib/links";
import { EmptyState, Table, TextLink } from "../../ui";
import { percentText } from "./analysisLogic";

type MarksAtRisk = Schemas["MarksAtRisk"];

/** How many chapters Progress lists before the full table. */
export const NEXT_SIZE = 8;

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

/** Marks covered, paper by paper: a bar and "covered of expected". */
export function Coverage({ data }: { data: MarksAtRisk }) {
  return (
    <ul className="coverage" aria-label="Marks covered by paper">
      {data.papers.map((p) => (
        <li key={p.paper}>
          <span>Paper {p.paper}</span>
          <span className="coverage-bar" aria-hidden="true">
            <span style={{ width: `${Math.min(100, Math.max(0, p.coverage * 100))}%` }} />
          </span>
          <span>
            {formatNumber(p.covered_marks, 0)} of {formatNumber(p.expected_marks, 0)}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The chapters where studying next is worth the most marks. */
export function WorthNext({ data }: { data: MarksAtRisk }) {
  const top = data.next.slice(0, NEXT_SIZE);
  if (top.length === 0)
    return (
      <EmptyState title="Nothing at risk yet.">
        Chapters appear here once exam history is analysed.
      </EmptyState>
    );
  return (
    <ul className="chapter-list" aria-label="Worth the most marks next">
      {top.map((c) => (
        <li key={c.chapter.id}>
          <Link className="row-link chapter-list-title" to={conceptHref(c.chapter.id)}>
            {displayTitle(c.chapter.title)}
          </Link>
          <span className="chapter-list-paper">Paper {c.chapter.paper}</span>
          <span className="chapter-list-pages">{formatNumber(c.marks_at_risk, 0)} marks</span>
        </li>
      ))}
    </ul>
  );
}
