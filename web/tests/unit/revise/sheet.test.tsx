import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queryClient } from "../../../src/api/client";
import RevisePage from "../../../src/pages/revise/RevisePage";
import { ToastProvider } from "../../../src/ui";
import { DOC, NEUTRAL_LIST, NEUTRAL_SHEET } from "../../sheetFixture";

const posted: { url: string; body: unknown }[] = [];

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  posted.length = 0;
  // jsdom has no layout, so it leaves these out.
  Element.prototype.scrollIntoView = vi.fn();
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === "/api/me") return json({ csrf_token: "t", today: "2026-12-14" });
      if (url.pathname === "/api/papers")
        return json([
          { paper: 1, title: "Paper one", chapters: 1, concept_id: 1, items: 0, pages: 0 },
        ]);
      if (url.pathname === "/api/sheets") return json(NEUTRAL_LIST);
      if (url.pathname === "/api/sheets/7") return json(NEUTRAL_SHEET);
      if (url.pathname === `/api/documents/${DOC}`)
        return json({ id: DOC, title: "Neutral study text", page_count: 6 });
      if (url.pathname === "/api/sheets/blocks/103/flags" && request.method === "POST") {
        posted.push({ url: url.pathname, body: await request.json() });
        return json(
          {
            id: 1,
            item_id: null,
            sheet_block_id: 103,
            reason: "x",
            created_at: "2026-12-14T09:00:00Z",
            resolved_at: null,
          },
          201,
        );
      }
      return json({ code: "not_found", status: 404, title: "Not found" }, 404);
    }),
  );
});
afterEach(() => {
  queryClient.clear();
  vi.unstubAllGlobals();
});

function renderAt(path: string) {
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <RevisePage />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

async function openSheet() {
  renderAt("/7");
  await screen.findByRole("heading", { level: 1, name: "Neutral demo unit" });
}

describe("/revise", () => {
  it("lists the paper's units with status and exam frequency", async () => {
    renderAt("/");
    const table = await screen.findByRole("region", { name: "Revision sheets for paper 1" });
    expect(
      within(table).getByRole("link", { name: "Neutral demo unit" }).getAttribute("href"),
    ).toBe("/revise/7");
    expect(within(table).getByText("2 attempts, 14 marks")).toBeTruthy();
    expect(within(table).getByText("Not asked")).toBeTruthy();
  });
});

describe("the sheet view", () => {
  it("labels the sheet as drafted and shows the exam strip, examiner and weightage", async () => {
    await openSheet();
    expect(screen.getAllByText("Drafted summary, check against source")).toHaveLength(1);
    expect(screen.getByText(/Asked in 2 of 6 attempts/)).toBeTruthy();
    expect(screen.getByText(/Invented comment/).tagName).toBe("BLOCKQUOTE");
    expect(screen.getByText(/ICAI declares 10 to 15% of the paper for section I/)).toBeTruthy();
    expect(screen.getByText(/full width is 15% of the paper/)).toBeTruthy();
    await userEvent.click(screen.getByRole("link", { name: "Past exams" }));
    const links = screen.getAllByRole("link", { name: /Q4\(b\), May 2026/ });
    expect(links.length).toBeGreaterThan(1);
    expect(links.every((l) => l.getAttribute("href") === "/library/items/501")).toBe(true);
    const chips = within(screen.getByRole("navigation", { name: "Sections" }));
    expect(chips.getByRole("link", { name: "2 Rates" }).getAttribute("href")).toBe("/7#section-2");
    expect(screen.getByLabelText("Memory aid")).toBeTruthy();
    expect(document.querySelector(".formula math")).not.toBeNull();
  });

  it("shows one section at a time and follows the address", async () => {
    const user = userEvent.setup();
    await openSheet();
    expect(screen.getByRole("heading", { level: 2, name: "1 Widgets" })).toBeTruthy();
    expect(screen.queryByRole("heading", { level: 2, name: "2 Rates" })).toBeNull();
    await user.click(screen.getByRole("link", { name: "Next: Rates" }));
    expect(screen.getByRole("heading", { level: 2, name: "2 Rates" })).toBeTruthy();
    expect(screen.queryByRole("heading", { level: 2, name: "1 Widgets" })).toBeNull();
    await user.click(screen.getByRole("link", { name: "See what the examiner said." }));
    expect(screen.getByRole("heading", { level: 2, name: "What the examiner said" })).toBeTruthy();
  });

  it("recall mode blurs definitions and answers until tapped", async () => {
    const user = userEvent.setup();
    await openSheet();
    expect(screen.queryByRole("button", { name: /^Show definition/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Test yourself" }));
    expect(screen.getByRole("button", { name: "Test yourself" }).getAttribute("aria-pressed")).toBe(
      "true",
    );
    await user.click(screen.getByRole("button", { name: "Show definition of Widget" }));
    expect(screen.queryByRole("button", { name: "Show definition of Widget" })).toBeNull();
    expect(screen.getByText("A small made item.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Show definition of Batch" })).toBeTruthy();
    await user.click(screen.getByRole("link", { name: "2 Rates" }));
    expect(screen.getByRole("button", { name: "Show the answer" })).toBeTruthy();
  });

  it("opens a cited page beside the sheet, by folio or by file page", async () => {
    const user = userEvent.setup();
    await openSheet();
    await user.click(screen.getAllByRole("link", { name: "p. 1.1" })[0]!);
    const panel = await screen.findByRole("complementary", { name: "Source page" });
    expect(await within(panel).findByText(/Neutral study text, p\. 1\.1/)).toBeTruthy();
    expect(within(panel).getByRole("img", { name: "Source page p. 1.1" })).toBeTruthy();
    await user.click(screen.getAllByRole("link", { name: "p. 2 of the file" })[0]!);
    expect(await within(panel).findByText(/Neutral study text, p\. 2 of the file/)).toBeTruthy();
    await user.click(within(panel).getByRole("button", { name: "Close source page" }));
    expect(screen.queryByRole("complementary", { name: "Source page" })).toBeNull();
  });

  it("flags a block", async () => {
    const user = userEvent.setup();
    await openSheet();
    await user.click(screen.getByRole("button", { name: "Flag block: Key terms" }));
    const dialog = await screen.findByRole("dialog", { name: "Flag: Key terms" });
    await user.type(within(dialog).getByRole("textbox"), "Definition is too loose");
    await user.click(within(dialog).getByRole("button", { name: "Raise flag" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]!.body).toEqual({ reason: "Definition is too loose" });
  });
});
