// F12 polish lane A: Today grouping, the Weeks view, the Draft summary and the calendar.
// POLISH_SUBJECT is shared by both browsers' runs, so these specs only read it.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { displayTitle, formatDay, formatNumber, formatWeekday } from "../../src/lib/format";
import { addDays, monthOf, monthWeeks } from "../../src/pages/plan/dates";
import { foldLabel, visibleWeeks } from "../../src/pages/plan/weeks";
import { getJson, startAccount } from "./c-support";
import {
  POLISH_SUBJECT,
  expect,
  expectOneMarginColumn,
  expectPageGrid,
  expectRowActionsOnFirstLine,
  signIn,
  test,
  type SignedIn,
} from "./fixtures";

type Entry = {
  pages: number;
  planned_day: string;
  rolled_over: boolean;
  pass_no: number;
  concept: { paper: number; path: string };
  chapter: { id: number; title: string; path: string } | null;
};
type CalendarDay = { day: string; planned_pages: number; planned: Entry[] };

async function today(page: Page): Promise<{ me: SignedIn; day: CalendarDay }> {
  const me = await signIn(page.request, POLISH_SUBJECT, "Polish");
  const calendar = await getJson<{ days: CalendarDay[] }>(
    page.request,
    `/api/calendar?from=${me.today}&to=${me.today}`,
  );
  return { me, day: calendar.days[0]! };
}

async function openToday(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Next chapter" }).getByRole("link")).toBeVisible();
}

test("Today shows one line per chapter and pass, with totals from the calendar", async ({
  page,
}) => {
  const { day } = await today(page);
  expect(day.planned.length).toBeGreaterThanOrEqual(5);
  await openToday(page);
  const groups = new Map<string, Entry[]>();
  for (const entry of day.planned) {
    const key = `${entry.chapter?.id}-${entry.pass_no}`;
    groups.set(key, [...(groups.get(key) ?? []), entry]);
  }
  expect(groups.size).toBeGreaterThan(2);
  const [first, ...rest] = [...groups.values()];
  const pages = (entries: Entry[]) => entries.reduce((sum, e) => sum + e.pages, 0);
  const count = (n: number) => `${formatNumber(n)} ${n === 1 ? "page" : "pages"}`;

  const next = page.getByRole("region", { name: "Next chapter" });
  await expect(
    next.getByRole("heading", { name: displayTitle(first![0]!.chapter!.title) }),
  ).toBeVisible();
  await expect(next).toContainText(count(pages(first!)));
  const rolled = first!.filter((e) => e.rolled_over);
  if (rolled.length > 0)
    await expect(next).toContainText(
      `carried over from ${formatDay(rolled[0]!.planned_day, { year: false })}`,
    );

  const later = page.getByRole("list", { name: "Later today" });
  await expect(later.getByRole("listitem")).toHaveCount(rest.length);
  for (const [i, entries] of rest.entries()) {
    const row = later.getByRole("listitem").nth(i);
    const verb = entries[0]!.pass_no === 1 ? "Read" : "Revise";
    await expect(row).toContainText(`${verb} ${displayTitle(entries[0]!.chapter!.title)}`);
    await expect(row).toContainText(`Paper ${entries[0]!.concept.paper}`);
    await expect(row).toContainText(count(pages(entries)));
  }
  expect(pages(day.planned)).toBe(day.planned_pages);
});

for (const [width, height] of [
  [1440, 820],
  [1280, 820],
] as const) {
  test(`Today fits one screen at ${width} px`, async ({ page }) => {
    await today(page);
    await page.setViewportSize({ width, height });
    await openToday(page);
    await expectPageGrid(page);
    const scrolls = await page.evaluate(
      () => document.documentElement.scrollHeight - document.documentElement.clientHeight,
    );
    expect(scrolls).toBeLessThanOrEqual(0);
    expect(await page.locator("a, button, input").count()).toBeLessThan(30);
  });
}

test("Topics rows keep their actions beside the figures, not the chapter name", async ({
  page,
}) => {
  await signIn(page.request, POLISH_SUBJECT, "Polish");
  await page.goto("/plan/topics");
  await expect(page.getByRole("button", { name: /^Mark as studied: / }).first()).toBeVisible();
  await expectRowActionsOnFirstLine(
    page,
    {
      rows: ".tree-row-line:has(.tree-actions .btn)",
      title: ".tree-title",
      actions: ".tree-actions",
    },
    1,
  );
  const gap = await page.evaluate(() => {
    const row = document.querySelector(".tree-row-line:has(.tree-actions .btn)")!;
    const title = row.querySelector(".tree-title")!.getBoundingClientRect();
    const actions = row.querySelector(".tree-actions")!.getBoundingClientRect();
    return { titleRight: title.right, actionsLeft: actions.left };
  });
  expect(gap.actionsLeft).toBeGreaterThanOrEqual(gap.titleRight);
});

