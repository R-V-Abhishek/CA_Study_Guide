/**
 * Shared Playwright helpers (F0 L0). Tests run against castudy/testing/browser_server.py:
 * a disposable seeded database, the test build, and the dev sign-in (no Auth0).
 */
import { expect, test as base, type APIRequestContext, type Page } from "@playwright/test";
import type { components } from "../../src/api/generated";

type StudySettings = components["schemas"]["StudySettings-Input"];

export type SignedIn = { csrf_token: string; display_name: string; today: string };

/** Sign in through the dev sign-in; the session cookie lands in the page's context. */
export async function signIn(
  request: APIRequestContext,
  subject = "dev|owner",
  displayName = "Owner",
): Promise<SignedIn> {
  const response = await request.post("/api/auth/dev-login", {
    data: { subject, display_name: displayName },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()) as SignedIn;
}

/** Fails the test on any uncaught page error or console error. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  return errors;
}

export const test = base;
export { expect };

const DEFAULT_SETTINGS: StudySettings = {
  exam_date: null,
  papers: [1, 2, 3, 4, 5, 6],
  study_weekdays: [0, 1, 2, 3, 4, 5, 6],
  hours_per_week: "20",
  minutes_per_topic: 45,
  daily_pages: null,
  revision_intervals: [3, 7, 21, 60],
  show_outdated: false,
};

/** Put a subject's settings back to the defaults (the database lives for the whole run). */
export async function resetSettings(request: APIRequestContext, csrfToken: string): Promise<void> {
  const response = await request.put("/api/settings", {
    data: DEFAULT_SETTINGS,
    headers: { "X-CSRF-Token": csrfToken },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

/** Record the `/api/` requests the page makes (method and path), from now on. */
export function watchApi(page: Page): { method: string; path: string }[] {
  const seen: { method: string; path: string }[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname.startsWith("/api/"))
      seen.push({ method: request.method(), path: url.pathname });
  });
  return seen;
}

/** Save settings for the signed-in subject: the defaults plus `overrides` (F1/F2 L0). */
export async function setSettings(
  request: APIRequestContext,
  csrfToken: string,
  overrides: Partial<StudySettings>,
): Promise<void> {
  const response = await request.put("/api/settings", {
    data: { ...DEFAULT_SETTINGS, ...overrides },
    headers: { "X-CSRF-Token": csrfToken },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

/**
 * The layout rule as a test (F1/F2 contract 7, U1 contract C5): within a page, or within each of
 * its two columns, every note sits in one notes column. Call it on every new page once its
 * content has loaded. `atLeast` guards against passing on a page with no notes (U10).
 */
export async function expectOneMarginColumn(page: Page, atLeast = 1): Promise<void> {
  const { count, uneven } = await page.evaluate(() => {
    const groups = new Map<Element | null, Set<string>>();
    const cells = [...document.querySelectorAll("main .margin-cell, main .tree-margin")];
    for (const cell of cells) {
      const grid = cell.closest(".column, .page");
      const box = cell.getBoundingClientRect();
      const edges = [Math.round(box.left), Math.round(box.right)].join("-");
      groups.set(grid, (groups.get(grid) ?? new Set()).add(edges));
    }
    return {
      count: cells.length,
      uneven: [...groups.values()].filter((edges) => edges.size > 1).map((edges) => [...edges]),
    };
  });
  expect(count).toBeGreaterThanOrEqual(atLeast);
  expect(uneven).toEqual([]);
}

/** Two-column pages: the columns start at one height, don't overlap, and nothing scrolls sideways. */
export async function expectPageGrid(page: Page): Promise<void> {
  const grid = await page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    columns: [...document.querySelectorAll("main .columns")].map((el) =>
      [...el.children].map((child) => {
        const box = child.getBoundingClientRect();
        return { top: Math.round(box.top), left: box.left, right: box.right };
      }),
    ),
  }));
  expect(grid.overflow).toBeLessThanOrEqual(0);
  expect(grid.columns.length).toBeGreaterThan(0);
  for (const [start, end] of grid.columns) {
    expect(start!.top).toBe(end!.top);
    expect(end!.left).toBeGreaterThan(start!.right);
  }
}

/** The browser seed's account with a grouped plan for today and an imported v1 mock (F12 L0). */
export const POLISH_SUBJECT = "dev|polish";

/**
 * Row shape as a test (F12 polish C7): in every row matched by `rows`, the actions sit on the
 * title's first line, however long the title. `title` and `actions` are selectors inside a
 * row. Checks at least `atLeast` rows (U10).
 */
export async function expectRowActionsOnFirstLine(
  page: Page,
  selectors: { rows: string; title: string; actions: string },
  atLeast = 1,
): Promise<void> {
  const misses = await page.evaluate(({ rows, title, actions }) => {
    const found = [...document.querySelectorAll(rows)];
    const off = found.flatMap((row) => {
      const titleEl = row.querySelector(title);
      const actionsEl = row.querySelector(actions);
      if (!titleEl || !actionsEl) return [`missing title or actions in: ${row.textContent}`];
      const first = titleEl.getClientRects()[0];
      const box = actionsEl.getBoundingClientRect();
      if (!first || box.height === 0) return [`not rendered: ${row.textContent}`];
      const titleMid = first.top + first.height / 2;
      return box.top <= titleMid && box.bottom >= titleMid ? [] : [row.textContent ?? ""];
    });
    return { count: found.length, off };
  }, selectors);
  expect(misses.count).toBeGreaterThanOrEqual(atLeast);
  expect(misses.off).toEqual([]);
}
