import { describe, expect, it } from "vitest";
import { categoryLabel } from "../../../src/pages/library/labels";

describe("categoryLabel", () => {
  it("names known categories and tidies unknown ones", () => {
    expect(categoryLabel("rtp")).toBe("RTP");
    expect(categoryLabel("study_material")).toBe("Study material");
    expect(categoryLabel("scanner_extra")).toBe("Scanner extra");
  });
});