test("the per-pass table on Progress has a row per paper and no '0 of 0 pages'", async ({
  page,
}) => {
  await signIn(page.request, POLISH_SUBJECT, "Polish");
  await page.goto("/analysis");
  await page.getByRole("button", { name: "Show details" }).click();
  const table = page.getByRole("table", { name: /Topics studied in each pass/ });
  await expect(table).toBeVisible();
  for (const name of [
    "Paper",
    "First read",
    "Revision 1",
    "Revision 2",
    "Revision 3",
    "Pages read",
  ]) {
    await expect(table.getByRole("columnheader", { name })).toBeVisible();
  }
  await expect(page.getByText("0 of 0 pages")).toHaveCount(0);
});

test("the Weeks view shows one line per day and opens a day on request", async ({ page }) => {
  const { me, day } = await today(page);
  const month = monthOf(me.today);
  await page.goto("/plan/calendar?view=weeks");
  await expect(
    page.getByRole("heading", {
      level: 3,
      name: new RegExp(`^${formatWeekday(me.today)} ${formatDay(me.today, { year: false })}`),
    }),
  ).toBeVisible();

  const { weeks, hidden } = visibleWeeks(month, me.today, false);
  const shown = weeks.flat().length;
  const lines = page.locator("[data-day] .day-line");
  expect(await lines.count()).toBeLessThanOrEqual(shown);
  expect(await page.locator("[data-day]").count()).toBe(await lines.count());
  const earlier = page.getByRole("button", { name: "Show earlier weeks" });
  if (hidden > 0) await expect(earlier).toBeVisible();
  else await expect(earlier).toHaveCount(0);

  // Past days with nothing planned fold into one line.
  const start = weeks[0]![0]!;
  if (start < me.today) {
    await expect(
      page.getByText(`${foldLabel(start, addDays(me.today, -1))}: nothing planned`),
    ).toBeVisible();
  }
  await expectOneMarginColumn(page);

  // Today's line has its figures, collapsed; opening it lists its entries.
  const label = `${formatWeekday(me.today)} ${formatDay(me.today, { year: false })}`;
  const line = page.locator(`[data-day="${me.today}"]`);
  await expect(line).toContainText(`${day.planned_pages} pages planned`);
  await expect(line).toContainText(`${day.planned.length} topics`);
  await expect(line.locator("li")).toHaveCount(0);
  const toggle = page.getByRole("button", { name: `Show entries, ${label}` });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await expect(line.locator("li")).toHaveCount(day.planned.length);
  await expect(page.getByRole("button", { name: `Hide entries, ${label}` })).toHaveAttribute(
    "aria-expanded",
    "true",
  );

  // Earlier weeks come back on request, folded across week boundaries.
  if (hidden > 0) {
    await earlier.click();
    const first = monthWeeks(month)[0]![0]!;
    await expect(
      page.getByText(`${foldLabel(first, addDays(me.today, -1))}: nothing planned`),
    ).toBeVisible();
    await expect(earlier).toHaveCount(0);
  }
});

test("the month grid shows planned pages only on future days and dims other months", async ({
  page,
}) => {
  const { me } = await today(page);
  await page.goto("/plan/calendar");
  const cell = (day: string) => page.locator(`a.cal-cell[href$="${day}"]`);
  await expect(cell(me.today)).toBeVisible();
  const future = await page.evaluate((current) => {
    return [...document.querySelectorAll("a.cal-cell")]
      .filter((el) => (el.getAttribute("href") ?? "").slice(-10) > current)
      .map((el) => el.querySelector(".cal-figure")?.textContent ?? "");
  }, me.today);
  expect(future.some((text) => text.includes("/"))).toBe(false);
  const outside = await page.locator('a.cal-cell[data-outside="true"]').count();
  const month = monthWeeks(monthOf(me.today)).flat();
  expect(outside).toBe(month.filter((d) => monthOf(d) !== monthOf(me.today)).length);
  await expectPageGrid(page);
});

