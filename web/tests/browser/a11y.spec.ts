// Exit 7 (shell and Settings): axe, keyboard use and no horizontal scroll at 375 px.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { SECTIONS } from "../../src/shell/manifest";
import { expect, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|a11y", "Access");
});

async function useTheme(page: Page, theme: "light" | "dark") {
  await page.emulateMedia({ colorScheme: theme });
  await page.evaluate((value) => {
    document.documentElement.dataset.theme = value;
  }, theme);
}

for (const theme of ["light", "dark"] as const) {
  for (const [name, path, ready] of [
    ["Today", "/", "Today"],
    ["Settings", "/settings", "Settings"],
  ] as const) {
    test(`axe finds no serious problems on ${name} in ${theme}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: ready })).toBeVisible();
      if (path === "/settings") {
        await expect(page.getByRole("button", { name: "Save settings" })).toBeVisible();
      }
      await useTheme(page, theme);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, JSON.stringify(serious, null, 2)).toEqual([]);
    });
  }
}

test("the header works by keyboard alone", async ({ page, browserName }) => {
  // Safari (and so Playwright's WebKit on macOS) reaches links with Option+Tab, not Tab.
  const next = browserName === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab";
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
  await page.keyboard.press(next);
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  for (const entry of SECTIONS) {
    await page.keyboard.press(next);
    await expect(
      page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: entry.label }),
    ).toBeFocused();
  }
  await page.keyboard.press(next);
  await expect(page.getByRole("link", { name: "Search" })).toBeFocused();
  await page.keyboard.press(next);
  await expect(page.getByRole("button", { name: "Account" })).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press(next);
  await page.keyboard.press("Enter"); // Settings is the menu's first link
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
});

test("Settings can be filled and saved by keyboard alone", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByRole("button", { name: "Save settings" })).toBeVisible();
  await page.getByRole("link", { name: "Skip to content" }).focus();
  await page.keyboard.press("Enter"); // moves to the main region
  const save = page.getByRole("button", { name: "Save settings" });
  let steps = 0;
  while (!(await save.evaluate((el) => el === document.activeElement))) {
    await page.keyboard.press("Tab");
    expect(++steps, "Save settings should be reachable by Tab").toBeLessThan(60);
  }
  await page.keyboard.press("Enter");
  await expect(page.getByText("Settings saved")).toBeVisible();
});

for (const [name, path] of [
  ["Today", "/"],
  ["Settings", "/settings"],
] as const) {
  test(`${name} does not scroll sideways at 375 px`, async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });
}
