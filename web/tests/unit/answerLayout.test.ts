// The S2 answer-layout rules (F12-2 (c)) on invented text; no ICAI content in the repo.
import { describe, expect, it } from "vitest";
import { answerBlocks, isFigure } from "../../src/features/items/answerLayout";

const STATEMENT = `Statement of cost
Particulars   Amount (₹)
Opening stock   1,20,000
Add: Purchases made during the   4,80,000
year [Note 1]
Carriage inwards   20,000
Cost of goods sold   (1,50,000)
Notes:
(i)   Purchases are recorded at invoice value net of trade discount, as the policy
requires, and exclude recoverable taxes.
(ii)   Carriage inwards is part of cost.`;

describe("answerBlocks", () => {
  it("lays out space-aligned lines as a table and keeps the rest as paragraphs", () => {
    const blocks = answerBlocks(STATEMENT);
    expect(blocks.map((b) => b.type)).toEqual([
      "paragraph",
      "table",
      "paragraph",
      "paragraph",
      "paragraph",
    ]);
    const table = blocks[1];
    if (table?.type !== "table") throw new Error("expected a table");
    expect(table.rows.map((r) => r.cells)).toEqual([
      ["Particulars", "Amount (₹)"],
      ["Opening stock", "1,20,000"],
      // A wrapped label: a plain line between two rows continues the previous label.
      ["Add: Purchases made during the year [Note 1]", "4,80,000"],
      ["Carriage inwards", "20,000"],
      ["Cost of goods sold", "(1,50,000)"],
    ]);
  });

  it("does not treat a list marker followed by spaces as a table column", () => {
    const blocks = answerBlocks(STATEMENT).slice(3);
    expect(blocks).toEqual([
      {
        type: "paragraph",
        text: "(i) Purchases are recorded at invoice value net of trade discount, as the policy requires, and exclude recoverable taxes.",
      },
      { type: "paragraph", text: "(ii) Carriage inwards is part of cost." },
    ]);
  });

  it("reflows hard-wrapped prose and splits after a short sentence end or a heading", () => {
    const prose = [
      "The entity recognises revenue when it transfers control of the goods to",
      "the customer, which here happens on delivery at the customer's warehouse.",
      "That is the answer.",
      "Accounting by the buyer",
      "The buyer recognises the goods as inventory when control passes to it.",
    ].join("\n");
    expect(answerBlocks(prose)).toEqual([
      {
        type: "paragraph",
        text: "The entity recognises revenue when it transfers control of the goods to the customer, which here happens on delivery at the customer's warehouse. That is the answer.",
      },
      { type: "paragraph", text: "Accounting by the buyer" },
      {
        type: "paragraph",
        text: "The buyer recognises the goods as inventory when control passes to it.",
      },
    ]);
  });

  it("returns nothing for empty text", () => {
    expect(answerBlocks("")).toEqual([]);
  });
});

describe("isFigure", () => {
  it.each(["1,20,000", "(1,50,000)", "₹ 31,06,079", "12.5%", "Nil", "Dr.", "587.25"])(
    "%s is a figure",
    (cell) => expect(isFigure(cell)).toBe(true),
  );
  it.each(["Opening stock", "USD 20,00,000 more", "Note 1"])("%s is not", (cell) =>
    expect(isFigure(cell)).toBe(false),
  );
});
