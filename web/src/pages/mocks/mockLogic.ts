import type { Schemas } from "../../api/client";
import { isPrefixed } from "../../features/items/itemLabel";

export type MockQuestion = Schemas["MockQuestion"];
export type ChoiceGroup = Schemas["ChoiceGroupOut"];

/** A mock's name in the history: its document, or an imported mock's v1 label and paper. */
export function mockTitle(mock: Pick<Schemas["MockSummary"], "document" | "imported">): string {
  if (mock.document !== null) return mock.document.title;
  if (mock.imported === null) return "Imported mock";
  const { label, paper } = mock.imported;
  return paper === null ? label : `${label}, Paper ${paper}`;
}

/** Whole seconds left until the deadline (never negative); null for an untimed mock. */
export function secondsLeft(deadline: string | null, nowMs: number): number | null {
  if (deadline === null) return null;
  return Math.max(0, Math.ceil((new Date(deadline).getTime() - nowMs) / 1000));
}

/** `1:02:03` over an hour, otherwise `12:03`. */
export function formatCountdown(totalSeconds: number): string {
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const two = (n: number) => String(n).padStart(2, "0");
  return hours > 0 ? `${hours}:${two(minutes)}:${two(seconds)}` : `${minutes}:${two(seconds)}`;
}

/** Minutes typed into the start dialog: null for empty (the server's limit), NaN if invalid. */
export function minutesToSeconds(text: string): number | null {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  const minutes = Number(trimmed);
  if (!Number.isFinite(minutes) || minutes <= 0) return Number.NaN;
  return Math.max(1, Math.round(minutes * 60));
}

export type QuestionRow = {
  question: MockQuestion;
  level: number;
  /** A parent with parts is not answerable: its parts are. */
  answerable: boolean;
  /** `Q2` for a top-level question, `(a)` for a part. */
  label: string;
  /** The path the API uses in choice groups: `2` or `2/(a)`. */
  path: string;
};

/** The questions in paper order with their nesting (parents come before their parts). */
export function questionRows(questions: readonly MockQuestion[]): QuestionRow[] {
  const byId = new Map(questions.map((q) => [q.item_id, q]));
  const parents = new Set(
    questions.flatMap((q) => (q.parent_item_id === null ? [] : [q.parent_item_id])),
  );
  return questions.map((question) => {
    const parent = question.parent_item_id === null ? undefined : byId.get(question.parent_item_id);
    let level = 0;
    for (
      let up = parent;
      up;
      up = up.parent_item_id === null ? undefined : byId.get(up.parent_item_id)
    ) {
      level += 1;
    }
    return {
      question,
      level,
      answerable: !parents.has(question.item_id),
      label: parent ? question.number : topLabel(question.number),
      path: parent ? `${parent.number}/${question.number}` : question.number,
    };
  });
}

/**
 * `Q2` for a plain number, but numbers that already start with a word ("MCQ 13", "TYK 27")
 * are shown as printed, never "QMCQ 13". The same rule as `itemLabel`.
 */
export function topLabel(number: string): string {
  return isPrefixed(number) ? number : `Q${number}`;
}

/** `Q2`, `Q2 (a)`, `MCQ 13`: a question's path as one label, in the list, notes and result. */
export function pathLabel(path: string): string {
  const [top = "", ...rest] = path.split("/");
  return [topLabel(top), ...rest].join(" ");
}

/** "Answer any 1 of Q2, Q3" */
export function choiceNote(group: ChoiceGroup): string {
  return `Answer any ${group.pick} of ${group.numbers.map(pathLabel).join(", ")}`;
}

export function groupsFor(path: string, groups: readonly ChoiceGroup[]): ChoiceGroup[] {
  return groups.filter((g) => g.numbers.includes(path));
}
