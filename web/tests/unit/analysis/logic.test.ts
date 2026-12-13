import { describe, expect, it } from "vitest";
import { ApiProblem } from "../../../src/api/client";
import {
  attemptLabel,
  basisLine,
  cellFacts,
  examQuestionLabel,
  heatLevel,
  isNotBuilt,
  minutesText,
  trendText,
} from "../../../src/pages/analysis/analysisLogic";
import { GENERATED, slotMap } from "./fixtures";

describe("analysisLogic", () => {
  it("labels attempts and exam questions", () => {
    expect(attemptLabel("2025-05")).toBe("May 2025");
    expect(attemptLabel("odd")).toBe("odd");
    expect(attemptLabel(null)).toBe("");
    expect(examQuestionLabel("2025-05", "Q3")).toBe("May 2025 Q3");
    expect(examQuestionLabel(null, "Q3")).toBe("Q3");
  });

  it("states n, the rule and when it was built", () => {
    expect(basisLine({ n: 6, rule_version: 1, generated_at: GENERATED })).toMatch(
      /^n = 6 attempts\. Mark rule v1, built \d+ \w+ 2026/,
    );
    expect(basisLine({ n: 1, rule_version: 1, generated_at: null })).toBe(
      "n = 1 attempt. Mark rule v1, not built yet.",
    );
  });

  it("recognises 501 and not_built as not built, and nothing else", () => {
    const make = (status: number, code: string) => new ApiProblem({ status, code, title: "t" });
    expect(isNotBuilt(make(501, "not_built"))).toBe(true);
    expect(isNotBuilt(make(500, "boom"))).toBe(false);
    expect(isNotBuilt(new TypeError("offline"))).toBe(false);
  });

  it("lists a cell's markers: marks, type, parts, choice, OR, unattributed", () => {
    const [first, second] = slotMap.rows[0]!.cells;
    expect(cellFacts(first!)).toEqual(["16 marks", "descriptive", "parts (a) (b)"]);
    expect(cellFacts(second!)).toEqual([
      "14 marks",
      "case scenario",
      "choice: 4 of Q2-Q6",
      "has OR",
      "6 marks unattributed",
    ]);
  });

  it("maps marks to heat levels against the largest cell", () => {
    expect([0, 3, 8, 14, 20].map((m) => heatLevel(m, 20))).toEqual([0, 1, 2, 3, 4]);
    expect(heatLevel(5, 0)).toBe(0);
  });

  it("words trends and minutes", () => {
    expect(trendText("up")).toBe("rising");
    expect(trendText(null)).toBe("");
    expect(minutesText(97)).toBe("1.6");
    expect(minutesText(null)).toBe("");
  });
});
