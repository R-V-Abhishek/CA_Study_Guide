import { describe, expect, test } from "vitest";
import {
  displayTitle,
  formatDate,
  formatShortDate,
  formatMonth,
  formatDateTime,
  formatDay,
  formatNumber,
  formatPercent,
  formatRupees,
  formatWeekday,
} from "../../src/lib/format";

describe("format", () => {
  test("days read like 6 Dec 2026, with fixed month names", () => {
    expect(formatDay("2026-12-06")).toBe("6 Dec 2026");
    expect(formatDay("2026-09-16")).toBe("16 Sep 2026");
    expect(formatDay("2027-05-02", { year: false })).toBe("2 May");
    expect(() => formatDay("6/12/2026")).toThrow(RangeError);
  });

  test("weekday ignores the browser zone", () => {
    expect(formatWeekday("2026-12-07")).toBe("Mon");
  });

  test("timestamps are shown in Asia/Kolkata", () => {
    // 20:00 UTC on 6 Dec is 01:30 on 7 Dec in India
    expect(formatDateTime("2026-12-06T20:00:00Z")).toBe("7 Dec 2026, 01:30");
  });

  test("figures use Indian grouping", () => {
    expect(formatNumber(100000)).toBe("1,00,000");
    expect(formatNumber("1234567.5")).toBe("12,34,567.5");
    expect(formatNumber(20, 1)).toBe("20.0");
    expect(formatPercent(13.5)).toBe("13.50%");
  });

  test("rupees never wrap", () => {
    expect(formatRupees(1000)).toBe("₹ 1,000");
  });

  test("a timestamp's date alone, in Asia/Kolkata", () => {
    expect(formatDate("2026-12-06T20:00:00Z")).toBe("7 Dec 2026");
  });

  test("attempt months read as words", () => {
    expect(formatMonth("2026-05")).toBe("May 2026");
    expect(() => formatMonth("May 2026")).toThrow(RangeError);
  });

  test("ALL CAPS titles read in sentence case, keeping acronyms", () => {
    expect(displayTitle("IND AS ON LEASES IN THE FINANCIAL STATEMENTS")).toBe(
      "Ind AS on leases in the financial statements",
    );
    expect(displayTitle("AUDIT OF NON-BANKING COMPANIES (NBFCS) & BANKS")).toBe(
      "Audit of non-banking companies (NBFCs) & banks",
    );
    expect(displayTitle("OTHER INDIAN STANDARDS UNDER FTP")).toBe(
      "Other Indian standards under FTP",
    );
    expect(displayTitle("TDS")).toBe("TDS"); // too short to be a printed heading
    expect(displayTitle("Revenue under Ind AS 115")).toBe("Revenue under Ind AS 115");
  });
});

describe("formatShortDate", () => {
  const now = new Date("2026-12-12T06:00:00Z");
  test("drops the year of now", () => {
    expect(formatShortDate("2026-09-30T06:00:00Z", now)).toBe("30 Sep");
  });
  test("keeps any other year", () => {
    expect(formatShortDate("2025-09-30T06:00:00Z", now)).toBe("30 Sep 2025");
  });
});
