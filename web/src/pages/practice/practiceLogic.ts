import type { Schemas } from "../../api/client";
import { formatMonth } from "../../lib/format";
import type { PracticeMode, PracticeTarget } from "../../lib/links";

export type Grade = NonNullable<Schemas["AttemptIn"]["grade"]>;

export const MODES: readonly { value: PracticeMode; label: string }[] = [
  { value: "unattempted", label: "Not yet attempted" },
  { value: "weak", label: "Weak ones" },
  { value: "any", label: "Any question" },
];

export const GRADES: readonly { value: Grade; label: string }[] = [
  { value: "got", label: "Got it" },
  { value: "partly", label: "Partly" },
  { value: "missed", label: "Missed" },
];

/** Document categories that are question papers: the ones worth practising by document. */
export const QUESTION_CATEGORIES: ReadonlySet<string> = new Set([
  "question_paper",
  "mtp",
  "rtp",
  "model_test_paper",
]);

export const CATEGORY_LABELS: Readonly<Record<string, string>> = {
  study_material: "Study material",
  question_paper: "Question paper",
  mtp: "MTP",
  rtp: "RTP",
  model_test_paper: "Model test paper",
  suggested_answer: "Suggested answers",
  case_scenario: "Case scenarios",
};

export function categoryLabel(category: string): string {
  return CATEGORY_LABELS[category] ?? category;
}

/** One short word for the margin column (64 px), which breaks longer words mid-word. */
const MARGIN_LABELS: Record<PracticeMode, string> = {
  unattempted: "New",
  weak: "Weak",
  any: "Any",
};

export function modeMarginLabel(mode: PracticeMode): string {
  return MARGIN_LABELS[mode];
}

export function modeLabel(mode: PracticeMode): string {
  return MODES.find((m) => m.value === mode)?.label ?? mode;
}

export function parseMode(raw: string | null): PracticeMode {
  return MODES.find((m) => m.value === raw)?.value ?? "unattempted";
}

function positiveInt(raw: string | null): number | null {
  if (raw === null || !/^\d+$/.test(raw)) return null;
  const value = Number(raw);
  return value > 0 ? value : null;
}

/** The concept or document of `/practice/session?concept=|document=`; null when neither is valid. */
export function parseTarget(params: URLSearchParams): PracticeTarget | null {
  const concept = positiveInt(params.get("concept"));
  if (concept !== null) return { concept };
  const document = positiveInt(params.get("document"));
  return document !== null ? { document } : null;
}

/** The letter of the n-th MCQ option (the API scores `A`, `B`, ...). */
export function choiceLetter(index: number): string {
  return String.fromCharCode(65 + index);
}

export function elapsedSeconds(startedMs: number, nowMs: number): number {
  return Math.max(0, Math.round((nowMs - startedMs) / 1000));
}

/** A document's attempt for display: `2025-11` as "Nov 2025"; anything else as written. */
export function attemptLabel(attempt: string): string {
  return /^\d{4}-\d{2}$/.test(attempt) ? formatMonth(attempt) : attempt;
}

/** Documents with at least one item to practise, and how many were left out. */
export function splitPractisable<T extends { items: number }>(
  docs: readonly T[],
): { shown: T[]; hidden: T[] } {
  return { shown: docs.filter((d) => d.items > 0), hidden: docs.filter((d) => d.items === 0) };
}

/** "1 question paper with no extracted questions is hidden." */
export function hiddenLine(hidden: readonly { category: string }[]): string {
  const papers = hidden.every((d) => d.category === "question_paper");
  const noun = papers ? "question paper" : "document";
  return hidden.length === 1
    ? `1 ${noun} with no extracted questions is hidden.`
    : `${hidden.length} ${noun}s with no extracted questions are hidden.`;
}
