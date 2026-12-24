// R1 lane C: /revise and the sheet view. The sheets API is mocked at the network edge with the
// neutral invented sheet (tests/sheetFixture.ts), so this runs before the backend lands.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { DOC, NEUTRAL_LIST, NEUTRAL_SHEET, PIXEL_PNG } from "../sheetFixture";
import { expect, signIn, test, watchErrors } from "./fixtures";

const flags: unknown[] = [];

async function mockSheets(page: Page) {
  flags.length = 0;
  await page.route(
    (url) =>
      url.pathname.startsWith("/api/sheets") || url.pathname.startsWith(`/api/documents/${DOC}`),
    async (route) => {
      const request = route.request();
      const { pathname } = new URL(request.url());
      if (pathname === "/api/sheets") return route.fulfill({ json: NEUTRAL_LIST });
      if (pathname === "/api/sheets/7") return route.fulfill({ json: NEUTRAL_SHEET });
      if (pathname === "/api/sheets/blocks/103/flags") {
        flags.push(request.postDataJSON());
        return route.fulfill({
          status: 201,
          json: {
            id: 1,
            item_id: null,
            sheet_block_id: 103,
            reason: "x",
            created_at: "2026-12-14T09:00:00Z",
            resolved_at: null,
          },
        });
      }
      if (pathname === `/api/documents/${DOC}`)
        return route.fulfill({ json: { id: DOC, title: "Neutral study text", page_count: 6 } });
      if (pathname.startsWith(`/api/documents/${DOC}/pages/`))
        return route.fulfill({ body: PIXEL_PNG, contentType: "image/png" });
      return route.fallback();
    },
  );
}

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|revise", "Reviser");
  await mockSheets(page);
});

async function applyScheme(page: Page, theme: "light" | "dark") {
  await page.emulateMedia({ colorScheme: theme });
  await page.evaluate((value) => {
    document.documentElement.dataset.theme = value;
  }, theme);
}

async function openSheet(page: Page) {
  await page.goto("/revise/7");
  await expect(page.getByRole("heading", { level: 1, name: "Neutral demo unit" })).toBeVisible();
}

test("the sheet list shows each unit with its status and exam frequency", async ({ page }) => {
  await page.goto("/revise?paper=1");
  const table = page.getByRole("region", { name: "Revision sheets for paper 1" });
  await expect(table.getByRole("link", { name: "Neutral demo unit" })).toBeVisible();
  await expect(table.getByText("2 attempts, 14 marks")).toBeVisible();
  await table.getByRole("link", { name: "Neutral demo unit" }).click();
  await expect(page).toHaveURL(/\/revise\/7$/);
});

for (const theme of ["light", "dark"] as const) {
  test(`axe finds no serious problems on the list and the sheet in ${theme}`, async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto("/revise?paper=1");
    await expect(page.getByRole("link", { name: "Neutral demo unit" })).toBeVisible();
    await applyScheme(page, theme);
    for (const where of ["list", "sheet", "second section", "past exams", "source open"]) {
      if (where === "sheet") await openSheet(page);
      if (where === "second section") await page.getByRole("link", { name: "2 Rates" }).click();
      if (where === "past exams")
        await page.getByRole("link", { name: "Past exams", exact: true }).click();
      if (where === "source open") {
        await page.getByRole("link", { name: "1 Widgets" }).click();
        await page.getByRole("link", { name: "p. 1.1" }).first().click();
        await expect(page.getByRole("img", { name: "Source page p. 1.1" })).toBeVisible();
      }
      await applyScheme(page, theme);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, `${where}: ${JSON.stringify(serious, null, 2)}`).toEqual([]);
    }
    expect(errors.filter((e) => !e.includes("404"))).toEqual([]);
  });
}

