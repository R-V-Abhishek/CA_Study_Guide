// A1 lane E: the exam analysis in the browser.
//
// "degrades" checks the shell and the states; "exit 7" runs against the analysed paper-2 seed
// (castudy/testing/analysis_seed.py: two exam attempts, a comment file, an MTP that reproduces
// one exam question, built with the real `analyse` code). Ids are found through the API.
import { getJson } from "./b-helpers";
import { expect, expectOneMarginColumn, signIn, test, type SignedIn } from "./fixtures";
import type { Page } from "@playwright/test";

test.describe("degrades", () => {
  let me: SignedIn;
  test.beforeEach(async ({ page }, info) => {
    me = await signIn(page.request, `dev|a1-web-${info.project.name}`, "A1 web");
  });

  test("the analysis page shows a state, never a crash", async ({ page }) => {
    await page.goto("/analysis/2");
    await expect(page.getByRole("heading", { level: 1, name: "Analysis" })).toBeVisible();
    await expect(page.getByText(/History, not a forecast\./).first()).toBeVisible();
    await expect(
      page
        .getByRole("table", { name: /question number by attempt/ })
        .or(page.getByText("This analysis is not built yet."))
        .or(page.getByText("Not analysed yet.")),
    ).toBeVisible();
    await expect(page.getByRole("tab", { name: "Slot map", selected: true })).toBeVisible();
  });

  test("the rail has an Analysis entry and the paper links work", async ({ page }) => {
    await page.goto("/");
    await page
      .getByRole("navigation", { name: "Main" })
      .getByRole("link", { name: "Analysis" })
      .click();
    await expect(page).toHaveURL(/\/analysis$/);
    await page
      .getByRole("navigation", { name: "Papers" })
      .getByRole("link", { name: "Paper 3" })
      .click();
    await expect(page).toHaveURL(/\/analysis\/3$/);
    await page.getByRole("tab", { name: "ABC" }).click();
    await expect(page).toHaveURL(/view=abc/);
  });

  test("Today keeps working with the Highest value next card", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 2, name: "Highest value next" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Today" })).toBeVisible();
    expect(me.today).toBeTruthy();
  });
});

/** The paper-2 MTP document and its item that was asked in an exam. */
async function askedMtpItem(page: Page): Promise<{ document: number; item: number }> {
  const documents = await getJson<{
    items: { id: number; category: string; paper: number | null }[];
  }>(page.request, "/api/documents?limit=200");
  const mtp = documents.items.find((d) => d.category === "mtp" && d.paper === 2);
  expect(mtp, "an MTP document for paper 2").toBeDefined();
  const items = await getJson<{ items: { id: number }[] }>(
    page.request,
    `/api/items?document=${mtp!.id}&limit=200`,
  );
  for (const it of items.items) {
    const links = await getJson<{ links: { kind: string }[] }>(
      page.request,
      `/api/items/${it.id}/exam-links`,
    );
    if (links.links.some((l) => l.kind === "asked_in_exam")) {
      return { document: mtp!.id, item: it.id };
    }
  }
  throw new Error("no MTP item is asked in an exam");
}

/** Practise through a document's questions until the one with this id shows. */
async function walkTo(page: Page, itemId: number, limit = 40): Promise<void> {
  for (let i = 0; i < limit; i++) {
    const link = page.getByRole("link", { name: "Read this question in the library" });
    await expect(link).toBeVisible();
    if ((await link.getAttribute("href"))?.endsWith(`/${itemId}`)) return;
    const options = page.getByRole("group", { name: "Choose an answer" });
    if (await options.isVisible()) {
      await options.getByRole("button").first().click();
    } else {
      await page.getByRole("button", { name: "Show answer" }).click();
      await page
        .getByRole("group", { name: "How did you do?" })
        .getByRole("button", { name: "Got it" })
        .click();
    }
    await page.getByRole("button", { name: "Next question" }).click();
  }
  throw new Error(`item ${itemId} never came up in ${limit} questions`);
}

