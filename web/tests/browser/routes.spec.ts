// Exit 6 (U11): every manifest route renders; unknown paths and unknown API paths fail properly.
import { MANIFEST, SECTIONS } from "../../src/shell/manifest";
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
    SECTIONS.length,
  );
});

test("the header marks the current page and the title follows it", async ({ page }) => {
  await page.goto("/");
  const header = page.getByRole("navigation", { name: "Main" });
  const link = (name: string) => header.getByRole("link", { name });
  await expect(link("Today")).toHaveAttribute("aria-current", "page");
  await link("Study").click();
  await expect(page).toHaveTitle("Study — CA Final study");
  await expect(link("Study")).toHaveAttribute("aria-current", "page");
  await expect(link("Today")).not.toHaveAttribute("aria-current");
  await expect(page.getByRole("main")).toBeFocused();
  // A page inside a section lights up its section.
  for (const [path, section] of [
    ["/revise", "Study"],
    ["/plan/topics", "Study"],
    ["/mocks", "Practice"],
    ["/plan/calendar", "Progress"],
    ["/analysis/2", "Exam patterns"],
  ] as const) {
    await page.goto(path);
    await expect(link(section)).toHaveAttribute("aria-current", "page");
    await expect(header.locator("[aria-current]")).toHaveCount(1);
  }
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
