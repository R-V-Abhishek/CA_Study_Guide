// Exit 7 (drag-edit, "Move to…", survive a redraft) and the draft page, lane C.
import type { Page } from "@playwright/test";
import { formatDay, formatWeekday } from "../../src/lib/format";
import { addDays, monthOf } from "../../src/pages/plan/dates";
import { expect, test } from "./fixtures";
import { getJson, putSettings, startAccount, type Account } from "./c-support";

type Entry = {
  id: number | null;
  day: string;
  pass_no: number;
  origin: "auto" | "manual";
  concept: { id: number; title: string };
};

async function plan(page: Page, me: Account): Promise<Entry[]> {
  const list = await getJson<{ entries: Entry[] }>(
    page.request,
    `/api/plan?from=${me.today}&to=${me.examDate}`,
  );
  return list.entries;
}

async function applyDraft(page: Page) {
  await page.goto("/plan/draft");
  await page.getByRole("button", { name: "Preview draft" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Summary" })).toBeVisible();
  await page.getByRole("button", { name: "Apply draft" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("replaces your future auto entries");
  await expect(dialog).toContainText("manual");
  await dialog.getByRole("button", { name: "Apply draft" }).click();
  await expect(page.getByText(/Draft applied: \d+ entries/)).toBeVisible();
}

function entryItem(page: Page, entry: Entry) {
  return page
    .locator('li[draggable="true"]')
    .filter({ has: page.getByRole("link", { name: entry.concept.title, exact: true }) })
    .filter({ hasText: entry.pass_no === 1 ? "First read" : `Revision ${entry.pass_no - 1}` });
}

function dayItem(page: Page, day: string) {
  return page
    .getByRole("heading", {
      level: 3,
      name: new RegExp(`^${formatWeekday(day)} ${formatDay(day, { year: false })}`),
    })
    .locator("xpath=ancestor::*[@data-day][1]");
}

/** Days start collapsed: open one so its entries are in the page (a no-op when open). */
async function openDay(page: Page, day: string) {
  const label = `${formatWeekday(day)} ${formatDay(day, { year: false })}`;
  const show = page.getByRole("button", { name: `Show entries, ${label}` });
  if (await show.count()) await show.click();
  await expect(page.getByRole("button", { name: `Hide entries, ${label}` })).toBeVisible();
}

test("entries move by drag and by keyboard, stay manual, and survive a redraft", async ({
  page,
}, testInfo) => {
  const me = await startAccount(page, "edit", testInfo.project.name);
  await applyDraft(page);

  const entries = (await plan(page, me)).filter((e) => e.id !== null);
  expect(entries.length).toBeGreaterThan(2);
  // Two entries in the same month, with free days around them: first reads, except when the current
  // month is about to end. Then the first month with a week left after its first entry has revisions.
  const future = entries.filter((e) => e.day > me.today);
  const inMonth = (month: string) => future.filter((e) => monthOf(e.day) === month);
  const month = [...new Set(future.map((e) => monthOf(e.day)))].find(
    (m) => inMonth(m).length > 1 && monthOf(addDays(inMonth(m)[0]!.day, 7)) === m,
  )!;
  expect(month).toBeTruthy();
  const [a, b] = inMonth(month);
  expect(a).toBeTruthy();
  expect(b).toBeTruthy();
  const pickDay = (from: string, skip: string[]) => {
    for (const offset of [2, -2, 3, -3, 4, -4, 5, 6, 7]) {
      const day = addDays(from, offset);
      if (monthOf(day) === month && day > me.today && day !== from && !skip.includes(day))
        return day;
    }
    throw new Error("no free day in the month");
  };
  const dragTo = pickDay(a!.day, []);
  const keyTo = pickDay(b!.day, [dragTo]);

  await page.goto(`/plan/calendar?month=${month}&view=weeks`);
  await page.getByRole("button", { name: "Weeks", exact: true }).waitFor();
  expect(await page.locator('li[draggable="true"]').count()).toBe(0); // not editing yet
  await page.getByRole("button", { name: "Edit plan" }).click();

  // Drag: the source day is open, the target day stays collapsed and is still a drop target.
  await openDay(page, a!.day);
  await entryItem(page, a!).dragTo(dayItem(page, dragTo).getByRole("heading", { level: 3 }));
  await expect(page.getByText(/Moved .* to /).first()).toBeVisible();
  await expect
    .poll(async () => (await plan(page, me)).find((e) => e.id === a!.id)?.day)
    .toBe(dragTo);

  // Keyboard: the "Move to…" field and Enter.
  await openDay(page, b!.day);
  const item = entryItem(page, b!);
  await item.getByLabel("Move to…").fill(keyTo);
  await item.getByLabel("Move to…").press("Enter");
  await expect
    .poll(async () => (await plan(page, me)).find((e) => e.id === b!.id)?.day)
    .toBe(keyTo);

  // Both persist after a reload and show as manual.
  await page.reload();
  await page.getByRole("button", { name: "Edit plan" }).click();
  await openDay(page, dragTo);
  await openDay(page, keyTo);
  for (const [moved, day] of [
    [a!, dragTo],
    [b!, keyTo],
  ] as const) {
    const row = dayItem(page, day)
      .locator('li[draggable="true"]')
      .filter({ hasText: moved.concept.title });
    await expect(row.first()).toContainText("manual");
    await expect(row.first()).not.toContainText("auto");
  }
  const saved = await plan(page, me);
  for (const [moved, day] of [
    [a!, dragTo],
    [b!, keyTo],
  ] as const) {
    const now = saved.find((e) => e.id === moved.id)!;
    expect(now.day).toBe(day);
    expect(now.origin).toBe("manual");
  }

  // A re-applied draft keeps them.
  await applyDraft(page);
  const redrafted = await plan(page, me);
  for (const [moved, day] of [
    [a!, dragTo],
    [b!, keyTo],
  ] as const) {
    const now = redrafted.find((e) => e.id === moved.id);
    expect(now?.day).toBe(day);
    expect(now?.origin).toBe("manual");
  }
});

test("the overload report and the unplaced count lead the draft", async ({ page }, testInfo) => {
  const me = await startAccount(page, "overload", testInfo.project.name, { daily_pages: 1 });
  await putSettings(page.request, me.csrf_token, {
    exam_date: addDays(me.today, 6),
    papers: [1],
    daily_pages: 1,
  });
  await page.goto("/plan/draft");
  await page.getByRole("button", { name: "Preview draft" }).click();
  const fits = page.getByRole("heading", { level: 2, name: "Does it fit?" });
  const summary = page.getByRole("heading", { level: 2, name: "Summary" });
  await expect(fits).toBeVisible();
  const unplaced = page.getByText(/\d+ topics have no day before the exam/);
  await expect(unplaced).toBeVisible();
  const count = Number(/(\d+) topics/.exec((await unplaced.innerText()).replace(/,/g, ""))?.[1]);
  expect(count).toBeGreaterThan(0);
  await expect(page.getByText(/First read: \d+/)).toBeVisible();
  const [y1, y2] = [await fits.boundingBox(), await summary.boundingBox()];
  expect(y1!.y).toBeLessThan(y2!.y);
  for (const name of ["Hours a week", "Daily pages", "Papers", "Exam date"]) {
    await expect(page.getByRole("link", { name })).toHaveAttribute("href", "/settings");
  }
  await expect(page.getByRole("button", { name: "Show entries" }).first()).toBeVisible();
});

test("drafting without an exam date explains and links to Settings", async ({ page }, testInfo) => {
  await startAccount(page, "noexam", testInfo.project.name, { exam_date: null });
  await page.goto("/plan/draft");
  await expect(page.getByText("A plan needs an exam date.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Set the exam date in Settings" })).toHaveAttribute(
    "href",
    "/settings",
  );
  await expect(page.getByRole("button", { name: "Preview draft" })).toHaveCount(0);
});
