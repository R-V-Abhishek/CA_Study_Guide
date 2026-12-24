// The header, the account menu and the phone navigation (U1), the account line (P2) and plain copy.
import AxeBuilder from "@axe-core/playwright";
import { expect, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|shell", "Shell");
});

test("the account menu opens, closes on Escape and outside clicks, and leads to its pages", async ({
  page,
}) => {
  await page.goto("/");
  const toggle = page.getByRole("button", { name: "Account" });
  const menu = page.getByRole("navigation", { name: "Account" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(menu).toBeHidden();
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(menu.getByRole("button", { name: "Sign out" })).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).include("header").analyze();
  expect(violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""))).toEqual([]);

  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(toggle).toBeFocused();
  await toggle.click();
  await page.getByRole("main").click({ position: { x: 5, y: 5 } });
  await expect(menu).toBeHidden();

  await toggle.click();
  await menu.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await expect(menu).toBeHidden(); // closes on navigation
});

test("at 375 px the four sections sit at the bottom of the screen", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link")).toHaveCount(4);
  const box = (await nav.boundingBox())!;
  expect(Math.round(box.y + box.height)).toBe(800);
  await nav.getByRole("link", { name: "Study" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Study" })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test("a question page hides the navigation and shows a way back", async ({ page }) => {
  await page.goto("/practice/session?concept=1&mode=any");
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
  await page.getByRole("link", { name: "Back to Practice" }).click();
  await expect(page).toHaveURL(/\/practice$/);
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
});

test("Settings names the account; Summaries and Settings use no internal words", async ({
  page,
}) => {
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Account" })).toBeVisible();
  await expect(page.getByText("Signed in as Shell.")).toBeVisible();
  await page.goto("/revise");
  await expect(page.getByRole("heading", { level: 1, name: "Summaries" })).toBeVisible();
  for (const path of ["/settings", "/revise"]) {
    await page.goto(path);
    await expect(page.locator("main")).not.toContainText(/stage R1|cutover|measured in B4|v1's/);
  }
});
