// Shared by lane B's specs: seed discovery through the API (ids are never hard-coded) and writes.
import { expect, type APIRequestContext } from "@playwright/test";

type Json = Record<string, unknown>;

export async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(path);
  expect(response.ok(), `${path}: ${await response.text()}`).toBeTruthy();
  return (await response.json()) as T;
}

export async function postJson<T>(
  request: APIRequestContext,
  path: string,
  csrf: string,
  data: Json = {},
): Promise<T> {
  const response = await request.post(path, { data, headers: { "X-CSRF-Token": csrf } });
  expect(response.ok(), `${path}: ${await response.text()}`).toBeTruthy();
  return (await response.json()) as T;
}

/** The seeded document with this title, e.g. "Mtp P1". */
export async function documentId(request: APIRequestContext, title: string): Promise<number> {
  const list = await getJson<{ items: { id: number; title: string }[] }>(
    request,
    "/api/documents?limit=200",
  );
  const found = list.items.find((d) => d.title === title);
  expect(found, `document ${title}`).toBeDefined();
  return found!.id;
}

/** The seeded concept with this path, e.g. "P1/M1/C1/U1/T2". */
export async function conceptId(
  request: APIRequestContext,
  paper: number,
  path: string,
): Promise<number> {
  const tree = await getJson<{ nodes: { id: number; path: string }[] }>(
    request,
    `/api/concepts/tree?paper=${paper}`,
  );
  const found = tree.nodes.find((n) => n.path === path);
  expect(found, `concept ${path}`).toBeDefined();
  return found!.id;
}

export async function remaining(request: APIRequestContext, query: string): Promise<number> {
  const next = await getJson<{ remaining: number }>(request, `/api/practice/next?${query}`);
  return next.remaining;
}
