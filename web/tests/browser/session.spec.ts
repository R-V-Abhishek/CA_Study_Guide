// Exit 4: the session edges, against the disposable database.
import { expect, resetSettings, signIn, test, watchApi } from "./fixtures";

const SETTINGS_FORM = (page: import("@playwright/test").Page) =>
  page.getByRole("button", { name: "Save settings" });

test("signed out, a deep link goes to sign-in and back after the dev sign-in", async ({ page }) => {
  await page.goto("/settings");
  await expect(page).toHaveURL(/\/sign-in\?return_to=%2Fsettings$/);
  await expect(page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in with Google" })).toHaveAttribute(
    "href",
    "/api/auth/login?return_to=%2Fsettings",
  );
  await page.getByRole("button", { name: "Dev sign-in" }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
});

test("a return_to that is not a local path is ignored", async ({ page }) => {
  await page.goto("/sign-in?return_to=%2F%2Fevil.example");
  await expect(page.getByRole("link", { name: "Sign in with Google" })).toHaveAttribute(
    "href",
    "/api/auth/login?return_to=%2F",
  );
});

test("an expired session mid-use returns to sign-in, then back", async ({ page, context }) => {
  await signIn(page.request, "dev|session-b", "Session B");
  await page.goto("/settings");
  await expect(SETTINGS_FORM(page)).toBeVisible();
  await context.clearCookies();
  await SETTINGS_FORM(page).click();
  await expect(page).toHaveURL(/\/sign-in\?return_to=%2Fsettings$/);
  await page.getByRole("button", { name: "Dev sign-in" }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(SETTINGS_FORM(page)).toBeVisible();
});

test("a CSRF refusal refreshes /api/me once and retries the save", async ({ page }) => {
  const me = await signIn(page.request, "dev|session-c", "Session C");
  await resetSettings(page.request, me.csrf_token);
  await page.goto("/settings");
  await expect(SETTINGS_FORM(page)).toBeVisible();
  // A new session means a new CSRF token; the app still holds the old one.
  await signIn(page.request, "dev|session-c", "Session C");
  const seen = watchApi(page);
  await SETTINGS_FORM(page).click();
  await expect(page.getByText("Settings saved")).toBeVisible();
  expect(seen.filter((r) => r.method === "GET" && r.path === "/api/me")).toHaveLength(1);
  expect(seen.filter((r) => r.method === "PUT" && r.path === "/api/settings")).toHaveLength(2);
});

test("a server error shows a message with Try again", async ({ page }) => {
  await signIn(page.request, "dev|session-d", "Session D");
  await page.route("**/api/settings", (route) =>
    route.fulfill({
      status: 500,
      contentType: "application/problem+json",
      body: JSON.stringify({
        type: "about:blank",
        title: "Internal Server Error",
        status: 500,
        code: "internal_error",
      }),
    }),
  );
  await page.goto("/settings");
  // The query retries twice (1 s and 2 s) before it gives up.
  const retry = page.getByRole("button", { name: "Try again" });
  await expect(retry).toBeVisible({ timeout: 15_000 });
  await page.unroute("**/api/settings");
  await retry.click();
  await expect(SETTINGS_FORM(page)).toBeVisible();
});

test("signing out ends the session", async ({ page }) => {
  await signIn(page.request, "dev|session-e", "Session E");
  await page.goto("/");
  await page.getByRole("button", { name: "Account" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await expect(page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
  const me = await page.request.get("/api/me");
  expect(me.status()).toBe(401);
});
