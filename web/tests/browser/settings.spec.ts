// Exits 5 and 9: the Settings round trip, field errors, the capacity note and the call count.
import { expect, resetSettings, signIn, test, watchApi } from "./fixtures";

test.beforeEach(async ({ page }) => {
  const me = await signIn(page.request, "dev|settings", "Settings");
  await resetSettings(page.request, me.csrf_token);
});

test("changes are saved and kept after a reload", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Hours a week").fill("30");
  await page.getByRole("checkbox", { name: "Paper 2" }).uncheck();
  await page.getByRole("checkbox", { name: "Paper 3" }).uncheck();
  await page.getByRole("checkbox", { name: "Sun" }).uncheck();
  await page.getByLabel("Daily pages").fill("12");
  await page.getByLabel("Revision intervals in days").fill("2, 5, 15");
  await page.getByRole("checkbox", { name: "Show outdated items in practice" }).check();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Settings saved")).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Hours a week")).toHaveValue("30");
  await expect(page.getByRole("checkbox", { name: "Paper 1" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Paper 2" })).not.toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Paper 3" })).not.toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Sun" })).not.toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Mon" })).toBeChecked();
  await expect(page.getByLabel("Daily pages")).toHaveValue("12");
  await expect(page.getByLabel("Revision intervals in days")).toHaveValue("2, 5, 15");
  await expect(
    page.getByRole("checkbox", { name: "Show outdated items in practice" }),
  ).toBeChecked();
});

test("Discard changes puts the saved values back", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Hours a week").fill("44");
  await page.getByRole("button", { name: "Discard changes" }).click();
  await expect(page.getByLabel("Hours a week")).toHaveValue("20");
});

test("a 422 shows its message on the right field only", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Hours a week").fill("0");
  await page.getByRole("button", { name: "Save settings" }).click();
  const hours = page.getByLabel("Hours a week");
  await expect(hours).toHaveAttribute("aria-invalid", "true");
  await expect(hours).toHaveAccessibleDescription(/greater than 0/);
  await expect(page.locator('[aria-invalid="true"]')).toHaveCount(1);
  await expect(page.getByText("Settings saved")).toHaveCount(0);
});

test("an interval error lands on the intervals field", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Revision intervals in days").fill("3, x, 21");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByLabel("Revision intervals in days")).toHaveAttribute(
    "aria-invalid",
    "true",
  );
  await expect(page.locator('[aria-invalid="true"]')).toHaveCount(1);
});

test("a rule on the whole list is shown above the form", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Revision intervals in days").fill("3, 0, 21");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByRole("alert")).toContainText("Settings not saved");
  await expect(page.getByRole("alert")).toContainText("revision intervals must be positive");
});

test("the capacity advice points at the draft, in plain words", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByText("If a draft leaves topics without a day")).toBeVisible();
  await expect(page.getByRole("link", { name: "draft" })).toHaveAttribute("href", "/plan/draft");
  await expect(page.locator("main")).not.toContainText(/measured in B4|v1's 20 hours/);
});

test("the theme is chosen here and kept in this browser", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Theme").selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.getByLabel("Theme")).toHaveValue("dark");
  await page.getByLabel("Theme").selectOption("system");
  await expect(page.locator("html")).not.toHaveAttribute("data-theme");
});

test("the first load makes at most two API calls", async ({ page }) => {
  const seen = watchApi(page);
  await page.goto("/settings");
  await expect(page.getByRole("button", { name: "Save settings" })).toBeVisible();
  expect(seen.map((r) => r.path).sort()).toEqual(["/api/me", "/api/settings"]);
});
