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
});