test.describe("exit 7 on real data", () => {
  test.beforeEach(async ({ page }, info) => {
    await signIn(page.request, `dev|a1-exit7-${info.project.name}`, "A1 exit 7");
  });

  test("P2 slot grid: click a cell through to its source page", async ({ page }) => {
    await page.goto("/analysis/2");
    const grid = page.getByRole("table", { name: /question number by attempt/ });
    await expect(grid).toBeVisible();
    await expect(page.getByText(/n = \d+ attempts?\. Mark rule v\d+, built/)).toBeVisible();
    await expect(grid.getByText("Q1", { exact: true })).toBeVisible();
    await expect(grid.getByText("compulsory", { exact: true }).first()).toBeVisible();
    await expectOneMarginColumn(page);

    await grid
      .getByRole("link", { name: /^Open Q1,/ })
      .first()
      .click();
    await expect(page).toHaveURL(/\/library\/items\/\d+$/);
    await page.goBack();

    await page
      .getByRole("table", { name: /question number by attempt/ })
      .getByRole("link", { name: /^Source page of Q1,/ })
      .first()
      .click();
    await expect(page).toHaveURL(/\/library\/documents\/\d+\/pages\/\d+$/);
    await expect(page.getByRole("main")).toBeVisible();
  });

  test("P2 heatmap, ABC and the P6 note", async ({ page }) => {
    await page.goto("/analysis/2?view=heatmap");
    await expect(
      page.getByRole("table", { name: /marks per chapter in each attempt/ }),
    ).toBeVisible();
    await page.getByRole("tab", { name: "ABC" }).click();
    await expect(page.getByText(/cumulative mean marks/)).toBeVisible();
    await page.goto("/analysis/6?view=heatmap");
    await expect(page.getByText("Paper 6 has no chapter view.")).toBeVisible();
  });

  test("an examiner's comment beside a practice question, after the answer", async ({ page }) => {
    const { document, item } = await askedMtpItem(page);
    await page.goto(`/practice/session?document=${document}&mode=any`);
    await walkTo(page, item);
    await expect(page.getByText(/^Asked in exam: /)).toBeVisible();
    await expect(page.getByRole("region", { name: "Examiner's comments" })).toHaveCount(0);
    const options = page.getByRole("group", { name: "Choose an answer" });
    if (await options.isVisible()) await options.getByRole("button").first().click();
    else await page.getByRole("button", { name: "Show answer" }).click();
    const panel = page.getByRole("region", { name: "Examiner's comments" });
    await expect(panel).toBeVisible();
    await expect(panel.getByText(/ignored the scoping/)).toBeVisible();
    await expect(panel.getByRole("link", { name: /^Source page \d+$/ })).toBeVisible();
  });

  test("'Asked in exam' on an MTP question, with the comment shown through it", async ({
    page,
  }) => {
    const { item } = await askedMtpItem(page);
    await page.goto(`/library/items/${item}`);
    await expect(page.getByText(/^Asked in exam: /)).toBeVisible();
    await expect(page.getByRole("region", { name: "Examiner's comments" })).toBeVisible();
    await expect(page.getByText(/Shown through the exam question/)).toBeVisible();
    await page.getByRole("link", { name: "Open that question" }).first().click();
    await expect(page).toHaveURL(/\/library\/items\/\d+$/);
  });

  test("marks at risk: on Today and in full", async ({ page }) => {
    await page.goto("/");
    const card = page.getByRole("region", { name: "Highest value next" });
    await expect(card).toBeVisible();
    await expect(card.getByText(/expected marks, covered \d+%/).first()).toBeVisible();
    await card.getByRole("link", { name: "See the full list" }).click();
    await expect(page).toHaveURL(/\/analysis$/);
    await expect(page.getByRole("table", { name: "Chapters by marks at risk" })).toBeVisible();
    await expect(page.getByText(/History, not a forecast\./).first()).toBeVisible();
  });
});
