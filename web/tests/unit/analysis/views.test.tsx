import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import {
  Abc,
  Declared,
  Heatmap,
  SkipRisk,
  TypeMix,
} from "../../../src/pages/analysis/ChapterViews";
import { ExamLinksView, ExaminerCommentsView } from "../../../src/pages/analysis/ItemPanels";
import { MockAnalyticsBody } from "../../../src/pages/analysis/MockAnalytics";
import { Overlap, Provisions } from "../../../src/pages/analysis/ProvisionViews";
import { Coverage, RiskList, WorthNext } from "../../../src/pages/analysis/RiskViews";
import { SlotGrid } from "../../../src/pages/analysis/SlotGrid";
import {
  chapterAnalysis,
  comments,
  examLinks,
  mockAnalysis,
  overlap,
  paper6Chapters,
  provisions,
  risk,
  slotMap,
} from "./fixtures";

const inRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("SlotGrid", () => {
  it("shows chapters, marks, kind, parts, choice, OR and unattributed marks per cell", () => {
    inRouter(<SlotGrid data={slotMap} />);
    const table = screen.getByRole("table", { name: /question number by attempt/ });
    expect(within(table).getByText("Q1")).toBeTruthy();
    expect(within(table).getByText("compulsory")).toBeTruthy();
    expect(within(table).getByText("May 2024 (descriptive only)")).toBeTruthy();
    expect(within(table).getByText(/parts \(a\) \(b\)/)).toBeTruthy();
    expect(
      within(table).getByText(/choice: 4 of Q2-Q6 · has OR · 6 marks unattributed/),
    ).toBeTruthy();
    expect(within(table).getAllByText("either")).toHaveLength(2);
    expect(within(table).getByText("Q1 (compulsory): Audit planning in 2 of 2")).toBeTruthy();
    expect(screen.getByText(/6 marks across these papers are not attributed/)).toBeTruthy();
    expect(screen.getByText(/2 items are under review and not counted/)).toBeTruthy();
  });

  it("links each cell to its item and its source page", () => {
    inRouter(<SlotGrid data={slotMap} />);
    const open = screen.getByRole("link", { name: "Open Q1, May 2024" });
    expect(open.getAttribute("href")).toBe("/library/items/501");
    const source = screen.getByRole("link", { name: "Source page of Q1, May 2024" });
    expect(source.getAttribute("href")).toBe("/library/documents/90/pages/3");
  });

  it("shows the source papers for a P6 cell and a dash where a number is missing", () => {
    inRouter(<SlotGrid data={slotMap} />);
    expect(screen.getByRole("link", { name: "Paper 1" }).getAttribute("href")).toBe("/analysis/1");
    expect(screen.getByRole("link", { name: "Paper 4" })).toBeTruthy();
    expect(screen.getAllByText("—")).toHaveLength(1); // Q2 in May 2024
  });

  it("says so when no questions are held", () => {
    inRouter(<SlotGrid data={{ ...slotMap, rows: [] }} />);
    expect(screen.getByText("No exam questions held for this paper.")).toBeTruthy();
  });
});

