import { describe, expect, it } from "vitest";
import { mockTitle } from "../../../src/pages/mocks/mockLogic";
import {
  attemptLabel,
  hiddenLine,
  splitPractisable,
} from "../../../src/pages/practice/practiceLogic";

describe("By document helpers", () => {
  it("hides documents with no items and counts them", () => {
    const docs = [
      { items: 5, category: "question_paper" },
      { items: 0, category: "question_paper" },
    ];
    const { shown, hidden } = splitPractisable(docs);
    expect(shown).toHaveLength(1);
    expect(hiddenLine(hidden)).toBe("1 question paper with no extracted questions is hidden.");
  });
  it("pluralises and generalises the hidden line", () => {
    expect(hiddenLine([{ category: "mtp" }, { category: "mtp" }])).toBe(
      "2 documents with no extracted questions are hidden.",
    );
    expect(hiddenLine([{ category: "question_paper" }, { category: "question_paper" }])).toBe(
      "2 question papers with no extracted questions are hidden.",
    );
  });
  it("prints an attempt month, and anything else as written", () => {
    expect(attemptLabel("2025-11")).toBe("Nov 2025");
    expect(attemptLabel("Nov 2025 (old)")).toBe("Nov 2025 (old)");
  });
  it("names a mock by its document or its v1 label and paper", () => {
    expect(mockTitle({ document: { title: "Mtp P1" } as never, imported: null })).toBe("Mtp P1");
    expect(
      mockTitle({ document: null, imported: { label: "MTP Series 1 (Sep 2026)", paper: 4 } }),
    ).toBe("MTP Series 1 (Sep 2026), Paper 4");
    expect(mockTitle({ document: null, imported: { label: "MTP", paper: null } })).toBe("MTP");
  });
});
