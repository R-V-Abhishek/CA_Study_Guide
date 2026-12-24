import { describe, expect, it } from "vitest";
import type { Schemas } from "../../../src/api/client";
import { kindLabel, paperGrid } from "../../../src/pages/mocks/paperGrid";

type Doc = Schemas["DocumentSummary"];
const doc = (id: number, over: Partial<Doc>): Doc => ({
  id,
  title: "Paper",
  category: "question_paper",
  paper: 1,
  attempt: "2026-05",
  sha256: "",
  edition: null,
  role: null,
  page_count: 1,
  items: 1,
  extract_status: "ok",
  mockable: true,
  ...over,
});

describe("kindLabel", () => {
  it.each([
    ["Mock Test Papers Series - I for Students appearing in November 2024", "Mock test 1"],
    ["Mock Test Papers Series - II for Students appearing in November 2024", "Mock test 2"],
    ["Mock Test Papers Series â€“ II for students appearing in CA Final", "Mock test 2"],
    ["Mock Test Papers Series – I for students", "Mock test 1"],
    ["Mtp P1", "Mock test"],
  ])("%s", (title, label) => {
    expect(kindLabel({ category: "mtp", title })).toBe(label);
  });

  it("an exam paper is Exam", () => {
    expect(kindLabel({ category: "question_paper", title: "x" })).toBe("Exam");
  });
});

describe("paperGrid", () => {
  it("puts the newest attempt first, one row per kind, and loses no paper", () => {
    const mtp = { category: "mtp", title: "Mock Test Papers Series - I for" };
    const { attempts, loose } = paperGrid([
      doc(1, { attempt: "2024-11" }),
      doc(2, { ...mtp, paper: 2 }),
      doc(3, {}),
      doc(4, { paper: 3 }),
      doc(5, { paper: null }),
      doc(6, {}),
    ]);
    expect(attempts.map((a) => a.label)).toEqual(["May 2026", "Nov 2024"]);
    expect(attempts[0]!.rows.map((r) => r.kind)).toEqual(["Exam", "Mock test 1"]);
    expect(attempts[0]!.rows[0]!.papers.get(1)!.map((d) => d.id)).toEqual([3, 6]);
    expect(loose.map((d) => d.id)).toEqual([5]);
  });
});
