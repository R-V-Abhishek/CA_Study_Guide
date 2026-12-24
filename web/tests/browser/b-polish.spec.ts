// F12 polish lane B: Library, Practice, Mocks, Attention and Search (R2, R3, R10, R12-R16, R18).
// POLISH_SUBJECT is shared by both browsers' runs of the whole suite, so it is only read here.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import {
  expect,
  expectOneMarginColumn,
  expectRowActionsOnFirstLine,
  POLISH_SUBJECT,
  signIn,
  test,
  watchErrors,
} from "./fixtures";

async function applyScheme(page: Page, theme: "light" | "dark") {
  await page.emulateMedia({ colorScheme: theme });
  await page.evaluate((value) => {
    document.documentElement.dataset.theme = value;
  }, theme);
}

async function noHorizontalScroll(page: Page, name: string) {
  await page.setViewportSize({ width: 375, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `${name} at 375 px`).toBeLessThanOrEqual(0);
  await page.setViewportSize({ width: 1280, height: 800 });
}

test.describe("as a throwaway account", () => {
  test.beforeEach(async ({ page }, info) => {
    await signIn(page.request, `dev|lane-b-polish-${info.project.name}`, "Polish B");
  });

  test("Practice rows keep Practise beside the count, named exactly Practise", async ({ page }) => {
    const errors = watchErrors(page);
    for (const width of [1440, 1024]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/practice/choose");
      const tree = page.getByRole("list", { name: "Paper 1 chapters" });
      await expect(tree).toBeVisible();
      await expectRowActionsOnFirstLine(
        page,
        { rows: ".tree-row", title: ".tree-title", actions: ".tree-actions" },
        1,
      );
      const links = tree.getByRole("link", { name: "Practise", exact: true });
      expect(await links.count()).toBeGreaterThan(0);
      // The count and the action never run together as one word.
      const text = await tree.locator(".tree-row-line").first().innerText();
      expect(text).not.toMatch(/questions?Practise/);
    }
    await expectOneMarginColumn(page);
    expect(errors).toEqual([]);
  });

  test("By document hides the empty paper, says so, and is a table with months", async ({
    page,
  }) => {
    await page.goto("/practice/choose");
    const panel = page.getByRole("region", { name: "By document" });
    await expect(panel.getByText(/with no extracted questions (is|are) hidden\./)).toBeVisible();
    await expect(panel.getByRole("cell", { name: "Qp P1" })).toHaveCount(0);
    const table = panel.getByRole("table", { name: "Documents to practise" });
    await expect(table.getByRole("columnheader", { name: "Attempt" })).toBeVisible();
    const body = await table.innerText();
    expect(body).toMatch(/\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) 20\d\d\b/);
    expect(await page.locator("main").innerText()).not.toMatch(/\b20\d\d-\d\d\b/);
    await expectOneMarginColumn(page);
  });

  test("the reader keeps the source page in view and can enlarge it", async ({ page }) => {
    const items = (await (
      await page.request.get("/api/items?q=Inventories%20are%20measured")
    ).json()) as {
      items: { id: number }[];
    };
    await page.setViewportSize({ width: 1280, height: 700 });
    await page.goto(`/library/items/${items.items[0]!.id}`);
    await expect(page.getByRole("heading", { level: 3, name: "Answer" })).toBeVisible();
    await expect(page.getByRole("img", { name: /^Source page/ })).toBeVisible();
    // Make the text column taller than the screen so there is something to scroll past.
    await page.evaluate(() => {
      const filler = document.createElement("div");
      filler.style.height = "2500px";
      document.querySelector(".item-text")?.append(filler);
    });
    const end = page.locator(".split-end");
    const widthBefore = (await end.boundingBox())!.width;
    await page.mouse.wheel(0, 1000);
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(900);
    const box = (await end.boundingBox())!;
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.y).toBeLessThan(200);
    const toggle = page.getByRole("button", { name: "Larger page" });
    await expect(toggle).toHaveAttribute("aria-pressed", "false");
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-pressed", "true");
    await expect
      .poll(async () => (await end.boundingBox())!.width)
      .toBeGreaterThan(widthBefore + 80);
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-pressed", "false");
  });

  test("searching a key lists concepts and prints the key as written", async ({ page }) => {
    await page.goto("/library/search");
    await page.getByLabel("Search the library").fill("Ind AS 116");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page).toHaveURL(/search\?q=Ind(\+|%20)AS(\+|%20)116/);
    const concepts = page.getByRole("region", { name: "Concepts" });
    await expect(concepts.getByRole("link").first()).toBeVisible();
    expect(await concepts.getByRole("link").count()).toBeGreaterThan(0);
    await expect(page.getByText(/Found by citation: .*Ind AS 116/)).toBeVisible();
    const text = await page.locator("main").innerText();
    expect(text).not.toContain("INDAS:");
    expect(await page.locator(".key-chip").count()).toBe(0);
    await expectOneMarginColumn(page);
  });

  test("the search button lines up with the input", async ({ page }) => {
    await page.goto("/library/search");
    const input = (await page.getByLabel("Search the library").boundingBox())!;
    const button = (await page.getByRole("button", { name: "Search" }).boundingBox())!;
    const inputMid = input.y + input.height / 2;
    expect(Math.abs(button.y + button.height / 2 - inputMid)).toBeLessThan(4);
  });

  test("Study opens a paper's chapters straight away, with their counts", async ({ page }) => {
    await page.goto("/library");
    const tree = page.getByRole("list", { name: "Paper 1 chapters" });
    await expect(tree.getByRole("button", { name: "Collapse Module 1" })).toBeVisible();
    await expect(tree.getByText(/^[\d,]+ questions?$/).first()).toBeVisible();
    await page
      .getByRole("navigation", { name: "Papers" })
      .getByRole("link")
      .filter({ hasText: "4" })
      .click();
    await expect(page.getByRole("list", { name: "Paper 4 chapters" })).toBeVisible();
  });

  test("Attention explains extract problems in sentences", async ({ page }) => {
    await page.goto("/attention");
    await expect(page.getByRole("heading", { level: 1, name: "Content problems" })).toBeVisible();
    await expect(page.locator(".problem-list li").first()).toBeVisible();
    expect(await page.locator("main").innerText()).not.toMatch(/\b(mcq|pairing|marks):/);
    const title = await page.locator(".problem-list li").first().getAttribute("title");
    expect(title).toMatch(/: /);
    await expectOneMarginColumn(page);
  });

  test("axe finds no serious problems and 375 px has no sideways scroll", async ({ page }) => {
    const items = (await (
      await page.request.get("/api/items?q=Inventories%20are%20measured")
    ).json()) as {
      items: { id: number }[];
    };
    const targets: [string, string, string | RegExp][] = [
      ["Study", "/library", "Study"],
      ["Search", "/library/search?q=Ind%20AS%20116", "Search"],
      ["Reader", `/library/items/${items.items[0]!.id}`, /./],
      ["Practice", "/practice", "Practice"],
      ["Choose questions", "/practice/choose", "Choose questions"],
      ["Timed papers", "/mocks", "Timed papers"],
      ["Content problems", "/attention", "Content problems"],
    ];
    for (const theme of ["light", "dark"] as const) {
      for (const [name, path, heading] of targets) {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
        await expect(page.getByRole("status").filter({ hasText: /Loading/ })).toHaveCount(0);
        await applyScheme(page, theme);
        const { violations } = await new AxeBuilder({ page }).analyze();
        const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
        expect(serious, `${name} ${theme}: ${JSON.stringify(serious, null, 2)}`).toEqual([]);
        if (theme === "light") await noHorizontalScroll(page, name);
      }
    }
  });
});

