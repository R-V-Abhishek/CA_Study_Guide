// Exit 10 for lane B's pages: axe (light and dark), one margin column, no sideways scroll at
// 375 px. Exits 3 and 4 (keyboard practice flow) are in b-practice and b-mocks.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { conceptId, documentId, postJson } from "./b-helpers";
import { expect, expectOneMarginColumn, signIn, test, type SignedIn } from "./fixtures";

type Target = {
  name: string;
  path: string;
  heading: RegExp | string;
  ready: (page: Page) => Promise<void>;
  margin: number;
};

let me: SignedIn;
let targets: Target[];

test.beforeEach(async ({ page }, info) => {
  me = await signIn(
    page.request,
    `dev|lane-b-a11y-${info.title.replace(/\W+/g, "-")}-${info.project.name}`,
    "Lane B",
  );
  const concept = await conceptId(page.request, 1, "P1/M1/C1/U1/T2");
  const mtp = await documentId(page.request, "Mtp P1");
  const open = await postJson<{ id: number }>(page.request, "/api/mocks", me.csrf_token, {
    document_id: mtp,
  });
  const done = await postJson<{ id: number }>(page.request, "/api/mocks", me.csrf_token, {
    document_id: mtp,
  });
  await postJson(page.request, `/api/mocks/${done.id}/finish`, me.csrf_token);
  targets = [
    {
      name: "Practice",
      path: "/practice",
      heading: "Practice",
      ready: async (p) => {
        await expect(p.getByRole("region", { name: "Next questions" })).toBeVisible();
        await expect(p.getByRole("button", { name: "Start mock, Mtp P1" })).toBeVisible();
      },
      margin: 0,
    },
    {
      name: "Choose questions",
      path: "/practice/choose",
      heading: "Choose questions",
      ready: async (p) => {
        await expect(p.getByRole("link", { name: "Practise Rtp P1" })).toBeVisible();
        await expect(p.getByRole("list", { name: "Paper 1 chapters" })).toBeVisible();
      },
      margin: 3,
    },
    {
      name: "Practice session",
      path: `/practice/session?concept=${concept}&mode=unattempted`,
      heading: "Practice",
      ready: async (p) => {
        await expect(p.getByRole("article")).toBeVisible();
        await p.getByRole("button", { name: "Show the source page" }).click();
        await expect(p.getByRole("img", { name: /^Source page/ })).toBeVisible();
      },
      margin: 0,
    },
    {
      name: "Timed papers",
      path: "/mocks",
      heading: "Timed papers",
      ready: async (p) => {
        await expect(p.getByRole("link", { name: "Resume Mtp P1" })).toBeVisible();
        await expect(p.getByRole("button", { name: "Start mock, Mtp P1" })).toBeVisible();
      },
      margin: 0,
    },
    {
      name: "Running mock",
      path: `/mocks/${open.id}`,
      heading: "Mtp P1",
      ready: async (p) => {
        await expect(p.getByRole("timer", { name: "Time left" })).toBeVisible();
        await expect(p.getByRole("article")).toBeVisible();
      },
      margin: 4,
    },
    {
      name: "Mock result",
      path: `/mocks/${done.id}`,
      heading: /^Result: /,
      ready: async (p) => {
        await expect(p.getByRole("table", { name: "Marks per question" })).toBeVisible();
      },
      margin: 1,
    },
  ];
});

for (const theme of ["light", "dark"] as const) {
  test(`axe finds no serious problems on lane B pages in ${theme}`, async ({ page }) => {
    for (const target of targets) {
      await page.goto(target.path);
      await expect(page.getByRole("heading", { level: 1, name: target.heading })).toBeVisible();
      await target.ready(page);
      await page.emulateMedia({ colorScheme: theme });
      await page.evaluate((value) => {
        document.documentElement.dataset.theme = value;
      }, theme);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
      expect(serious, `${target.name}: ${JSON.stringify(serious, null, 2)}`).toEqual([]);
    }
  });
}

test("lane B pages keep one margin column and do not scroll sideways at 375 px", async ({
  page,
}) => {
  for (const target of targets) {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(target.path);
    await expect(page.getByRole("heading", { level: 1, name: target.heading })).toBeVisible();
    await target.ready(page);
    await expectOneMarginColumn(page, target.margin);

    await page.setViewportSize({ width: 375, height: 800 });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `${target.name} at 375 px`).toBeLessThanOrEqual(0);
  }
});