test("the Draft summary pairs each figure with its label", async ({ page }, testInfo) => {
  await startAccount(page, "polish-draft", testInfo.project.name);
  await page.goto("/plan/draft");
  await page.getByRole("button", { name: "Preview draft" }).click();
  const summary = page.getByRole("region", { name: "Summary" });
  await expect(summary).toBeVisible();
  const rows = await page.evaluate(() =>
    [...document.querySelectorAll('dl[aria-label="Draft summary"] .stat')].map((stat) => {
      const dt = stat.querySelector("dt")!.getBoundingClientRect();
      const dd = stat.querySelector("dd")!.getBoundingClientRect();
      return {
        term: stat.querySelector("dt")!.textContent,
        value: stat.querySelector("dd")!.textContent,
        sameRow: Math.abs(dt.top + dt.height / 2 - (dd.top + dd.height / 2)) < 6,
        near: Math.abs(dt.left - dd.right) < 40,
      };
    }),
  );
  expect(rows.map((r) => r.term)).toEqual([
    "study days before the exam",
    "pages a day of capacity",
    "entries",
    "pages",
  ]);
  for (const row of rows) {
    expect(row.sameRow).toBe(true);
    expect(row.near).toBe(true);
    expect(row.value).toMatch(/^[\d,]+$/);
  }
  // The summary has nothing in the margin; the fit result leads "Does it fit?".
  await expect(summary.locator(".margin-cell:not(:empty)")).toHaveCount(0);
  const fit = page.getByRole("region", { name: "Does it fit?" }).getByRole("status");
  await expect(fit).toContainText(/It (does not fit|fits)\./);
  await expectOneMarginColumn(page);
});

for (const theme of ["light", "dark"] as const) {
  for (const [name, path, ready] of [
    ["Today", "/", "Next chapter"],
    ["Plan calendar", "/plan/calendar", "Month"],
    ["Plan weeks", "/plan/calendar?view=weeks", "Weeks"],
    ["Plan topics", "/plan/topics", "Topics"],
  ] as const) {
    test(`axe finds no serious problems on ${name} in ${theme}`, async ({ page }) => {
      await signIn(page.request, POLISH_SUBJECT, "Polish");
      await page.emulateMedia({ colorScheme: theme });
      await page.goto(path);
      if (path === "/") {
        await expect(page.getByRole("region", { name: "Next chapter" })).toBeVisible();
      } else {
        await expect(page.getByRole("heading", { level: 1, name: "Plan" })).toBeVisible();
        await expect(
          page
            .getByRole("heading", { name: ready })
            .or(page.getByRole("button", { name: ready }))
            .first(),
        ).toBeVisible();
        if (path.includes("weeks")) {
          await page
            .getByRole("button", { name: /^Show entries/ })
            .first()
            .click();
        }
      }
      await page.evaluate((value) => {
        document.documentElement.dataset.theme = value;
      }, theme);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, JSON.stringify(serious, null, 2)).toEqual([]);
    });
  }
}

test.describe("at 375 px", () => {
  test.use({ viewport: { width: 375, height: 800 } });

  for (const [name, path] of [
    ["Today", "/"],
    ["Calendar", "/plan/calendar"],
    ["Weeks", "/plan/calendar?view=weeks"],
  ] as const) {
    test(`${name} does not scroll sideways`, async ({ page }) => {
      await signIn(page.request, POLISH_SUBJECT, "Polish");
      await page.goto(path);
      if (path === "/") {
        await expect(page.getByRole("region", { name: "Next chapter" })).toBeVisible();
      } else {
        await expect(page.getByRole("button", { name: "Weeks", exact: true })).toBeVisible();
        await expect(page.locator("a.cal-cell, [data-day]").first()).toBeVisible();
      }
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow).toBeLessThanOrEqual(0);
    });
  }

  test("no calendar cell clips its figure", async ({ page }) => {
    await signIn(page.request, POLISH_SUBJECT, "Polish");
    await page.goto("/plan/calendar");
    await expect(page.locator("a.cal-cell").first()).toBeVisible();
    const clipped = await page.evaluate(() =>
      [...document.querySelectorAll("a.cal-cell")].flatMap((cell) => {
        const box = cell.getBoundingClientRect();
        return [...cell.querySelectorAll(".cal-figure span")]
          .filter((span) => span.getBoundingClientRect().right > box.right + 0.5)
          .map(() => cell.getAttribute("href"));
      }),
    );
    expect(clipped).toEqual([]);
  });
});