describe("chapter views", () => {
  it("heatmap: asked k of n, mean, range, last asked, trend only when present", () => {
    inRouter(<Heatmap data={chapterAnalysis} />);
    const rows = screen.getAllByRole("row");
    const audit = within(rows[1]!);
    expect(audit.getByText("5 of 6")).toBeTruthy();
    expect(audit.getByText("12.5")).toBeTruthy();
    expect(audit.getByText("0 to 20")).toBeTruthy();
    expect(audit.getByText("May 2025, 1 attempt ago")).toBeTruthy();
    expect(audit.getByText("rising")).toBeTruthy();
    const leases = within(rows[2]!);
    expect(leases.getByText("1 of 6")).toBeTruthy();
    expect(leases.getByText("never")).toBeTruthy();
    expect(leases.queryByText("rising")).toBeNull();
  });

  it("declared: flags a section outside ICAI's range", () => {
    inRouter(<Declared data={chapterAnalysis} />);
    expect(screen.getByText("above the range")).toBeTruthy();
    expect(screen.getByText("within")).toBeTruthy();
    expect(screen.getByText("10% to 20%")).toBeTruthy();
  });

  it("ABC: discloses the rule and shows marks per page where known", () => {
    inRouter(<Abc data={chapterAnalysis} />);
    expect(screen.getByText(/top 50% of cumulative mean marks/)).toBeTruthy();
    expect(screen.getByText("0.31")).toBeTruthy();
    expect(screen.getByText("A")).toBeTruthy();
    expect(screen.getByText("C")).toBeTruthy();
  });

  it("type mix and skip risk list their figures", () => {
    inRouter(<TypeMix data={chapterAnalysis} />);
    expect(screen.getAllByText("4, 6")).toHaveLength(2);
  });

  it("skip risk explains itself and lists marks lost", () => {
    inRouter(<SkipRisk data={chapterAnalysis} />);
    expect(screen.getByText(/history, not advice to skip/)).toBeTruthy();
    expect(screen.getAllByText("12").length).toBeGreaterThan(0);
  });

  it("P6 has no chapter heatmap", () => {
    inRouter(<Heatmap data={paper6Chapters} />);
    expect(screen.getByText("Paper 6 has no chapter view.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("provisions and overlap", () => {
  it("provisions: by marks and attempts, with topics", () => {
    inRouter(<Provisions data={provisions} />);
    expect(screen.getByText("SA 701")).toBeTruthy();
    expect(screen.getByText("4 of 6")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Audit planning" })).toBeTruthy();
  });

  it("overlap: share against the base rate, blank share when nothing was covered", () => {
    inRouter(<Overlap data={overlap} />);
    expect(screen.getByText("75%")).toBeTruthy();
    expect(screen.getAllByText("60%")).toHaveLength(2);
    expect(screen.getByText("4 of 5")).toBeTruthy();
  });
});

describe("marks at risk", () => {
  it("the next chapters are listed by marks at risk, each a link", () => {
    inRouter(<WorthNext data={risk} />);
    const list = screen.getByRole("list", { name: "Worth the most marks next" });
    expect(within(list).getAllByRole("link")).toHaveLength(risk.next.length);
    expect(within(list).getAllByText("9 marks").length).toBeGreaterThan(0); // 8.8 at risk
  });

  it("coverage shows covered of expected marks for each paper", () => {
    inRouter(<Coverage data={risk} />);
    const list = screen.getByRole("list", { name: "Marks covered by paper" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(risk.papers.length);
  });

  it("no chapters is an empty state", () => {
    inRouter(<WorthNext data={{ ...risk, next: [] }} />);
    expect(screen.getByText("Nothing at risk yet.")).toBeTruthy();
  });

  it("the full list shows the rule, paper coverage and every chapter", () => {
    inRouter(<RiskList data={risk} />);
    expect(screen.getByText(/shrunk by k/)).toBeTruthy();
    expect(screen.getByText("40%")).toBeTruthy();
    expect(screen.getByRole("table", { name: "Chapters by marks at risk" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Other" })).toBeTruthy();
    expect(screen.getByText("none yet")).toBeTruthy();
  });
});

describe("item panels", () => {
  it("exam links: asked in exam and repeat of as badges, similar quietly", () => {
    inRouter(<ExamLinksView data={examLinks} />);
    expect(screen.getByText("Asked in exam: May 2025 Q3")).toBeTruthy();
    expect(screen.getByText("Repeat of: May 2024 Q1")).toBeTruthy();
    expect(screen.getByText(/^Similar:/)).toBeTruthy();
    const links = screen.getAllByRole("link", { name: "Open that question" });
    expect(links.map((l) => l.getAttribute("href"))).toEqual([
      "/library/items/502",
      "/library/items/501",
    ]);
    expect(screen.getByRole("link", { name: "May 2025 Q5" }).getAttribute("href")).toBe(
      "/library/items/503",
    );
  });

  it("exam links render nothing when empty", () => {
    const { container } = inRouter(<ExamLinksView data={{ ...examLinks, links: [] }} />);
    expect(container.textContent).toBe("");
  });

  it("examiner's comments: text, topic phrase, via link, source page", () => {
    inRouter(<ExaminerCommentsView data={comments} />);
    expect(screen.getByText(/ignored the scoping/)).toBeTruthy();
    expect(screen.getByText(/This question is based on SA 300/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "May 2025 Q3" }).getAttribute("href")).toBe(
      "/library/items/502",
    );
    expect(screen.getByRole("link", { name: "Source page 12" }).getAttribute("href")).toBe(
      "/library/documents/99/pages/12",
    );
    expect(screen.getByText("May 2024 paper")).toBeTruthy(); // a paper-level comment
    expect(screen.getAllByText(/Shown through the exam question/)).toHaveLength(1);
  });

  it("examiner's comments render nothing when empty", () => {
    const { container } = inRouter(<ExaminerCommentsView data={{ ...comments, comments: [] }} />);
    expect(container.textContent).toBe("");
  });
});

describe("mock analytics", () => {
  it("shows pace against the 1.8 minute budget, slots and chapters", () => {
    inRouter(<MockAnalyticsBody data={mockAnalysis} />);
    expect(screen.getByText("2.40 min per mark")).toBeTruthy();
    expect(screen.getByText(/against a budget of 1.8 \(over the budget\)/)).toBeTruthy();
    expect(screen.getByText("10 of 16")).toBeTruthy();
    expect(screen.getByText("Not attributed to a chapter")).toBeTruthy();
    expect(screen.getByText("12 of 20")).toBeTruthy();
  });

  it("says so when no times were recorded", () => {
    inRouter(
      <MockAnalyticsBody data={{ ...mockAnalysis, minutes_per_mark: null, seconds: null }} />,
    );
    expect(screen.getByText("No answer times were recorded for this mock.")).toBeTruthy();
  });
});
