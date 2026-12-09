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
