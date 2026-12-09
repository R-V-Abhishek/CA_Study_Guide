import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  api,
  ApiProblem,
  CSRF_HEADER,
  queryClient,
  setSessionExpiredHandler,
  signInPath,
  unwrap,
} from "../../src/api/client";
import { keys } from "../../src/api/keys";

const ME = {
  account_id: 1,
  display_name: "Owner",
  email: null,
  exam_date: null,
  today: "2026-12-07",
  csrf_token: "token-1",
};

const SETTINGS = {
  exam_date: "2027-05-02",
  papers: [1, 2, 3, 4, 5, 6],
  study_weekdays: [0, 1, 2, 3, 4, 5],
  hours_per_week: 20,
  minutes_per_topic: 45,
  daily_pages: null,
  revision_intervals: [3, 7, 21, 60],
  show_outdated: false,
};
const BODY = JSON.stringify(SETTINGS);

function json(status: number, body: unknown, type = "application/json"): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": type } });
}

function problem(status: number, code: string, extra: object = {}): Response {
  return json(
    status,
    { type: "about:blank", title: "Error", status, code, ...extra },
    "application/problem+json",
  );
}

let calls: Request[];
let responses: (Response | ((r: Request) => Response))[];

beforeEach(() => {
  calls = [];
  responses = [];
  queryClient.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      calls.push(request);
      const next = responses.shift();
      if (!next) throw new Error(`unexpected request ${request.method} ${request.url}`);
      return Promise.resolve(typeof next === "function" ? next(request) : next);
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("unwrap and ApiProblem", () => {
  test("returns data on success", async () => {
    responses.push(json(200, ME));
    await expect(unwrap(api.GET("/api/me"))).resolves.toEqual(ME);
  });

  test("a problem body becomes an ApiProblem with field errors", async () => {
    queryClient.setQueryData(keys.me(), ME);
    responses.push(
      problem(422, "validation_error", {
        errors: [
          { loc: ["body", "hours_per_week"], msg: "must be greater than 0", type: "greater_than" },
          { loc: ["body", "papers", 0], msg: "bad paper", type: "value_error" },
          { loc: ["body"], msg: "model rule", type: "value_error" },
        ],
      }),
    );
    const error = await unwrap(api.PUT("/api/settings", { body: SETTINGS })).catch(
      (e: unknown) => e,
    );
    expect(error).toBeInstanceOf(ApiProblem);
    const p = error as ApiProblem;
    expect([p.status, p.code]).toEqual([422, "validation_error"]);
    expect(p.fieldErrors()).toEqual({
      hours_per_week: "must be greater than 0",
      "papers.0": "bad paper",
      "": "model rule",
    });
  });

  test("an HTML error page becomes unexpected_response", async () => {
    responses.push(
      new Response("<html>502 Bad Gateway</html>", {
        status: 502,
        statusText: "Bad Gateway",
        headers: { "content-type": "text/html" },
      }),
    );
    const error = (await unwrap(api.GET("/api/me")).catch((e: unknown) => e)) as ApiProblem;
    expect(error).toBeInstanceOf(ApiProblem);
    expect([error.status, error.code]).toEqual([502, "unexpected_response"]);
  });
});

describe("CSRF", () => {
  test("non-GET requests carry the cached token; GETs do not", async () => {
    queryClient.setQueryData(keys.me(), ME);
    responses.push(json(200, {}), json(200, {}));
    await unwrap(api.GET("/api/settings"));
    await unwrap(api.PUT("/api/settings", { body: SETTINGS }));
    expect(calls[0]!.headers.get(CSRF_HEADER)).toBeNull();
    expect(calls[1]!.headers.get(CSRF_HEADER)).toBe("token-1");
  });

  test("csrf_rejected refetches /me once and retries once", async () => {
    queryClient.setQueryData(keys.me(), ME);
    responses.push(
      problem(403, "csrf_rejected"),
      json(200, { ...ME, csrf_token: "token-2" }),
      json(200, { saved: true }),
    );
    await expect(unwrap(api.PUT("/api/settings", { body: SETTINGS }))).resolves.toEqual({
      saved: true,
    });
    expect(calls.map((c) => `${c.method} ${new URL(c.url).pathname}`)).toEqual([
      "PUT /api/settings",
      "GET /api/me",
      "PUT /api/settings",
    ]);
    expect(calls[2]!.headers.get(CSRF_HEADER)).toBe("token-2");
    expect(await calls[2]!.text()).toBe(BODY);
  });

  test("a second refusal is not retried again", async () => {
    queryClient.setQueryData(keys.me(), ME);
    responses.push(problem(403, "csrf_rejected"), json(200, ME), problem(403, "csrf_rejected"));
    const error = (await unwrap(api.PUT("/api/settings", { body: SETTINGS })).catch(
      (e: unknown) => e,
    )) as ApiProblem;
    expect(error.code).toBe("csrf_rejected");
    expect(calls).toHaveLength(3);
  });
});

describe("expired session", () => {
  test("401 session_expired clears the cache and goes to sign-in with return_to", async () => {
    const handler = vi.fn();
    setSessionExpiredHandler(handler);
    window.history.pushState({}, "", "/settings?tab=planner");
    queryClient.setQueryData(keys.settings(), { cached: true });
    responses.push(problem(401, "session_expired"));
    await unwrap(api.GET("/api/settings")).catch(() => undefined);
    expect(handler).toHaveBeenCalledWith("/settings?tab=planner");
    expect(queryClient.getQueryData(keys.settings())).toBeUndefined();
    expect(signInPath("/settings?tab=planner")).toBe(
      "/sign-in?return_to=%2Fsettings%3Ftab%3Dplanner",
    );
  });
});

describe("query defaults", () => {
  test("no retry on 4xx, two retries on 5xx and network errors", () => {
    const retry = queryClient.getDefaultOptions().queries?.retry as (
      n: number,
      e: unknown,
    ) => boolean;
    const p = (status: number) => new ApiProblem({ status, code: "x", title: "x" });
    expect(retry(0, p(404))).toBe(false);
    expect(retry(0, p(500))).toBe(true);
    expect(retry(1, p(503))).toBe(true);
    expect(retry(2, p(503))).toBe(false);
    expect(retry(0, new TypeError("network"))).toBe(true);
    expect(queryClient.getDefaultOptions().queries?.staleTime).toBe(30_000);
  });
});
