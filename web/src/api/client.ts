/**
 * The one way the app talks to the API (F0 contract 3).
 *
 * - Same-origin, relative `/api` URLs; the session cookie is sent by the browser.
 * - Every non-2xx response becomes an `ApiProblem` (`unwrap`), including proxy and HTML error
 *   pages (code `unexpected_response`).
 * - Every non-GET request carries `X-CSRF-Token` from the cached `/api/me`. A 403
 *   `csrf_rejected` refetches `/api/me` once and retries once.
 * - A 401 `session_expired` clears the query cache and goes to `/sign-in?return_to=<path>`.
 * - Types come only from `generated.ts`; nothing here describes an API shape by hand.
 */
import { QueryClient } from "@tanstack/react-query";
import createClient from "openapi-fetch";
import type { components, paths } from "./generated";
import { keys } from "./keys";

export type Schemas = components["schemas"];
export type Me = Schemas["Me"];
export type FieldError = Schemas["FieldError"];
type Problem = Schemas["Problem"];

export const CSRF_HEADER = "X-CSRF-Token";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export class ApiProblem extends Error {
  readonly status: number;
  readonly code: string;
  readonly title: string;
  readonly detail: string | null;
  readonly errors: FieldError[];

  constructor(problem: {
    status: number;
    code: string;
    title: string;
    detail?: string | null | undefined;
    errors?: FieldError[] | null | undefined;
  }) {
    super(problem.detail ?? problem.title);
    this.name = "ApiProblem";
    this.status = problem.status;
    this.code = problem.code;
    this.title = problem.title;
    this.detail = problem.detail ?? null;
    this.errors = problem.errors ?? [];
  }

  /**
   * Field errors keyed by their path inside the request body, e.g. `hours_per_week` or
   * `papers.0`. Errors on the body as a whole (a model rule) are keyed `""`.
   */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const error of this.errors) {
      const path = (error.loc[0] === "body" ? error.loc.slice(1) : error.loc).join(".");
      out[path] ??= error.msg;
    }
    return out;
  }
}

function isProblem(body: unknown): body is Problem {
  if (typeof body !== "object" || body === null) return false;
  const candidate = body as Record<string, unknown>;
  return typeof candidate.code === "string" && typeof candidate.status === "number";
}

export function toProblem(response: Response, body: unknown): ApiProblem {
  if (isProblem(body)) return new ApiProblem(body);
  return new ApiProblem({
    status: response.status,
    code: "unexpected_response",
    title: response.statusText || "Unexpected response",
    detail: `The server answered ${response.status} without a problem body.`,
  });
}

export function signInPath(returnTo: string): string {
  return `/sign-in?return_to=${encodeURIComponent(returnTo)}`;
}

function currentPath(): string {
  return window.location.pathname + window.location.search + window.location.hash;
}

let redirecting = false;
let sessionExpiredHandler = (returnTo: string): void => {
  window.location.assign(signInPath(returnTo));
};

/** The shell may replace the default full-page redirect with a router navigation. */
export function setSessionExpiredHandler(handler: (returnTo: string) => void): void {
  sessionExpiredHandler = handler;
}

function sessionExpired(): void {
  queryClient.clear();
  if (redirecting || window.location.pathname === "/sign-in") return;
  redirecting = true;
  sessionExpiredHandler(currentPath());
  queueMicrotask(() => {
    redirecting = false;
  });
}

async function problemCode(response: Response): Promise<string | null> {
  try {
    const body: unknown = await response.clone().json();
    return isProblem(body) ? body.code : null;
  } catch {
    return null;
  }
}

async function csrfToken(fresh: boolean): Promise<string | null> {
  if (!fresh) {
    const cached = queryClient.getQueryData<Me>(keys.me());
    if (cached) return cached.csrf_token;
  }
  try {
    const me = await queryClient.fetchQuery({ ...meQuery, staleTime: fresh ? 0 : 30_000 });
    return me.csrf_token;
  } catch {
    return null; // no session yet (e.g. the dev sign-in itself); send without a token
  }
}

async function send(request: Request, freshToken: boolean): Promise<Response> {
  const outgoing = request.clone();
  if (!SAFE_METHODS.has(outgoing.method) && !outgoing.url.endsWith("/api/auth/dev-login")) {
    const token = await csrfToken(freshToken);
    if (token) outgoing.headers.set(CSRF_HEADER, token);
  }
  return globalThis.fetch(outgoing);
}

async function apiFetch(request: Request): Promise<Response> {
  let response = await send(request, false);
  if (response.status === 403 && !SAFE_METHODS.has(request.method)) {
    if ((await problemCode(response)) === "csrf_rejected") {
      response = await send(request, true);
    }
  }
  if (response.status === 401 && (await problemCode(response)) === "session_expired") {
    sessionExpired();
  }
  return response;
}

// The page's own origin (same-origin requests); explicit because Request needs an absolute URL
// outside a browser document (tests).
export const api = createClient<paths>({ baseUrl: window.location.origin, fetch: apiFetch });

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Await an `api.*` call: its data, or a thrown `ApiProblem`. */
export async function unwrap<T>(pending: Promise<Result<T>>): Promise<T> {
  let result: Result<T>;
  try {
    result = await pending;
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new ApiProblem({
        status: 0,
        code: "unexpected_response",
        title: "Unexpected response",
        detail: "The server answered with something other than JSON.",
      });
    }
    throw error; // network failure: TypeError, retried by the query defaults
  }
  const { data, error, response } = result;
  if (!response.ok || error !== undefined) throw toProblem(response, error);
  return data as T;
}

export const meQuery = {
  queryKey: keys.me(),
  queryFn: (): Promise<Me> => unwrap(api.GET("/api/me")),
};

function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiProblem && error.status >= 400 && error.status < 500) return false;
  return failureCount < 2;
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: shouldRetry, refetchOnWindowFocus: false },
    mutations: { retry: false },
  },
});

/** Mark every query under these key prefixes stale (use with `STALE_AFTER` in `keys.ts`). */
export async function invalidate(prefixes: readonly (readonly string[])[]): Promise<void> {
  await Promise.all(prefixes.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
}
