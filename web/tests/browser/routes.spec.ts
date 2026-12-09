// Exit 6 (U11): every manifest route renders; unknown paths and unknown API paths fail properly.
import { MANIFEST } from "../../src/shell/manifest";
import { expect, signIn, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await signIn(page.request, "dev|routes", "Routes");
});

test("every manifest entry renders its page", async ({ page }) => {
  let visited = 0;
  for (const entry of MANIFEST) {
    await page.goto(entry.path);
    await expect(page.getByRole("heading", { level: 1, name: entry.label })).toBeVisible();
    visited += 1;
  }
  expect(visited).toBe(MANIFEST.length);
  expect(visited).toBeGreaterThan(0);
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link")).toHaveCount(
    MANIFEST.length,
  );
});

test("the rail marks the current page and the title follows it", async ({ page }) => {
  await page.goto("/");
  const rail = page.getByRole("navigation", { name: "Main" });
  await expect(rail.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  await rail.getByRole("link", { name: "Settings" }).click();
  await expect(page).toHaveTitle("Settings — CA Final study");
  await expect(rail.getByRole("link", { name: "Settings" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(rail.getByRole("link", { name: "Today" })).not.toHaveAttribute("aria-current");
  await expect(page.getByRole("main")).toBeFocused();
});

test("an unknown path shows the not-found page inside the shell", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
  await page.getByRole("link", { name: "Back to Today" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
});

test("an unknown API path is a problem+json 404", async ({ page }) => {
  const response = await page.request.get("/api/nope");
  expect(response.status()).toBe(404);
  expect(response.headers()["content-type"]).toContain("application/problem+json");
});

test("a deep link loaded directly renders", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  await expect(page.getByText("Signed in as Routes")).toBeVisible();
});
