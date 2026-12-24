// U1: ticking a chapter on Today, the week strip, and reading a chapter's pages.
import type { Page } from "@playwright/test";
import { getJson, startAccount } from "./c-support";
import { addDays } from "../../src/pages/plan/dates";
import { expect, signIn, test, type SignedIn } from "./fixtures";

type Entry = {
  id: number;
  pass_no: number;
  done: boolean;
  concept: { id: number };
  chapter: { id: number } | null;
};
type Day = {
  day: string;
  planned: Entry[];
  learnt: { concept: { id: number }; pass_no: number }[];
};

async function dayOf(page: Page, day: string): Promise<Day> {
  const { days } = await getJson<{ days: Day[] }>(
    page.request,
    `/api/calendar?from=${day}&to=${day}`,
  );
  return days[0]!;
}

async function post(page: Page, me: SignedIn, path: string, data: unknown) {
  const response = await page.request.post(path, {
    data,
    headers: { "X-CSRF-Token": me.csrf_token },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

test("a tick logs only the chapter's topics planned today, survives a reload and unticks", async ({
  page,
}, info) => {
  const me = await startAccount(page, "u1-tick", info.project.name, { daily_pages: 40 });
  await post(page, me, "/api/plan/draft", { apply: true });
  const before = await dayOf(page, me.today);
  expect(before.learnt).toHaveLength(0);
  await page.goto("/");
  const later = page.getByRole("list", { name: "Later today" });
  const box = later.getByRole("checkbox").first();
  const name = (await box.getAttribute("aria-label"))!;
  const href = (await later.getByRole("link").first().getAttribute("href"))!;
  const chapter = Number(/concepts\/(\d+)/.exec(href)![1]);
  const planned = before.planned.filter((e) => (e.chapter ?? e.concept).id === chapter);
  expect(planned.length).toBeGreaterThan(0);

  await box.focus();
  await page.keyboard.press("Space");
  await expect(page.getByText(/^Marked /)).toBeVisible();
  const after = await dayOf(page, me.today);
  const planIds = new Set(planned.map((e) => e.concept.id));
  const topics = after.learnt.filter((m) => planIds.has(m.concept.id));
  expect(topics).toHaveLength(planned.length);
  // Every other plan entry is untouched.
  expect(after.planned.filter((e) => e.done).map((e) => e.id)).toEqual(planned.map((e) => e.id));

  await page.reload();
  const again = page.getByRole("checkbox", { name });
  await expect(again).toBeChecked();
  await again.click();
  await expect(page.getByText(/^Unmarked /)).toBeVisible();
  await expect(again).not.toBeChecked();
  expect((await dayOf(page, me.today)).learnt).toHaveLength(0);
});

test("ticking a revision whose first read isn't marked asks once, then marks both", async ({
  page,
}, info) => {
  const me = await startAccount(page, "u1-ask", info.project.name, { daily_pages: 40 });
  await post(page, me, "/api/plan/draft", { apply: true });
  // The planner puts a revision after its first read: bring one forward to today.
  const { days } = await getJson<{ days: Day[] }>(
    page.request,
    `/api/calendar?from=${me.today}&to=${addDays(me.today, 60)}`,
  );
  const revision = days.flatMap((d) => d.planned).find((e) => e.pass_no === 2);
  expect(revision, "a planned revision").toBeDefined();
  const moved = await page.request.patch(`/api/plan/entries/${revision!.id}`, {
    data: { day: me.today },
    headers: { "X-CSRF-Token": me.csrf_token },
  });
  expect(moved.ok(), await moved.text()).toBeTruthy();

  await page.goto("/");
  const box = page.getByRole("checkbox", { name: /^Revise / }).first();
  await box.click();
  const dialog = page.getByRole("dialog", { name: "Mark the first read as done too?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(box).not.toBeChecked();
  expect((await dayOf(page, me.today)).learnt).toHaveLength(0);

  await box.click();
  await dialog.getByRole("button", { name: "Mark both as done" }).click();
  await expect(box).toBeChecked();
  const passes = (await dayOf(page, me.today)).learnt
    .filter((m) => m.concept.id === revision!.concept.id)
    .map((m) => m.pass_no);
  expect(passes.sort()).toEqual([1, 2]);
});

test("the week strip shows another day in place, without ticks", async ({ page }, info) => {
  const me = await startAccount(page, "u1-strip", info.project.name, { daily_pages: 40 });
  await post(page, me, "/api/plan/draft", { apply: true });
  await page.goto("/");
  const strip = page.getByRole("navigation", { name: "Next seven days" });
  await expect(strip.getByRole("link")).toHaveCount(7);
  await strip.getByRole("link").nth(1).click();
  await expect(page).toHaveURL(new RegExp(`day=${addDays(me.today, 1)}`));
  await expect(strip.getByRole("link").nth(1)).toHaveAttribute("aria-current", "date");
  await expect(page.getByRole("checkbox")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Next chapter" })).toBeVisible();
});

test("Start reading opens the topic's pages; marking it read offers the next topic", async ({
  page,
}, info) => {
  const me = await startAccount(page, "u1-read", info.project.name, { daily_pages: 40 });
  await post(page, me, "/api/plan/draft", { apply: true });
  await page.goto("/");
  await page.getByRole("link", { name: "Start reading" }).click();
  await expect(page.getByRole("img", { name: /^Page 1 of / })).toBeVisible();
  const topics = page.getByRole("list", { name: "Topics" });
  await expect(topics.locator("[aria-current]")).toHaveCount(1);
  await page.getByRole("button", { name: "Mark as read" }).click();
  await expect(page.getByText(/^Marked /)).toBeVisible();
  await expect(topics.locator("[aria-current] svg")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(topics.locator("[aria-current] svg")).toHaveCount(0);
  expect((await dayOf(page, me.today)).learnt).toHaveLength(0);
});

test("study screens show no concept paths, block counts or scoring rules", async ({ page }) => {
  await signIn(page.request, "dev|u1-wording", "U1 Wording");
  for (const path of ["/", "/library", "/practice"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeAttached();
    await expect(page.getByRole("status")).toHaveCount(0);
    const text = await page.getByRole("main").innerText();
    expect(text.length, path).toBeGreaterThan(20);
    expect(text, path).not.toMatch(/ › |\bblocks?\b|\brule v\d|History, not a forecast/i);
  }
});
