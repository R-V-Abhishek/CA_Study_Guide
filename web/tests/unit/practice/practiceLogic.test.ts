import { describe, expect, it } from "vitest";
import {
  choiceLetter,
  elapsedSeconds,
  parseMode,
  parseTarget,
} from "../../../src/pages/practice/practiceLogic";

describe("practice session parameters", () => {
  it("reads a concept or a document", () => {
    expect(parseTarget(new URLSearchParams("concept=12&mode=weak"))).toEqual({ concept: 12 });
    expect(parseTarget(new URLSearchParams("document=7"))).toEqual({ document: 7 });
  });
  it("rejects missing and malformed targets", () => {
    expect(parseTarget(new URLSearchParams(""))).toBeNull();
    expect(parseTarget(new URLSearchParams("concept=abc"))).toBeNull();
    expect(parseTarget(new URLSearchParams("document=0"))).toBeNull();
  });
  it("falls back to unattempted for an unknown mode", () => {
    expect(parseMode("weak")).toBe("weak");
    expect(parseMode("nonsense")).toBe("unattempted");
    expect(parseMode(null)).toBe("unattempted");
  });
  it("letters options from A and counts whole seconds", () => {
    expect([0, 1, 3].map(choiceLetter)).toEqual(["A", "B", "D"]);
    expect(elapsedSeconds(1000, 13_600)).toBe(13);
    expect(elapsedSeconds(5000, 1000)).toBe(0);
  });
});
