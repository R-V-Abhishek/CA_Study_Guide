// D1 lane D: a running mock shows no source page (it may be from the Suggested Answers) and
// fetches none; the result page leads to each question beside its page.
import { documentId, postJson } from "./b-helpers";
import { expect, expectOneMarginColumn, signIn, test } from "./fixtures";

test("a running mock hides and never fetches source pages; the result shows them", async ({
  page,
}, info) => {
  const me = await signIn(page.request, `dev|lane-d-mocks-${info.project.name}`, "Lane D");
  const doc = await documentId(page.request, "Mtp P1");
  const mock = await postJson<{ id: number }>(page.request, "/api/mocks", me.csrf_token, {
    document_id: doc,
  });
  const pageRequests: string[] = [];
  page.on("request", (request) => {
    if (/\/api\/documents\/\d+\/pages\//.test(request.url())) pageRequests.push(request.url());
  });

  await page.goto(`/mocks/${mock.id}`);
  const questions = page.getByRole("navigation", { name: "Questions" });
  await expect(questions).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: /^Question / })).toBeVisible();
  await expectOneMarginColumn(page, 3);

  // The marks notes fit one line, and are still read in full.
  const lines = await page
    .locator("nav[aria-label=Questions] .margin-cell")
    .evaluateAll((cells) =>
      cells.map(
        (c) => c.getBoundingClientRect().height / parseFloat(getComputedStyle(c).lineHeight),
      ),
    );
  expect(Math.max(...lines)).toBeLessThan(1.5);
  await expect(questions.getByText("marks", { exact: false }).first()).toBeAttached();

  // Choosing a question from the list moves focus to its heading.
  await questions.getByRole("button", { name: "Q3", exact: true }).click();
  const heading = page.getByRole("heading", { level: 2, name: /^Question 3/ });
  await expect(heading).toBeFocused();
  await expect(heading).toBeInViewport();
  await questions.getByRole("button", { name: "Q1", exact: true }).click();
  await expect(page.getByRole("heading", { level: 2, name: /^Question 1/ })).toBeFocused();

  await page.getByRole("button", { name: "Show answer" }).click();
  await expect(page.getByRole("img", { name: /^Source page/ })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Source page" })).toHaveCount(0);
  await page.waitForTimeout(500);
  expect(pageRequests).toEqual([]);

  if (info.project.name === "chromium" && process.env.D1_SHOTS)
    await page.screenshot({ path: `${process.env.D1_SHOTS}/running.png`, fullPage: true });
  await page.getByRole("button", { name: "Finish mock" }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Finish mock" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Result: / })).toBeVisible();
  await expect(page.getByRole("img", { name: /^Source page/ })).toHaveCount(0);

  // The same labels as the running list, each leading to the question beside its page.
  const table = page.getByRole("table", { name: "Marks per question" });
  for (const label of ["Q1", "Q3"]) {
    await expect(table.getByRole("link", { name: label, exact: true })).toBeVisible();
  }
  await expectOneMarginColumn(page);
  if (info.project.name === "chromium" && process.env.D1_SHOTS)
    await page.screenshot({ path: `${process.env.D1_SHOTS}/result.png`, fullPage: true });
  await table.getByRole("link", { name: "Q1", exact: true }).click();
  await expect(page.getByRole("img", { name: /^Source page/ })).toBeVisible();
  expect(pageRequests.length).toBeGreaterThan(0);
});
