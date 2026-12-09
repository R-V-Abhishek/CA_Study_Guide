/** Helpers for lane C's specs (F2): sign in with a settings profile, read the API, find concepts. */
import type { APIRequestContext, Page } from "@playwright/test";
import { addDays } from "../../src/pages/plan/dates";
import { expect, signIn, type SignedIn } from "./fixtures";

export type Overrides = {
  exam_date?: string | null;
  papers?: number[];
  daily_pages?: number | null;
};

/** Save settings for the signed-in subject: the defaults plus `overrides`. fixtures' `setSettings`
 *  types the overrides as the defaults' own `null`s, so it can't set an exam date or daily pages. */
export async function putSettings(
  request: APIRequestContext,
  csrfToken: string,
  overrides: Overrides,
): Promise<void> {
  const response = await request.put("/api/settings", {
    data: {
      exam_date: null,
      papers: [1, 2, 3, 4, 5, 6],
      study_weekdays: [0, 1, 2, 3, 4, 5, 6],
      hours_per_week: "20",
      minutes_per_topic: 45,
      daily_pages: null,
      revision_intervals: [3, 7, 21, 60],
      show_outdated: false,
      ...overrides,
    },
    headers: { "X-CSRF-Token": csrfToken },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

export type Account = SignedIn & { examDate: string };

/** A fresh account (unique per spec and browser) with an exam date 60 days out and paper 1. */
export async function startAccount(
  page: Page,
  spec: string,
  projectName: string,
  overrides: Overrides = {},
): Promise<Account> {
  const me = await signIn(page.request, `dev|lane-c-${spec}-${projectName}`, `Lane C ${spec}`);
  const examDate = addDays(me.today, 60);
  await putSettings(page.request, me.csrf_token, {
    exam_date: examDate,
    papers: [1],
    daily_pages: 3,
    ...overrides,
  });
  return { ...me, examDate };
}

export async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(path);
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()) as T;
}

type Node = { id: number; title: string; kind: string; parent_id: number | null };

/** A node of a paper's concept tree by a part of its title (the seed's titles are unique). */
export async function conceptByTitle(
  request: APIRequestContext,
  paper: number,
  part: string,
): Promise<Node> {
  const tree = await getJson<{ nodes: Node[] }>(request, `/api/concepts/tree?paper=${paper}`);
  const found = tree.nodes.filter((node) => node.title.includes(part));
  expect(found, `concept "${part}"`).toHaveLength(1);
  return found[0]!;
}

export function pagesLabel(n: number): string {
  return `${n} ${n === 1 ? "page" : "pages"}`;
}
