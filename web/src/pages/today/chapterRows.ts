/** The day as chapter rows (U1 contract C2): one row per chapter and pass, in the planner's order. */
import { displayTitle, formatDay } from "../../lib/format";
import { pagesText, type PlanEntry } from "../plan/shared";

export type ChapterRow = {
  key: string;
  /** What the row opens: the chapter, or the entry's own concept when it has none. */
  concept: PlanEntry["concept"];
  title: string;
  pass: PlanEntry["pass_no"];
  entries: PlanEntry[];
  /** Plan entry ids, for marking. */
  ids: number[];
  pages: number;
  done: boolean;
};

export function chapterRows(entries: readonly PlanEntry[]): ChapterRow[] {
  const rows = new Map<string, ChapterRow>();
  for (const entry of entries) {
    const concept = entry.chapter ?? entry.concept;
    const key = `${concept.id}-${entry.pass_no}`;
    const row = rows.get(key) ?? {
      key,
      concept,
      title: displayTitle(concept.title),
      pass: entry.pass_no,
      entries: [],
      ids: [],
      pages: 0,
      done: true,
    };
    rows.set(key, row);
    row.entries.push(entry);
    if (entry.id !== null) row.ids.push(entry.id);
    row.pages += entry.pages;
    row.done &&= entry.done;
  }
  return [...rows.values()];
}

/** "Read" for the first pass, "Revise" after it. */
export function verb(row: Pick<ChapterRow, "pass">): "Read" | "Revise" {
  return row.pass === 1 ? "Read" : "Revise";
}

/** What there is to do in a chapter: "Read Forward Contract, 12 pages" or "Read 6 topics, 50 pages". */
export function taskLine(row: ChapterRow): string {
  const only = row.entries.length === 1 ? row.entries[0]! : null;
  const what = only ? displayTitle(only.concept.title) : `${row.entries.length} topics`;
  const from = row.entries
    .filter((entry) => entry.rolled_over)
    .reduce<string | null>(
      (min, entry) => (min === null || entry.planned_day < min ? entry.planned_day : min),
      null,
    );
  const carried = from ? `, carried over from ${formatDay(from, { year: false })}` : "";
  return `${verb(row)} ${what}, ${pagesText(row.pages)}${carried}`;
}

export function totalPages(rows: readonly ChapterRow[]): number {
  return rows.reduce((sum, row) => sum + row.pages, 0);
}
