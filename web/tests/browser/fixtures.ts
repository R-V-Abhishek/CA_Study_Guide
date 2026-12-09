/**
 * Shared Playwright helpers (F0 L0). Tests run against castudy/testing/browser_server.py:
 * a disposable seeded database, the test build, and the dev sign-in (no Auth0).
 */
import { expect, test as base, type APIRequestContext, type Page } from "@playwright/test";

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

const DEFAULT_SETTINGS = {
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
