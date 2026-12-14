// F12 polish lane C: the narrow-width menu (P4, exit 9), the account line (P2) and plain copy (exit 8).
import AxeBuilder from "@axe-core/playwright";
import { expect, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|shell", "Shell");
});

test("at 375 px the rail is a bar with a Menu button that shows and hides the links", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Main" });
  const menu = nav.getByRole("button", { name: "Menu" });
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await expect(nav.getByRole("link", { name: "Library" })).toBeHidden();
  const barHeight = await nav.evaluate((el) => el.getBoundingClientRect().height);
  expect(barHeight).toBeLessThanOrEqual(64);

  await menu.click();
  await expect(nav.getByRole("button", { name: "Close menu" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  await expect(nav.getByRole("link", { name: "Library" })).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).include("nav").analyze();
  expect(violations.filter((v) => ["serious", "critical"].includes(v.impact ?? ""))).toEqual([]);

  await page.keyboard.press("Escape");
  await expect(nav.getByRole("link", { name: "Library" })).toBeHidden();
  await expect(menu).toBeFocused();

  await menu.press("Enter");
  await nav.getByRole("link", { name: "Library" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Library" })).toBeHidden(); // closes on navigation
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test("at desktop width the rail shows every link and no Menu button", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "Library" })).toBeVisible();
  await expect(nav.getByRole("button", { name: "Menu" })).toBeHidden();
  await expect(nav).not.toContainText("Signed in as");
});

test("Settings names the account; Revise and Settings use no internal words", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Account" })).toBeVisible();
  await expect(page.getByText("Signed in as Shell.")).toBeVisible();
  await page.goto("/revise");
  await expect(page.getByRole("heading", { level: 1, name: "Revise" })).toBeVisible();
  for (const path of ["/settings", "/revise"]) {
    await page.goto(path);
    await expect(page.locator("main")).not.toContainText(/stage R1|cutover|measured in B4|v1's/);
  }
});
