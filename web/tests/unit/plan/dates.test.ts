import { describe, expect, it } from "vitest";
import {
  addDays,
  daysBetween,
  isIsoDay,
  monthLabel,
  monthRange,
  monthWeeks,
  shiftMonth,
  weekStart,
} from "../../../src/pages/plan/dates";

describe("day arithmetic", () => {
  it("adds days across month and year ends", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
    expect(daysBetween("2026-12-09", "2026-12-16")).toBe(7);
  });
  it("finds Monday", () => {
    expect(weekStart("2026-12-09")).toBe("2026-12-07"); // a Wednesday
    expect(weekStart("2026-12-13")).toBe("2026-12-07"); // a Sunday
    expect(weekStart("2026-12-07")).toBe("2026-12-07");
  });
  it("rejects impossible days", () => {
    expect(isIsoDay("2026-02-30")).toBe(false);
    expect(isIsoDay("2026-12-09")).toBe(true);
    expect(isIsoDay(null)).toBe(false);
  });
});

describe("months", () => {
  it("shifts and labels", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(monthLabel("2026-12")).toBe("Dec 2026");
  });
  it("builds whole Monday-first weeks that stay inside the 92-day API limit", () => {
    const weeks = monthWeeks("2026-12");
    expect(weeks[0]![0]).toBe("2026-11-30");
    expect(weeks.at(-1)![6]).toBe("2027-01-03");
    expect(weeks.every((week) => week.length === 7)).toBe(true);
    const { from, to } = monthRange("2026-12");
    expect(daysBetween(from, to) + 1).toBe(weeks.length * 7);
    expect(weeks.length * 7).toBeLessThanOrEqual(42);
  });
});
