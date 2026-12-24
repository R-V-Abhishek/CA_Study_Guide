// The margin grid on real pages (F0 contract 7, F1/F2 contract 7): every margin cell, including
// those of panels nested in a form and of tree rows, sits in the page's one margin column. A
// plain wrapper without `margin-grid` breaks the subgrid and fails this test (found on Settings
// at F0 integration). New pages call `expectOneMarginColumn` in their own specs.
import { expect, expectOneMarginColumn, expectPageGrid, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|layout", "Layout");
});

for (const [path, heading, atLeast] of [
  ["/library", "Study", 3],
  ["/design", "Design system", 3],
] as const) {
  test(`margin cells share one column on ${heading}`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    if (path === "/library") await page.getByRole("list", { name: "Paper 1 chapters" }).waitFor();
    await expectOneMarginColumn(page, atLeast);
  });
}

for (const [path, heading] of [
  ["/", "Today"],
  ["/practice", "Practice"],
  ["/mocks", "Timed papers"],
  ["/plan/calendar", "Plan"],
  ["/settings", "Settings"],
] as const) {
  test(`${heading} uses both halves of a laptop screen`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await expect(page.locator(".columns")).toBeVisible();
    await expectPageGrid(page);
  });
}
