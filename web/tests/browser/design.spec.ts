// Exit 7: the /design gallery (served by the test build, outside the shell, no sign-in).
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test, watchErrors } from "./fixtures";

async function openGallery(page: Page, scheme: "light" | "dark" = "light") {
  await page.emulateMedia({ colorScheme: scheme });
  await page.goto("/design");
  await expect(page.getByRole("heading", { level: 1, name: "Design system" })).toBeVisible();
  await page.evaluate((value) => {
    document.documentElement.dataset.theme = value;
  }, scheme);
}

for (const scheme of ["light", "dark"] as const) {
  test(`axe finds no serious or critical violations in ${scheme}`, async ({ page }) => {
    const errors = watchErrors(page);
    await openGallery(page, scheme);
    const results = await new AxeBuilder({ page }).analyze();
    const serious = results.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    );
    expect(
      serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`),
    ).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test("no horizontal scroll at 375 px", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await openGallery(page);
  const widths = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(widths.scroll).toBeLessThanOrEqual(widths.client);
});

test("every margin cell lines up in one column left of the red rule", async ({ page }) => {
  await openGallery(page);
  const rights = await page.evaluate(() =>
    [...document.querySelectorAll(".margin-cell, .tree-margin")]
      .filter((el) => el.textContent?.trim())
      .map((el) => Math.round(el.getBoundingClientRect().right)),
  );
  expect(rights.length).toBeGreaterThan(10);
  expect(new Set(rights).size).toBe(1);
  const rule = await page.evaluate(() => {
    const main = document.querySelector("main")!;
    return Math.round(
      main.getBoundingClientRect().left + parseFloat(getComputedStyle(main).paddingLeft) + 64,
    );
  });
  expect(rights[0]).toBeLessThanOrEqual(rule);
});

test("reduced motion removes transitions", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await openGallery(page);
  const duration = await page
    .getByRole("button", { name: "Mark as studied" })
    .evaluate((el) => getComputedStyle(el).transitionDuration);
  expect(duration).toBe("0s");
});

test("keyboard: Tab reaches the dialog trigger, Enter opens, Escape closes and returns focus", async ({
  page,
}) => {
  await openGallery(page);
  const trigger = page.getByRole("button", { name: "Open dialog" });
  for (let i = 0; i < 300; i++) {
    await page.keyboard.press("Tab");
    if (await trigger.evaluate((el) => el === document.activeElement)) break;
  }
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Rename plan" });
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("the theme control switches the page's theme", async ({ page }) => {
  await openGallery(page);
  await page.getByRole("combobox", { name: "Theme" }).selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("combobox", { name: "Theme" }).selectOption("system");
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /.+/);
});
