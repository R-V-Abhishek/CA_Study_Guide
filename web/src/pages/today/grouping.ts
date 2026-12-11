/** Today's grouping (F12 polish C1): planned entries by paper, then chapter. */
import type { PlanEntry } from "../plan/shared";

export type ChapterGroup = {
  /** Stable key for collapse state: the chapter's id, or `paper-<n>` when there is none. */
  key: string;
  /** Null for a paper-level entry: the group sits under the paper alone. */
  chapter: PlanEntry["chapter"];
  entries: PlanEntry[];
  pages: number;
  /** Entries the planner moved on from an earlier day. */
  rolledOver: PlanEntry[];
};

export type PaperGroup = {
  paper: number;
  chapters: ChapterGroup[];
  topics: number;
  pages: number;
};

/** The earliest day any of these entries was originally planned for. */
export function earliestPlannedDay(entries: readonly PlanEntry[]): string {
  return entries.reduce(
    (min, e) => (e.planned_day < min ? e.planned_day : min),
    entries[0]!.planned_day,
  );
}

/**
 * Papers in paper order; chapters in planner order (earliest planned day, then path); entries
 * keep the order they arrive in. Totals are sums of `pages`.
 */
export function groupEntries(entries: readonly PlanEntry[]): PaperGroup[] {
  const papers = new Map<number, Map<string, ChapterGroup>>();
  for (const entry of entries) {
    const paper = entry.concept.paper;
    const chapters = papers.get(paper) ?? new Map<string, ChapterGroup>();
    papers.set(paper, chapters);
    const key = entry.chapter ? `chapter-${entry.chapter.id}` : `paper-${paper}`;
    const group = chapters.get(key) ?? {
      key,
      chapter: entry.chapter,
      entries: [],
      pages: 0,
      rolledOver: [],
    };
    chapters.set(key, group);
    group.entries.push(entry);
    group.pages += entry.pages;
    if (entry.rolled_over) group.rolledOver.push(entry);
  }
  const path = (group: ChapterGroup) => group.chapter?.path ?? "";
  return [...papers]
    .sort(([a], [b]) => a - b)
    .map(([paper, chapters]) => {
      const groups = [...chapters.values()].sort(
        (a, b) =>
          earliestPlannedDay(a.entries).localeCompare(earliestPlannedDay(b.entries)) ||
          path(a).localeCompare(path(b), "en", { numeric: true }),
      );
      return {
        paper,
        chapters: groups,
        topics: groups.reduce((sum, g) => sum + g.entries.length, 0),
        pages: groups.reduce((sum, g) => sum + g.pages, 0),
      };
    });
}
