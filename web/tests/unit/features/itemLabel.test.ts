import { describe, expect, it } from "vitest";
import { itemLabel } from "../../../src/features/items/itemLabel";

describe("itemLabel", () => {
  it("prefixes the kind to a bare number", () => {
    expect(itemLabel("question", "3")).toBe("Question 3");
    expect(itemLabel("mcq", "12")).toBe("MCQ 12");
    expect(itemLabel("question", "(a)")).toBe("Question (a)");
  });
  it("keeps numbers that already start with a word, as printed", () => {
    expect(itemLabel("illustration", "Illustration 2")).toBe("Illustration 2");
    expect(itemLabel("question", "TYK 27")).toBe("TYK 27");
  });
  it("never doubles a prefix, whatever the spacing or case", () => {
    expect(itemLabel("mcq", "MCQ 13")).toBe("MCQ 13");
    expect(itemLabel("mcq", "MCQ13")).toBe("MCQ13");
    expect(itemLabel("mcq", "Q13")).toBe("Q13");
    expect(itemLabel("question", "Q2")).toBe("Q2");
    expect(itemLabel("case_scenario", "1")).toBe("Case scenario 1");
  });
  it("still prefixes a lone part letter", () => {
    expect(itemLabel("question", "a")).toBe("Question a");
  });
});
