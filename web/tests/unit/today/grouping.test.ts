import { describe, expect, it } from "vitest";
import type { PlanEntry } from "../../../src/pages/plan/shared";
import { groupEntries } from "../../../src/pages/today/grouping";

const chapterIds = new Map<string, number>();
let nextId = 1;

function entry(path: string, options: Partial<PlanEntry> & { chapter?: string | null } = {}) {
  const paper = Number(/^P(\d+)/.exec(path)![1]);
  const { chapter = path.split("/").slice(0, 3).join("/"), ...rest } = options;
  if (chapter !== null && !chapterIds.has(chapter)) chapterIds.set(chapter, 1000 + chapterIds.size);
  const id = nextId++;
  return {
    id,
    chapter:
      chapter === null
        ? null
        : { id: chapterIds.get(chapter)!, kind: "chapter", paper, path: chapter, title: chapter },
    concept: { id, kind: "topic", paper, path, title: path },
    day: "2026-12-11",
    planned_day: "2026-12-11",
    done: false,
    origin: "auto",
    pages: 1,
    pass_no: 1,
    rolled_over: false,
    ...rest,
  } as PlanEntry;
}

describe("groupEntries", () => {
  it("returns nothing for no entries", () => {
    expect(groupEntries([])).toEqual([]);
  });

  it("orders papers numerically and sums pages and topics", () => {
    const groups = groupEntries([
      entry("P4/M1/C1/T1", { pages: 2 }),
      entry("P1/M1/C1/T1", { pages: 3 }),
      entry("P1/M1/C1/T2", { pages: 4 }),
    ]);
    expect(groups.map((g) => g.paper)).toEqual([1, 4]);
    expect(groups[0]).toMatchObject({ topics: 2, pages: 7 });
    expect(groups[1]).toMatchObject({ topics: 1, pages: 2 });
    expect(groups[0]!.chapters).toHaveLength(1);
    expect(groups[0]!.chapters[0]!.entries.map((e) => e.concept.path)).toEqual([
      "P1/M1/C1/T1",
      "P1/M1/C1/T2",
    ]);
  });

  it("orders chapters by earliest planned day, then path", () => {
    const groups = groupEntries([
      entry("P1/M1/C2/T1"),
      entry("P1/M1/C10/T1"),
      entry("P1/M1/C3/T1", { planned_day: "2026-12-10", rolled_over: true }),
    ]);
    expect(groups[0]!.chapters.map((c) => c.chapter?.path)).toEqual([
      "P1/M1/C3",
      "P1/M1/C2",
      "P1/M1/C10",
    ]);
    expect(groups[0]!.chapters[0]!.rolledOver).toHaveLength(1);
  });

  it("groups an entry without a chapter under its paper alone", () => {
    const groups = groupEntries([
      entry("P2/M1", { chapter: null }),
      entry("P2/M2", { chapter: null }),
    ]);
    expect(groups).toHaveLength(1);
    expect(groups[0]!.chapters).toHaveLength(1);
    expect(groups[0]!.chapters[0]).toMatchObject({ chapter: null, key: "paper-2", pages: 2 });
  });

  it("keeps single-entry groups as their own group", () => {
    const groups = groupEntries([entry("P1/M1/C1/T1"), entry("P1/M1/C2/T1")]);
    expect(groups[0]!.chapters.map((c) => c.entries.length)).toEqual([1, 1]);
  });
});
