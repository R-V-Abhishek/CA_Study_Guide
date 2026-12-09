import type { Schemas } from "../../api/client";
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
