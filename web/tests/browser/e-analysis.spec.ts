// A1 lane E: the exam analysis in the browser.
//
// Two groups:
//  - "degrades": runs on any backend. Before lanes A-C are merged the endpoints answer 501 and the
//    views must say so quietly; after, they must render or say "not analysed yet".
//  - "@a1-backend" (exit 7): needs the analysed seed listed below, so it only runs when
//    A1_BACKEND=1. The integrator runs it after the merge with:
//      A1_BACKEND=1 pnpm test:browser --grep @a1-backend
//
// Seed the browser server needs for "@a1-backend" (castudy/testing/browser_seed.py, then
// `analyse` the seed so `generated_at` is set); ids are discovered through the API, never fixed:
//  1. Paper 2: at least two exam attempts (suggested-answer documents, `attempt` set) with
//     `exam_slot` rows Q1 and Q2 (Q1 compulsory), each with an `exam_mark` attributing marks to a
//     chapter, and `item_id` pointing at a published top-level item with blocks on a page.
//  2. A second chapter in paper 2 so the heatmap has two rows (one asked once, one twice).
//  3. One `examiner_comment` (paper 2) with `item_id` = a slot's item, `number` "Q1", `text` and
//     `topic_phrase` set, `page_start` on the exam document.
//  4. One MTP item (document category mtp, paper 2, reachable by `practice?document=`) with an
//     `item_link` kind asked_in_exam whose other item is that exam item (score >= 0.3).
//  5. An `ingest_run` row for the analysis, so `generated_at` is not null on every response.
//  6. Marks at risk: any paper-2 chapter with `exam_mark` rows gives expected marks > 0; the signed
//     in subject needs no attempts (mastery 0).
import { getJson } from "./b-helpers";
import { expect, expectOneMarginColumn, signIn, test, type SignedIn } from "./fixtures";
import type { Page } from "@playwright/test";

const needsBackend = process.env.A1_BACKEND !== "1";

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

async function firstExamItem(page: Page): Promise<{ id: number }> {
  const slots = await getJson<{ rows: { cells: { item_id: number }[] }[] }>(
    page.request,
    "/api/analysis/papers/2/slots",
  );
  return { id: slots.rows[0]!.cells[0]!.item_id };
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

test.describe("exit 7 on real data @a1-backend", () => {
  test.skip(needsBackend, "needs the analysed A1 seed (A1_BACKEND=1)");

  test.beforeEach(async ({ page }, info) => {
    await signIn(page.request, `dev|a1-exit7-${info.project.name}`, "A1 exit 7");
  });

  test("P2 slot grid: click a cell through to its source page", async ({ page }) => {
    await page.goto("/analysis/2");
    const grid = page.getByRole("table", { name: /question number by attempt/ });
    await expect(grid).toBeVisible();
    await expect(page.getByText(/n = \d+ attempts?\. Mark rule v\d+, built/)).toBeVisible();
    await expect(grid.getByText("Q1", { exact: true })).toBeVisible();
    await expect(grid.getByText("compulsory")).toBeVisible();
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

  test("an examiner's comment beside a practice question", async ({ page }) => {
    const exam = await firstExamItem(page);
    const item = await getJson<{ document: { id: number } }>(page.request, `/api/items/${exam.id}`);
    await page.goto(`/practice/session?document=${item.document.id}&mode=any`);
    await walkTo(page, exam.id);
    await expect(page.getByRole("heading", { level: 2, name: "Examiner's comments" })).toHaveCount(
      0,
    );
    const options = page.getByRole("group", { name: "Choose an answer" });
    if (await options.isVisible()) await options.getByRole("button").first().click();
    else await page.getByRole("button", { name: "Show answer" }).click();
    const panel = page.getByRole("region", { name: "Examiner's comments" });
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("link", { name: /^Source page \d+$/ })).toBeVisible();
  });

  test("'Asked in exam' on an MTP question, with the comment shown through it", async ({
    page,
  }) => {
    const documents = await getJson<{
      items: { id: number; category: string; paper: number | null }[];
    }>(page.request, "/api/documents?limit=200");
    const mtp = documents.items.find((d) => d.category === "mtp" && d.paper === 2);
    expect(mtp, "an MTP document for paper 2").toBeDefined();
    const items = await getJson<{ items: { id: number }[] }>(
      page.request,
      `/api/items?document=${mtp!.id}&limit=200`,
    );
    let asked: number | null = null;
    for (const it of items.items) {
      const links = await getJson<{ links: { kind: string }[] }>(
        page.request,
        `/api/items/${it.id}/exam-links`,
      );
      if (links.links.some((l) => l.kind === "asked_in_exam")) {
        asked = it.id;
        break;
      }
    }
    expect(asked, "an MTP item asked in an exam").not.toBeNull();
    await page.goto(`/library/items/${asked}`);
    await expect(page.getByText(/^Asked in exam: /)).toBeVisible();
    await expect(page.getByRole("region", { name: "Examiner's comments" })).toBeVisible();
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
