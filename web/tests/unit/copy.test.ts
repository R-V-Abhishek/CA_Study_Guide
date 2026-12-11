import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, test } from "vitest";
import { CHECK_SENTENCES, explainProblems } from "../../src/lib/copy";

const checksSource = readFileSync(resolve(process.cwd(), "../castudy/extract/checks.py"), "utf8");
const emitted = [
  ...new Set([...checksSource.matchAll(/_fail\(\s*"([a-z_]+)"/g)].map((m) => m[1]!)),
];

describe("attention copy (C6)", () => {
  test("every check the extractor emits has a sentence", () => {
    expect(emitted.length).toBeGreaterThanOrEqual(10);
    for (const name of emitted) expect(CHECK_SENTENCES, name).toHaveProperty(name);
  });

  test("a reason splits into plain sentences and keeps the raw detail", () => {
    const problems = explainProblems(
      "mcq: no key although the unit has an answer source; marks: marks not found",
    );
    expect(problems.map((p) => p.sentence)).toEqual([
      "The answer key for this multiple-choice question wasn't found.",
      "No marks were found for this question.",
    ]);
    expect(problems[1]!.detail).toBe("marks: marks not found");
    for (const p of problems) expect(p.sentence).not.toMatch(/^[a-z_]+:/);
  });

  test("an unknown check still reads as a sentence", () => {
    expect(explainProblems("future_check: something")[0]!.sentence).toMatch(/source page/);
  });
});
