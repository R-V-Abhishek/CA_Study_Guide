// The margin grid on real pages (F0 contract 7, F1/F2 contract 7): every margin cell, including
// those of panels nested in a form and of tree rows, sits in the page's one margin column. A
// plain wrapper without `margin-grid` breaks the subgrid and fails this test (found on Settings
// at F0 integration). New pages call `expectOneMarginColumn` in their own specs.
import { expect, expectOneMarginColumn, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|layout", "Layout");
});

for (const [path, heading, atLeast] of [
  ["/", "Today", 1],
  ["/settings", "Settings", 3],
  ["/design", "Design system", 3],
] as const) {
  test(`margin cells share one column on ${heading}`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    if (path === "/settings") await page.getByRole("button", { name: "Save settings" }).waitFor();
    await expectOneMarginColumn(page, atLeast);
  });
}
