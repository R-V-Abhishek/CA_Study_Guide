// L0 smoke: the served test build, the dev sign-in and the API fallback rules.
import { SECTIONS } from "../../src/shell/manifest";
import { expect, signIn, test } from "./fixtures";

test("signed in, the shell renders Today from the manifest", async ({ page }) => {
  await signIn(page.request, "dev|smoke", "Smoke");
  await page.goto("/");
  await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
  const links = page.getByRole("navigation", { name: "Main" }).getByRole("link");
  expect(SECTIONS.length).toBeGreaterThan(0);
  await expect(links).toHaveCount(SECTIONS.length);
});

test("a deep link is served the app; unknown /api paths stay problems", async ({ page }) => {
  await signIn(page.request, "dev|smoke", "Smoke");
  const html = await page.goto("/library/123");
  expect(html?.headers()["content-type"]).toContain("text/html");
  const api = await page.request.get("/api/does-not-exist", { headers: { accept: "text/html" } });
  expect(api.status()).toBe(404);
  expect(api.headers()["content-type"]).toContain("application/problem+json");
});
