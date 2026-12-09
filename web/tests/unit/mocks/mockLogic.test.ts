import { describe, expect, it } from "vitest";
import {
  choiceNote,
  formatCountdown,
  groupsFor,
  minutesToSeconds,
  questionRows,
  secondsLeft,
  type MockQuestion,
} from "../../../src/pages/mocks/mockLogic";

const q = (item_id: number, number: string, parent_item_id: number | null): MockQuestion => ({
  item_id,
  number,
  kind: "question",
  marks: "10",
  parent_item_id,
  outdated: false,
});

describe("countdown", () => {
  const deadline = "2026-12-09T10:00:00Z";
  const at = (iso: string) => new Date(iso).getTime();
  it("counts from the deadline and never goes negative", () => {
    expect(secondsLeft(deadline, at("2026-12-09T09:59:30.500Z"))).toBe(30);
    expect(secondsLeft(deadline, at("2026-12-09T10:00:00Z"))).toBe(0);
    expect(secondsLeft(deadline, at("2026-12-09T10:05:00Z"))).toBe(0);
  });
  it("is null for an untimed mock", () => {
    expect(secondsLeft(null, Date.now())).toBeNull();
  });
  it("formats with and without hours", () => {
    expect(formatCountdown(0)).toBe("0:00");
    expect(formatCountdown(723)).toBe("12:03");
    expect(formatCountdown(3723)).toBe("1:02:03");
  });
});

describe("start dialog minutes", () => {
  it("maps empty to the server default and decimals to seconds", () => {
    expect(minutesToSeconds("")).toBeNull();
    expect(minutesToSeconds("90")).toBe(5400);
    expect(minutesToSeconds("0.1")).toBe(6);
  });
  it("flags invalid input", () => {
    expect(minutesToSeconds("abc")).toBeNaN();
    expect(minutesToSeconds("-3")).toBeNaN();
    expect(minutesToSeconds("0")).toBeNaN();
  });
});

describe("question rows and choice groups", () => {
  const rows = questionRows([q(1, "1", null), q(2, "2", null), q(3, "(a)", 2), q(4, "(b)", 2)]);
  it("nests parts under parents and marks parents as not answerable", () => {
    expect(rows.map((r) => [r.label, r.level, r.answerable])).toEqual([
      ["Q1", 0, true],
      ["Q2", 0, false],
      ["(a)", 1, true],
      ["(b)", 1, true],
    ]);
    expect(rows[2]?.path).toBe("2/(a)");
  });
  it("words a group and finds the groups of a question", () => {
    const group = { numbers: ["2", "3"], pick: 1 };
    expect(choiceNote(group)).toBe("Answer any 1 of Q2, Q3");
    expect(choiceNote({ numbers: ["2/(a)", "2/(b)"], pick: 1 })).toBe(
      "Answer any 1 of Q2 (a), Q2 (b)",
    );
    expect(groupsFor("3", [group])).toEqual([group]);
    expect(groupsFor("1", [group])).toEqual([]);
  });
});
