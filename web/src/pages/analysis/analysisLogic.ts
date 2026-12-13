/** Pure helpers for the exam-analysis views (A1, lane E). */
import { ApiProblem, type Schemas } from "../../api/client";
import { formatDateTime, formatMonth, formatNumber } from "../../lib/format";

export type SlotCell = Schemas["SlotCell"];
export type AnalysisBase = { n: number; rule_version: number; generated_at: string | null };

export const HISTORY_NOTE = "History, not a forecast.";

/** `2025-05` as `May 2025`; anything that is not an attempt month is shown as given. */
export function attemptLabel(attempt: string | null | undefined): string {
  if (!attempt) return "";
  return /^\d{4}-\d{2}$/.test(attempt) ? formatMonth(attempt) : attempt;
}

/** Marks without a trailing `.0`: `"8.00"` becomes `8`. */
export function marksText(value: string | number | null): string {
  return value === null ? "" : formatNumber(value);
}

export function pluralAttempts(n: number): string {
  return `${n} ${n === 1 ? "attempt" : "attempts"}`;
}

/** The line every view carries: what the numbers rest on, and when they were built. */
export function basisLine(data: AnalysisBase): string {
  const built = data.generated_at ? `built ${formatDateTime(data.generated_at)}` : "not built yet";
  return `n = ${pluralAttempts(data.n)}. Mark rule v${data.rule_version}, ${built}.`;
}

/** The API answers 501 `not_built` until the analysis code is deployed. */
export function isNotBuilt(error: unknown): boolean {
  return error instanceof ApiProblem && (error.status === 501 || error.code === "not_built");
}

const KIND_TEXT: Record<SlotCell["kind"], string> = {
  mcq: "MCQ",
  case_scenario: "case scenario",
  descriptive: "descriptive",
};

/** The small print of a slot cell: marks, type, parts, choice and OR markers. */
export function cellFacts(cell: SlotCell): string[] {
  const facts: string[] = [];
  if (cell.marks !== null) facts.push(`${marksText(cell.marks)} marks`);
  facts.push(KIND_TEXT[cell.kind]);
  if (cell.parts.length > 0) facts.push(`parts ${cell.parts.join(" ")}`);
  if (cell.choice_group) facts.push(`choice: ${cell.choice_group}`);
  if (cell.has_or) facts.push("has OR");
  if (Number(cell.unattributed_marks) > 0)
    facts.push(`${marksText(cell.unattributed_marks)} marks unattributed`);
  return facts;
}

/** A heat level 0 to 4 for a chapter's marks in one attempt, against the table's largest. */
export function heatLevel(marks: number, max: number): 0 | 1 | 2 | 3 | 4 {
  if (marks <= 0 || max <= 0) return 0;
  const share = marks / max;
  return share > 0.75 ? 4 : share > 0.5 ? 3 : share > 0.25 ? 2 : 1;
}

export function percentText(share: number): string {
  return `${formatNumber(Math.round(share * 100))}%`;
}

const TREND_TEXT = { up: "rising", down: "falling", flat: "steady" } as const;
export function trendText(trend: Schemas["ChapterStats"]["trend"]): string {
  return trend === null ? "" : TREND_TEXT[trend];
}

/** "May 2025 Q3", the label for one exam question in a link. */
export function examQuestionLabel(attempt: string | null | undefined, number: string): string {
  const when = attemptLabel(attempt);
  return when ? `${when} ${number}` : number;
}

/** Minutes with one decimal: 97 seconds is `1.6`. */
export function minutesText(seconds: number | null): string {
  return seconds === null ? "" : formatNumber(seconds / 60, 1);
}
