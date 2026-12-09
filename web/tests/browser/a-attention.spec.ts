// F1 lane A, Attention: exit 8 (one-click tag, flag raise and resolve), exit 10 for its pages.
import AxeBuilder from "@axe-core/playwright";
import type { APIRequestContext, Page } from "@playwright/test";
import { expect, expectOneMarginColumn, signIn, test, watchErrors } from "./fixtures";

test.beforeEach(async ({ page }, info) => {
  await signIn(page.request, `dev|lane-a-attention-${info.project.name}`, "Attention");
});

async function applyScheme(page: Page, theme: "light" | "dark") {
  await page.emulateMedia({ colorScheme: theme });
  await page.evaluate((value) => {
    document.documentElement.dataset.theme = value;
  }, theme);
}

async function counts(request: APIRequestContext) {
  const response = await request.get("/api/attention?limit=1");
  return ((await response.json()) as { counts: Record<string, number> }).counts;
}

test("one click tags a leftover: the count drops by one and the item shows a manual tag", async ({
  page,
  browserName,
}) => {
  // The neutral seed has one leftover and the database is shared by both browsers: chromium
  // (which runs first) uses it. A second leftover in the seed would lift this.
  test.skip(browserName !== "chromium", "the seed's only leftover is used by the chromium run");
  const errors = watchErrors(page);
  const before = (await counts(page.request)).leftover!;
  expect(before).toBeGreaterThan(0);
  await page.goto("/attention");
  await page.getByRole("tab", { name: /^Leftovers/ }).click();
  await expect(page.getByRole("tab", { name: `Leftovers (${before})` })).toBeVisible();
  const tag = page.getByRole("button", { name: /^Tag as / }).first();
  await expect(tag).toBeVisible();
  await page.getByRole("button", { name: "Choose another concept" }).first().click();
  const picker = page.getByRole("textbox", { name: /^Tag item / });
  await picker.fill("zzzzzzzz");
  await expect(page.getByText(/No concepts match/)).toBeVisible();
  await picker.fill("Inventories");
  await expect(
    page.getByRole("list", { name: "Matching concepts" }).getByRole("button").first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close the concept picker" }).click();
  const row = page.locator(".margin-row", { has: tag });
  const href = await row.getByRole("link").first().getAttribute("href");
  await tag.click();
  await expect(page.getByRole("tab", { name: `Leftovers (${before - 1})` })).toBeVisible();
  expect((await counts(page.request)).leftover).toBe(before - 1);
  await page.goto(href!);
  await expect(page.getByText("by you").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("a flag raised in the reader appears on Attention and can be resolved", async ({ page }) => {
  const found = (await (
    await page.request.get("/api/items?q=Inventories%20are%20measured")
  ).json()) as { items: { id: number }[] };
  const id = found.items[0]!.id;
  await page.goto(`/library/items/${id}`);
  await page.getByLabel("What is wrong with this item?").fill("Option B looks wrong");
  await page.getByRole("button", { name: "Raise flag" }).click();
  await expect(page.getByText("Flag raised")).toBeVisible();
  await expect(page.getByText("1 open flag")).toBeVisible();

  await page.goto("/attention?tab=flag");
  const flags = (await counts(page.request)).flag!;
  expect(flags).toBeGreaterThan(0);
  await expect(page.getByRole("tab", { name: `Your flags (${flags})` })).toBeVisible();
  await expect(page.getByText("Option B looks wrong")).toBeVisible();
  await page.getByRole("button", { name: "Resolve flag" }).first().click();
  await expect(page.getByText("Flag resolved")).toBeVisible();
  await expect(page.getByText("Option B looks wrong")).toHaveCount(0);
  expect((await counts(page.request)).flag).toBe(flags - 1);
});

test("tabs, filters and the sources view work", async ({ page }) => {
  await page.goto("/attention");
  const tabs = page.getByRole("tablist", { name: "Kinds of attention" });
  await expect(tabs.getByRole("tab", { name: /^Extract problems \(\d+\)$/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /MCQ 4|question|mcq/i }).first()).toBeVisible();
  await page.getByLabel("Paper").selectOption("4");
  await expect(page).toHaveURL(/paper=4/);
  await page.getByLabel("Paper").selectOption("");
  await tabs.getByRole("tab", { name: /^Extract problems/ }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(tabs.getByRole("tab", { name: /^Leftovers/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );

  await page.getByRole("link", { name: "Sources and ingest status" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Sources" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Recent ingest runs" })).toBeVisible();
  await expect(page.getByRole("region", { name: /completeness$/ }).first()).toBeVisible();
  await expect(page.getByText(/^(ok|partial|missing|not yet published)/).first()).toBeVisible();
  expect(await page.getByRole("row").count()).toBeGreaterThan(3);
});

const PATHS = [
  ["Attention", "/attention", "Attention"],
  ["Leftovers", "/attention?tab=leftover", "Attention"],
  ["Flags", "/attention?tab=flag", "Attention"],
  ["Sources", "/attention/sources", "Sources"],
] as const;

for (const theme of ["light", "dark"] as const) {
  test(`axe finds no serious problems on the Attention pages in ${theme}`, async ({ page }) => {
    for (const [name, path, heading] of PATHS) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      await expect(page.getByRole("status")).toHaveCount(0, { timeout: 10_000 });
      await applyScheme(page, theme);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, `${name}: ${JSON.stringify(serious, null, 2)}`).toEqual([]);
    }
  });
}

test("the Attention pages keep one margin column and do not scroll sideways at 375 px", async ({
  page,
}) => {
  await page.goto("/attention");
  await expect(page.getByRole("main").locator("a[href^='/library/items/']").first()).toBeVisible();
  await expectOneMarginColumn(page);
  await page.setViewportSize({ width: 375, height: 800 });
  for (const [name, path, heading] of PATHS) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await expect(page.getByRole("status")).toHaveCount(0, { timeout: 10_000 });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, name).toBeLessThanOrEqual(0);
  }
});
