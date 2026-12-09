import { describe, expect, it } from "vitest";
import { apiQuery } from "../../../src/pages/library/searchQuery";

describe("apiQuery", () => {
  it("sends a bare section number as a section", () => {
    expect(apiQuery("194J")).toBe("section 194J");
    expect(apiQuery(" 115BAA ")).toBe("section 115BAA");
    expect(apiQuery("143(1)")).toBe("section 143(1)");
  });
  it("leaves words and cited queries alone", () => {
    expect(apiQuery("inventories")).toBe("inventories");
    expect(apiQuery("section 194J")).toBe("section 194J");
    expect(apiQuery("Ind AS 115")).toBe("Ind AS 115");
    expect(apiQuery("2026")).toBe("section 2026");
  });
});
