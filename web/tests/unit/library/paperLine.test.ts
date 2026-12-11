import { describe, expect, it } from "vitest";
import { paperLine } from "../../../src/pages/library/paperLine";

const nodes = (...kinds: string[]) =>
  kinds.map((kind) => ({ kind })) as Parameters<typeof paperLine>[0];

describe("paperLine", () => {
  it("counts modules, chapters and items when the top rows are modules", () => {
    const tree = nodes("paper", "module", "module", ...Array<string>(17).fill("chapter"), "topic");
    expect(paperLine(tree, 2551)).toBe("2 modules, 17 chapters, 2,551 items");
  });
  it("leaves modules out when the top rows are chapters", () => {
    expect(paperLine(nodes("paper", "chapter", "chapter", "unit"), 1)).toBe("2 chapters, 1 item");
  });
});