test("recall mode hides definitions until tapped, and print shows them all", async ({ page }) => {
  await openSheet(page);
  await page.getByRole("button", { name: "Test yourself" }).click();
  const hidden = page.getByRole("button", { name: "Show definition of Widget" });
  await expect(hidden).toBeVisible();
  await expect(page.getByText("A small made item.")).toHaveCSS("filter", /blur/);
  await hidden.click();
  await expect(page.getByText("A small made item.")).toHaveCSS("filter", "none");
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("navigation", { name: "Main" })).toBeHidden();
  await expect(page.getByRole("button", { name: "Test yourself" })).toBeHidden();
  await expect(page.getByText("A small made item.")).toBeVisible();
  const batch = page.getByText("A set of widgets made together.");
  await expect(batch).toHaveCSS("filter", "none");
  // Paper gets every section, not only the one on screen.
  await expect(page.getByRole("heading", { name: "2 Rates" })).toBeVisible();
  await expect(page.getByText("5 widgets an hour")).toBeVisible();
});

test("a citation opens its page beside the sheet, with the folio or the file page", async ({
  page,
}) => {
  await openSheet(page);
  await page.getByRole("link", { name: "p. 1.1" }).first().click();
  const panel = page.getByRole("complementary", { name: "Source page" });
  await expect(panel.getByText(/Neutral study text, p\. 1\.1/)).toBeVisible();
  await expect(panel.getByRole("img", { name: "Source page p. 1.1" })).toBeVisible();
  // Side by side: the panel sits to the right of the sheet.
  const [sheet, source] = await Promise.all([
    page.getByRole("heading", { level: 2, name: "1 Widgets" }).boundingBox(),
    panel.boundingBox(),
  ]);
  expect(source!.x).toBeGreaterThan(sheet!.x);
  await page.getByRole("link", { name: "p. 2 of the file" }).first().click();
  await expect(panel.getByText(/p\. 2 of the file/)).toBeVisible();
  await panel.getByRole("button", { name: "Close source page" }).click();
  await expect(panel).toBeHidden();
});

test("a block can be flagged", async ({ page }) => {
  await openSheet(page);
  await page.getByRole("button", { name: "Flag block: Key terms" }).click();
  const dialog = page.getByRole("dialog", { name: "Flag: Key terms" });
  await dialog.getByRole("textbox").fill("Too loose");
  await dialog.getByRole("button", { name: "Raise flag" }).click();
  await expect(dialog).toBeHidden();
  expect(flags).toEqual([{ reason: "Too loose" }]);
});

test("no horizontal scroll at 375 px, with and without the source open", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await openSheet(page);
  const widths = () =>
    page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }));
  let w = await widths();
  expect(w.scroll).toBeLessThanOrEqual(w.client);
  await page.getByRole("link", { name: "p. 1.1" }).first().click();
  await expect(page.getByRole("complementary", { name: "Source page" })).toBeVisible();
  w = await widths();
  expect(w.scroll).toBeLessThanOrEqual(w.client);
});

test("screenshots", async ({ page }, info) => {
  test.skip(!process.env.REVISE_SHOTS, "set REVISE_SHOTS=<dir> to write screenshots");
  const dir = process.env.REVISE_SHOTS!;
  const name = info.project.name;
  for (const theme of ["light", "dark"] as const) {
    await page.setViewportSize({ width: 1280, height: 900 });
    await openSheet(page);
    await applyScheme(page, theme);
    await page.screenshot({ path: `${dir}/${name}-sheet-${theme}.png`, fullPage: true });
    await page.getByRole("link", { name: "p. 1.1" }).first().click();
    await expect(page.getByRole("img", { name: "Source page p. 1.1" })).toBeVisible();
    await page.screenshot({ path: `${dir}/${name}-source-${theme}.png` });
    await page.setViewportSize({ width: 375, height: 800 });
    await page.getByRole("button", { name: "Close source page" }).click();
    await page.getByRole("button", { name: "Test yourself" }).click();
    await page.screenshot({ path: `${dir}/${name}-mobile-${theme}.png`, fullPage: true });
  }
});
