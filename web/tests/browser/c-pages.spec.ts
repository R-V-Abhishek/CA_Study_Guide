// Exit 10 for lane C's pages (axe light and dark, margin column, 375 px, keyboard) and the Today page.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { formatDay } from "../../src/lib/format";
import { expect, expectOneMarginColumn, test, watchErrors } from "./fixtures";
import { conceptByTitle, startAccount, type Account } from "./c-support";

async function withPlan(page: Page, name: string, project: string): Promise<Account> {
  const me = await startAccount(page, name, project);
  const headers = { "X-CSRF-Token": me.csrf_token };
  const chapter = await conceptByTitle(page.request, 1, "Leases");
  const marked = await page.request.post("/api/study/marks", {
    data: { concept_id: chapter.id, pass_no: 1, day: me.today, apply: true },
    headers,
  });
  expect(marked.ok(), await marked.text()).toBeTruthy();
  const drafted = await page.request.post("/api/plan/draft", { data: { apply: true }, headers });
  expect(drafted.ok(), await drafted.text()).toBeTruthy();
  return me;
}

const PAGES = (today: string, concept: number) =>
  [
    ["Today", "/"],
    ["Calendar month", "/plan/calendar"],
    ["Calendar weeks", "/plan/calendar?view=weeks"],
    ["Topics", `/plan/topics?concept=${concept}`],
    ["Draft", "/plan/draft"],
    ["Day", `/plan/days/${today}`],
  ] as const;

async function ready(page: Page, name: string) {
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (name === "Today") {
    await expect(
      page.getByRole("region", { name: "Learnt today" }).getByRole("link").first(),
    ).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Progress" }).getByText(/pages read/),
    ).toBeVisible();
  } else if (name.startsWith("Calendar")) {
    await expect(page.getByRole("heading", { level: 2 })).toBeVisible();
    await expect(page.getByText(/pages planned, \d+ learnt/)).toBeVisible();
  } else if (name === "Topics") {
    await expect(page.getByRole("button", { name: /Unmark: Ind AS 116/ })).toBeVisible();
  } else if (name === "Draft") {
    await page.getByRole("button", { name: "Preview draft" }).click();
    await expect(page.getByRole("heading", { level: 2, name: "Summary" })).toBeVisible();
  } else {
    await expect(page.getByText("Lessee accounting").first()).toBeVisible();
  }
}

test("every lane C page: axe in both themes, one margin column, no sideways scroll", async ({
  page,
}, testInfo) => {
  const errors = watchErrors(page);
  const me = await withPlan(page, "pages", testInfo.project.name);
  const chapter = await conceptByTitle(page.request, 1, "Leases");
  for (const [name, path] of PAGES(me.today, chapter.id)) {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(path);
    await ready(page, name);
    await expectOneMarginColumn(page, 2);
    for (const theme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: theme });
      await page.evaluate((value) => {
        document.documentElement.dataset.theme = value;
      }, theme);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, `${name} ${theme}: ${JSON.stringify(serious, null, 2)}`).toEqual([]);
    }
    await page.setViewportSize({ width: 375, height: 800 });
    await page.goto(path);
    await ready(page, name);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `${name} at 375 px`).toBeLessThanOrEqual(0);
  }
  expect(errors).toEqual([]);
});

test("Today lists planned entries and revisions, marks by keyboard, and links to practice", async ({
  page,
}, testInfo) => {
  const me = await withPlan(page, "today", testInfo.project.name);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
  await expect(page.getByText(formatDay(me.today)).first()).toBeVisible();
  const planned = page.getByRole("region", { name: "Planned today" });
  const buttons = planned.getByRole("button", { name: /Mark as studied/ });
  await expect(buttons.first()).toBeVisible();
  expect(await buttons.count()).toBeGreaterThan(0);
  await expect(planned.getByRole("link", { name: "Practise" }).first()).toHaveAttribute(
    "href",
    /^\/practice\/session\?concept=\d+&mode=unattempted$/,
  );
  await expect(page.getByRole("region", { name: "Revisions due" })).toContainText(
    "No revisions due",
  );

  // Keyboard: Tab to the first "Mark as studied" and press Enter.
  await page.getByRole("link", { name: "Skip to content" }).focus();
  await page.keyboard.press("Enter");
  const target = buttons.first();
  let steps = 0;
  while (!(await target.evaluate((el) => el === document.activeElement))) {
    await page.keyboard.press("Tab");
    expect(++steps, "Mark as studied should be reachable by Tab").toBeLessThan(80);
  }
  const name = (await target.getAttribute("aria-label"))!;
  await page.keyboard.press("Enter");
  await expect(page.getByText(/Marked .* as studied/)).toBeVisible();
  await expect(page.getByRole("button", { name })).toHaveCount(0);
});

test("Today says what fills an empty plan", async ({ page }, testInfo) => {
  await startAccount(page, "empty", testInfo.project.name, { exam_date: null });
  await page.goto("/");
  const planned = page.getByRole("region", { name: "Planned today" });
  await expect(planned).toContainText("No plan yet.");
  await expect(planned.getByRole("link", { name: "Set it in Settings" })).toHaveAttribute(
    "href",
    "/settings",
  );
  await expect(page.getByRole("region", { name: "Learnt today" })).toContainText(
    "Nothing logged today",
  );

  await startAccount(page, "empty", testInfo.project.name); // exam date set, still no plan
  await page.goto("/");
  await expect(planned).toContainText("No plan yet. Draft one.");
  await planned.getByRole("link", { name: "Draft a plan" }).click();
  await expect(page).toHaveURL(/\/plan\/draft$/);
});

test("the calendar moves between months", async ({ page }, testInfo) => {
  const me = await withPlan(page, "months", testInfo.project.name);
  await page.goto("/plan/calendar");
  const month = me.today.slice(0, 7);
  await expect(page).toHaveURL(/\/plan\/calendar$/);
  await expect(
    page.getByRole("link", { name: new RegExp(`^${formatDay(me.today)}: .*, today\\.`) }),
  ).toHaveAttribute("aria-current", "date");
  await page.getByRole("link", { name: "Next month" }).click();
  await expect(page).toHaveURL(/month=/);
  expect(page.url()).not.toContain(month);
  await page.getByRole("link", { name: "This month" }).click();
  await expect(page.getByRole("link", { name: /, today\./ })).toBeVisible();
});
