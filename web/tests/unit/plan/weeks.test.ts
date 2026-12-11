import { describe, expect, it } from "vitest";
import { buildSegments, foldLabel, visibleWeeks } from "../../../src/pages/plan/weeks";

describe("visibleWeeks", () => {
  it("starts at the current week in the current month", () => {
    // 11 Dec 2026 is a Friday; December's weeks start on Mon 30 Nov.
    const { weeks, hidden } = visibleWeeks("2026-12", "2026-12-11", false);
    expect(weeks[0]![0]).toBe("2026-12-07");
    expect(hidden).toBe(1);
  });

  it("shows every week on request and in other months", () => {
    expect(visibleWeeks("2026-12", "2026-12-11", true).hidden).toBe(0);
    expect(visibleWeeks("2027-01", "2026-12-11", false).hidden).toBe(0);
  });
});

describe("buildSegments", () => {
  const weeks = [["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"]];

  it("folds a run of empty past days into one segment", () => {
    const segments = buildSegments(weeks, "2026-12-10", (day) => day !== "2026-12-09");
    expect(segments).toEqual([
      { kind: "fold", from: "2026-12-07", to: "2026-12-08" },
      { kind: "day", day: "2026-12-09" },
      { kind: "day", day: "2026-12-10" },
      { kind: "day", day: "2026-12-11" },
    ]);
  });

  it("never folds today or the future", () => {
    const segments = buildSegments(weeks, "2026-12-07", () => true);
    expect(segments.every((s) => s.kind === "day")).toBe(true);
  });
});

describe("foldLabel", () => {
  it("reads as a short range", () => {
    expect(foldLabel("2026-12-01", "2026-12-10")).toBe("1–10 Dec");
    expect(foldLabel("2026-11-28", "2026-12-03")).toBe("28 Nov–3 Dec");
    expect(foldLabel("2026-12-10", "2026-12-10")).toBe("10 Dec");
  });
});
