// The margin grid on real pages (F0 contract 7): every margin cell, including those of panels
// nested in a form, sits in the page's one margin column. A plain wrapper without
// `margin-grid` breaks the subgrid and fails this test (found on Settings at integration).
import { expect, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|layout", "Layout");
});

for (const [path, heading] of [
  ["/", "Today"],
  ["/settings", "Settings"],
] as const) {
  test(`margin cells share one column on ${heading}`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    if (path === "/settings") await page.getByRole("button", { name: "Save settings" }).waitFor();
    const edges = await page.evaluate(() =>
      [...document.querySelectorAll("main .margin-cell")].map((el) => {
        const box = el.getBoundingClientRect();
        return [Math.round(box.left), Math.round(box.right)].join("-");
      }),
    );
    expect(edges.length).toBeGreaterThan(path === "/settings" ? 2 : 0);
    expect(new Set(edges).size).toBe(1);
  });
}
