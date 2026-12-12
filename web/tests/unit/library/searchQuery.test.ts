import { describe, expect, it } from "vitest";
import { apiQuery, matchedCitations, printedKey } from "../../../src/pages/library/searchQuery";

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

describe("printedKey", () => {
  it.each([
    ["INDAS:115", "Ind AS 115"],
    ["AS:19", "AS 19"],
    ["SA:700", "SA 700"],
    ["IT1961:194J", "Section 194J, Income-tax Act 1961"],
    ["IT2025:393", "Section 393, Income-tax Act 2025"],
    ["GST:16", "Section 16, CGST Act"],
    ["CA2013:135", "Section 135, Companies Act"],
    ["ACT:FEMA", "FEMA"],
  ])("prints %s as %s", (key, printed) => {
    expect(printedKey(key)).toBe(printed);
  });
  it("falls back to the raw key", () => {
    expect(printedKey("ZZZ:9")).toBe("ZZZ:9");
    expect(printedKey("plain")).toBe("plain");
  });
});

describe("matchedCitations", () => {
  const keys = ["CA2013:194J", "GST:194J", "IT1961:194J", "IT2025:194J"];
  it("only keys a result matched, printed once", () => {
    const items = [{ matched_keys: ["IT1961:194J"] }, { matched_keys: ["IT1961:194J"] }];
    expect(matchedCitations({ keys, items })).toEqual(["Section 194J, Income-tax Act 1961"]);
  });
  it("every query key when only concepts were found", () => {
    expect(matchedCitations({ keys: ["INDAS:116"], items: [] })).toEqual(["Ind AS 116"]);
  });
});
