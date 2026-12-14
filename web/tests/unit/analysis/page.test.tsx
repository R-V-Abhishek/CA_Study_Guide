import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queryClient } from "../../../src/api/client";
import AnalysisPage from "../../../src/pages/analysis/AnalysisPage";
import { ExamLinksPanel, ExaminerCommentsPanel } from "../../../src/pages/analysis/ItemPanels";
import { RiskCard } from "../../../src/pages/analysis/RiskViews";
import { chapterAnalysis, comments, examLinks, never, risk, slotMap } from "./fixtures";

type Handler = (path: string) => Response;
let handler: Handler;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": status === 200 ? "application/json" : "application/problem+json" },
  });
}
const notBuilt = () =>
  json({ type: "about:blank", title: "Not built", status: 501, code: "not_built" }, 501);

beforeEach(() => {
  queryClient.clear();
  handler = () => notBuilt();
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => Promise.resolve(handler(new URL(request.url).pathname))),
  );
});
afterEach(() => vi.unstubAllGlobals());

const page = (path: string) =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/analysis/*" element={<AnalysisPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe("AnalysisPage", () => {
  it("says history, not a forecast, and shows the slot map for a paper", async () => {
    handler = (path) => (path === "/api/analysis/papers/2/slots" ? json(slotMap) : notBuilt());
    page("/analysis/2");
    expect(screen.getByText(/History, not a forecast\./)).toBeTruthy();
    expect(await screen.findByRole("table", { name: /question number by attempt/ })).toBeTruthy();
    expect(screen.getByText(/n = 6 attempts\. Mark rule v1, built/)).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Slot map", selected: true })).toBeTruthy();
  });

  it("switches views and requests only that view's data", async () => {
    const asked: string[] = [];
    handler = (path) => {
      asked.push(path);
      return path.endsWith("/chapters") ? json(chapterAnalysis) : json(slotMap);
    };
    page("/analysis/2");
    await screen.findByRole("table", { name: /question number by attempt/ });
    await userEvent.click(screen.getByRole("tab", { name: "ABC" }));
    expect(await screen.findByText(/top 50% of cumulative mean marks/)).toBeTruthy();
    expect(asked).toEqual(["/api/analysis/papers/2/slots", "/api/analysis/papers/2/chapters"]);
  });

  it("shows a quiet not-built state on 501", async () => {
    page("/analysis/2");
    expect(await screen.findByText("This analysis is not built yet.")).toBeTruthy();
  });

  it("shows 'not analysed yet' when generated_at is null", async () => {
    handler = () => json({ ...slotMap, ...never, rows: [], attempts: [] });
    page("/analysis/3");
    expect(await screen.findByText("Not analysed yet.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("shows a real failure as a problem, not as 'not built'", async () => {
    handler = () =>
      json({ type: "about:blank", title: "Forbidden", status: 403, code: "forbidden" }, 403);
    page("/analysis/2");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText("This analysis is not built yet.")).toBeNull();
  });

  it("the index lists marks at risk and links each paper", async () => {
    handler = () => json(risk);
    page("/analysis");
    expect(await screen.findByRole("table", { name: "Chapters by marks at risk" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Paper 6" }).getAttribute("href")).toBe("/analysis/6");
  });

  it("an unknown paper goes back to the index", async () => {
    handler = () => json(risk);
    page("/analysis/9");
    expect(await screen.findByRole("table", { name: "Chapters by marks at risk" })).toBeTruthy();
  });

  it("the common-mistakes view asks for one chapter's comments", async () => {
    const asked: string[] = [];
    handler = (path) => {
      asked.push(path);
      return path.endsWith("/comments")
        ? json({
            n: 6,
            rule_version: 1,
            generated_at: chapterAnalysis.generated_at,
            item_id: null,
            comments: [],
          })
        : json(chapterAnalysis);
    };
    page("/analysis/2?view=mistakes");
    expect(
      await screen.findByText("No examiner's comments are linked to this chapter."),
    ).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "Chapter" })).toBeTruthy();
    expect(asked).toContain("/api/analysis/papers/2/comments");
  });
});

describe("RiskCard", () => {
  it("lists the top chapters on Today", async () => {
    handler = () => json(risk);
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <div className="page">
            <RiskCard />
          </div>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Highest value next" })).toBeTruthy();
    expect(await screen.findByRole("link", { name: "Audit planning" })).toBeTruthy();
  });

  it("is quiet on 501", async () => {
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <RiskCard />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("This analysis is not built yet.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("item panels with data", () => {
  const panels = (
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <div className="page">
          <ExamLinksPanel itemId={600} />
          <ExaminerCommentsPanel itemId={600} />
        </div>
      </MemoryRouter>
    </QueryClientProvider>
  );

  it("fetch each panel's endpoint and show both", async () => {
    const asked: string[] = [];
    handler = (path) => {
      asked.push(path);
      return json(path.endsWith("/exam-links") ? examLinks : comments);
    };
    render(panels);
    expect(await screen.findByText("Asked in exam: May 2025 Q3")).toBeTruthy();
    expect(await screen.findByText(/ignored the scoping/)).toBeTruthy();
    expect(asked.sort()).toEqual(["/api/items/600/exam-links", "/api/items/600/examiner-comments"]);
  });

  it("stay silent when the analysis is not built", async () => {
    const { container } = render(panels);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(container.textContent).toBe("");
  });
});
