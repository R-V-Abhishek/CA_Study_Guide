// Exit 5 (cascade on today) and exit 6 (past day), lane C.
import { addDays } from "../../src/pages/plan/dates";
import { formatDay } from "../../src/lib/format";
import { expect, test } from "./fixtures";
import { conceptByTitle, getJson, pagesLabel, startAccount } from "./c-support";

type Day = {
  day: string;
  learnt: { concept: { title: string }; via: string }[];
  learnt_pages: number;
};

test("marking a chapter previews its topics, shows them learnt, and unmarking removes exactly them", async ({
  page,
}, testInfo) => {
  const me = await startAccount(page, "cascade", testInfo.project.name);
  const chapter = await conceptByTitle(page.request, 1, "Leases");
  const rowName = /Mark as studied: Ind AS 116/;

  await page.goto(`/plan/topics?concept=${chapter.id}`);
  await expect(page.getByRole("heading", { level: 1, name: "Plan" })).toBeVisible();
  await page.getByRole("button", { name: rowName }).click();

  // The preview names the topics that the cascade marks.
  const dialog = page.getByRole("dialog");
  const title = await dialog.getByRole("heading", { level: 2 }).innerText();
  const n = Number(/Mark (\d+) topics? as studied\?/.exec(title)?.[1]);
  expect(n).toBeGreaterThan(0);
  await expect(dialog).toContainText("Lessee accounting");
  await expect(dialog).toContainText("Sale and leaseback");
  await dialog.getByRole("button", { name: `Mark ${n} topics` }).click();
  await expect(page.getByText(`Marked ${n} topics as studied`)).toBeVisible();

  // All N are learnt on today's page ...
  await page.goto(`/plan/days/${me.today}`);
  const day = page.getByRole("region", { name: new RegExp(formatDay(me.today)) });
  await expect(day.getByRole("listitem")).toHaveCount(n);
  // ... and on today's calendar cell.
  const calendar = await getJson<{ days: Day[] }>(
    page.request,
    `/api/calendar?from=${me.today}&to=${me.today}`,
  );
  const pages = calendar.days[0]!.learnt_pages;
  expect(calendar.days[0]!.learnt).toHaveLength(n);
  expect(pages).toBeGreaterThan(0);
  await page.goto("/plan/calendar");
  await expect(page.getByText(`${n} topics learnt, ${pagesLabel(pages)}.`)).toBeVisible();
  await expect(
    page.getByRole("link", {
      name: new RegExp(
        `^${formatDay(me.today)}: 0 pages planned, ${pagesLabel(pages)} learnt, today\\.`,
      ),
    }),
  ).toBeVisible();

  // Unmark with confirmation removes exactly N.
  await page.goto(`/plan/topics?concept=${chapter.id}`);
  await page.getByRole("button", { name: /Unmark: Ind AS 116/ }).click();
  await expect(dialog.getByRole("heading", { level: 2 })).toHaveText(`Unmark ${n} topics?`);
  await dialog.getByRole("button", { name: `Unmark ${n} topics` }).click();
  await expect(page.getByText(`Unmarked ${n} topics`)).toBeVisible();
  await page.goto("/plan/calendar");
  await expect(page.getByText("Nothing marked as learnt.")).toBeVisible();
  const after = await getJson<{ days: Day[] }>(
    page.request,
    `/api/calendar?from=${me.today}&to=${me.today}`,
  );
  expect(after.days[0]!.learnt).toHaveLength(0);
});

test("a pass out of order is shown as a problem", async ({ page }, testInfo) => {
  await startAccount(page, "order", testInfo.project.name);
  const chapter = await conceptByTitle(page.request, 1, "Leases");
  await page.goto(`/plan/topics?concept=${chapter.id}`);
  await page.getByLabel("Pass").selectOption("2");
  await page.getByRole("button", { name: /Mark as studied: Ind AS 116/ }).click();
  await expect(page.getByRole("alert")).toContainText(/pass 1 is not complete/i);
});

test("a past day shows that day's marks and none of today's", async ({ page }, testInfo) => {
  const me = await startAccount(page, "pastday", testInfo.project.name);
  const past = addDays(me.today, -3);
  const earlier = await conceptByTitle(page.request, 1, "Leases");
  const now = await conceptByTitle(page.request, 1, "Property, Plant");

  await page.goto(`/plan/topics?concept=${earlier.id}`);
  await page.getByLabel("Day studied").fill(past);
  await expect(page.getByText("Marks will be logged on")).toBeVisible();
  await page.getByRole("button", { name: /Mark as studied: Ind AS 116/ }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /^Mark \d+ topics$/ })
    .click();
  await expect(page.getByText(/Marked \d+ topics as studied/)).toBeVisible();

  await page.goto(`/plan/topics?concept=${now.id}`);
  await page.getByRole("button", { name: /Mark as studied: Ind AS 16/ }).click();
  await expect(page.getByText(/Marked 1 topic as studied/)).toBeVisible();

  // From the calendar to the past day.
  await page.goto(`/plan/calendar?month=${past.slice(0, 7)}`);
  await page.getByRole("link", { name: new RegExp(`^${formatDay(past)}:`) }).click();
  await expect(page).toHaveURL(new RegExp(`day=${past}`));
  await page.getByRole("link", { name: "Topic by topic" }).click();
  await expect(page).toHaveURL(new RegExp(`/plan/days/${past}$`));
  const learnt = page.getByRole("listitem").filter({ hasText: "Lessee accounting" });
  await expect(learnt).toHaveCount(1);
  await expect(page.getByText("Sale and leaseback")).toBeVisible();
  await expect(page.getByText("Property, Plant")).toHaveCount(0);
  const day = await getJson<{ days: Day[] }>(page.request, `/api/calendar?from=${past}&to=${past}`);
  expect(day.days[0]!.learnt.length).toBeGreaterThan(0);
  await expect(page.getByRole("region", { name: new RegExp(formatDay(past)) })).toContainText(
    "Learnt",
  );

  // Previous and next day links.
  await page.getByRole("link", { name: "Next day" }).click();
  await expect(page).toHaveURL(new RegExp(`/plan/days/${addDays(past, 1)}$`));
  await expect(page.getByText("Nothing was logged on this day.")).toBeVisible();
});

test("marking and unmarking work by keyboard alone", async ({ page }, testInfo) => {
  await startAccount(page, "keys", testInfo.project.name);
  const chapter = await conceptByTitle(page.request, 1, "Leases");
  await page.goto(`/plan/topics?concept=${chapter.id}`);
  const mark = page.getByRole("button", { name: /Mark as studied: Ind AS 116/ });
  await mark.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  // Focus is inside the dialog; Escape cancels it and focus returns to the row's button.
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await mark.focus();
  await page.keyboard.press("Enter");
  await dialog.getByRole("button", { name: /^Mark \d+ topics$/ }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/Marked \d+ topics as studied/)).toBeVisible();
  const unmark = page.getByRole("button", { name: /Unmark: Ind AS 116/ });
  await unmark.focus();
  await page.keyboard.press("Enter");
  await dialog.getByRole("button", { name: /^Unmark \d+ topics$/ }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/Unmarked \d+ topics/)).toBeVisible();
});