test.describe("as the polish account (read only)", () => {
  test.beforeEach(async ({ page }) => {
    await signIn(page.request, POLISH_SUBJECT, "Polish");
  });

  test("Mocks names the imported mock with its paper and no time of day", async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto("/mocks");
    const history = page.getByRole("region", { name: "Your results" });
    await expect(history.getByText("MTP Series 1 (Sep 2026), Paper 4")).toBeVisible();
    await expect(history.getByText("65 / 100", { exact: true })).toBeVisible();
    await expect(history.getByRole("link", { name: /Resume/ })).toHaveCount(0); // a v1 score
    expect(await history.innerText()).not.toContain("00:00");
    expect(await history.innerText()).not.toContain("Imported from v1");
    // Each date stays on one line.
    const dates = history.locator(".chapter-list-pages");
    expect(await dates.count()).toBeGreaterThan(0);
    for (const date of await dates.all()) {
      const lines = await date.evaluate((el) => {
        const range = document.createRange();
        range.selectNodeContents(el);
        const tops = new Set([...range.getClientRects()].map((r) => Math.round(r.top)));
        return tops.size;
      });
      expect(lines).toBe(1);
    }
    const start = page.getByRole("table", { name: "Papers you can take against the clock" });
    for (const paper of ["FR", "AFM", "Audit", "DT", "IDT", "IBS"])
      await expect(start.getByRole("columnheader", { name: paper, exact: true })).toBeVisible();
    expect(await start.innerText()).toMatch(
      /\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) 20\d\d\b/,
    );
    expect(await page.locator("main").innerText()).not.toMatch(/\b20\d\d-\d\d\b/);
    expect(errors).toEqual([]);
  });
});
