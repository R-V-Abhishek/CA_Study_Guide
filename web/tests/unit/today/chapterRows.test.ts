import { describe, expect, it } from "vitest";
import { chapterRows, taskLine, totalPages } from "../../../src/pages/today/chapterRows";
import type { PlanEntry } from "../../../src/pages/plan/shared";

const ref = (id: number, title: string): PlanEntry["concept"] => ({
  id,
  title,
  path: `P2/C${id}`,
  paper: 2,
  kind: "topic",
});
const entry = (over: Partial<PlanEntry>): PlanEntry => ({
  id: 1,
  concept: ref(11, "Forward Contract"),
  pass_no: 1,
  day: "2026-12-24",
  planned_day: "2026-12-24",
  origin: "auto",
  rolled_over: false,
  done: false,
  pages: 5,
  chapter: { ...ref(1, "Foreign Exchange"), kind: "chapter" },
  sheet_id: null,
  ...over,
});

describe("chapterRows", () => {
  it("makes one row per chapter and pass, in the order they come", () => {
    const rows = chapterRows([
      entry({ id: 1 }),
      entry({ id: 2, pass_no: 2 }),
      entry({ id: 3, concept: ref(12, "Swaps"), pages: 7, done: true }),
      entry({ id: 4, chapter: null, concept: ref(9, "Case studies") }),
    ]);
    expect(rows.map((row) => [row.title, row.pass, row.ids, row.pages])).toEqual([
      ["Foreign Exchange", 1, [1, 3], 12],
      ["Foreign Exchange", 2, [2], 5],
      ["Case studies", 1, [4], 5],
    ]);
    expect(totalPages(rows)).toBe(22);
  });

  it("a row is done only when every entry in it is", () => {
    expect(chapterRows([entry({ done: true }), entry({ id: 2 })])[0]!.done).toBe(false);
    expect(chapterRows([entry({ done: true })])[0]!.done).toBe(true);
  });
});

describe("taskLine", () => {
  it("names a single topic, counts several, and says what was carried over", () => {
    expect(taskLine(chapterRows([entry({})])[0]!)).toBe("Read Forward Contract, 5 pages");
    const late = { rolled_over: true, pass_no: 2 as const };
    const rows = chapterRows([
      entry({ ...late, planned_day: "2026-12-20" }),
      entry({ ...late, id: 2, planned_day: "2026-12-11" }),
    ]);
    expect(taskLine(rows[0]!)).toBe("Revise 2 topics, 10 pages, carried over from 11 Dec");
  });
});
