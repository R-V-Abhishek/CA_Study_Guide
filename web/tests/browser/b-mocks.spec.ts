// Exit 4: a timed mock (short limit), answers kept across a reload, finishing after the deadline,
// and a result that matches the server's MockResult. Plus history, resume and unmockable papers.
import { documentId, getJson, postJson } from "./b-helpers";
import { expect, signIn, test, type SignedIn } from "./fixtures";

type MockResult = {
  mock: { id: number; score: string | null; max_marks: string | null };
  results: {
    item_id: number;
    number: string;
    marks: string | null;
    awarded: string;
    counted: boolean;
  }[];
};

let me: SignedIn;
test.beforeEach(async ({ page }, info) => {
  me = await signIn(
    page.request,
    `dev|lane-b-mocks-${info.title.replace(/\W+/g, "-")}-${info.project.name}`,
    "Lane B",
  );
});

const figure = (value: string) => String(Number(value));

test("a timed mock: answer, reload, run out of time, finish, and read the result", async ({
  page,
}) => {
  test.setTimeout(60_000);
  await page.goto("/mocks");
  await expect(page.getByRole("heading", { level: 1, name: "Timed papers" })).toBeVisible();
  await page.getByRole("button", { name: "Start mock, Mtp P1" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Time limit (minutes)").fill("0.25"); // 15 seconds
  await dialog.getByRole("button", { name: "Start mock" }).click();
  await expect(page).toHaveURL(/\/mocks\/\d+$/);
  const mockId = Number(new URL(page.url()).pathname.split("/").pop());
  await expect(page.getByRole("timer", { name: "Time left" })).toBeVisible();
  await expect(page.getByText("Answer any 1 of Q2, Q3").first()).toBeVisible();

  const questions = page.getByRole("navigation", { name: "Questions" });
  // Q2 has parts: it is not answerable and says so.
  await questions.getByRole("button", { name: "Q2", exact: true }).click();
  await expect(page.getByText("This question has parts. Answer each part.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Show answer" })).toHaveCount(0);

  const grade = async (question: string, label: string, answer: string) => {
    await questions.getByRole("button", { name: question, exact: true }).click();
    await page.getByRole("button", { name: "Show answer" }).click();
    await expect(page.getByText(answer)).toBeVisible();
    await page
      .getByRole("group", { name: "How did you do?" })
      .getByRole("button", { name: label })
      .click();
    await expect(page.getByRole("status").filter({ hasText: "Answer saved." })).toBeVisible();
  };
  await grade("Q1", "Got it", "Lower of cost and NRV.");
  await grade("Q3", "Partly", "Over the useful life.");

  await page.reload();
  const rowOf = (name: string) =>
    questions.getByRole("button", { name, exact: true }).locator("xpath=..");
  await expect(rowOf("Q1")).toContainText("answered");
  await expect(rowOf("Q3")).toContainText("answered");
  await expect(rowOf("(a)")).toContainText("not answered");
  await questions.getByRole("button", { name: "Q3", exact: true }).click();
  await expect(page.getByRole("button", { name: "Partly" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  // Time runs out: answering is locked and the server refuses.
  await expect(page.getByRole("alert").filter({ hasText: "Time is up" })).toBeVisible({
    timeout: 25_000,
  });
  await expect(page.getByRole("button", { name: "Got it" })).toBeDisabled();
  const late = await page.request.post(`/api/mocks/${mockId}/answers`, {
    data: { item_id: 0, grade: "got" },
    headers: { "X-CSRF-Token": me.csrf_token },
  });
  expect(late.status()).toBe(409);
  expect(((await late.json()) as { code: string }).code).toBe("mock_expired");

  await page.getByRole("button", { name: "Finish mock" }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Finish mock" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Result: / })).toBeVisible();

  // The server's own MockResult (finishing again is idempotent).
  const server = await postJson<MockResult>(
    page.request,
    `/api/mocks/${mockId}/finish`,
    me.csrf_token,
  );
  expect(server.results.length).toBeGreaterThan(0);
  expect(Number(server.mock.score)).toBe(15); // Q1 10 + Q3 half of 10; Q3 is the counted choice
  await expect(
    page.getByText(`${figure(server.mock.score!)} / ${figure(server.mock.max_marks!)}`),
  ).toBeVisible();
  const table = page.getByRole("table", { name: "Marks per question" });
  await expect(table.getByRole("row")).toHaveCount(server.results.length + 1);
  for (const result of server.results) {
    const row = table.getByRole("row").filter({
      has: page.getByRole("cell", {
        name: result.counted ? "Counted" : "Not counted",
        exact: true,
      }),
    });
    expect(await row.count()).toBeGreaterThan(0);
  }
  const rendered = await table
    .getByRole("row")
    .evaluateAll((rows) =>
      rows.slice(1).map((r) => [...r.querySelectorAll("td")].map((c) => c.textContent)),
    );
  expect(rendered).toEqual(
    server.results.map((r) => [
      expect.any(String),
      r.marks === null ? "" : figure(r.marks),
      figure(r.awarded),
      r.counted ? "Counted" : "Not counted",
    ]),
  );
  expect(server.results.some((r) => Number(r.awarded) > 0)).toBe(true);

  // Reopened later, the finished mock shows its result again, and the history lists it.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: /^Result: / })).toBeVisible();
  await page.goto("/mocks");
  await expect(page.getByText("15 / 20", { exact: true })).toBeVisible();
});

test("the client says so when the server refuses an answer as expired", async ({ page }) => {
  const doc = await documentId(page.request, "Mtp P1");
  const mock = await postJson<{ id: number }>(page.request, "/api/mocks", me.csrf_token, {
    document_id: doc,
  });
  await page.route("**/api/mocks/*/answers", (route) =>
    route.fulfill({
      status: 409,
      contentType: "application/json",
      body: JSON.stringify({
        status: 409,
        code: "mock_expired",
        title: "Conflict",
        detail: "the time limit of this mock has passed",
      }),
    }),
  );
  await page.goto(`/mocks/${mock.id}`);
  await page.getByRole("button", { name: "Show answer" }).click();
  await page.getByRole("button", { name: "Got it" }).click();
  await expect(
    page.getByText("The time limit has passed, so this answer was not saved."),
  ).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "Time is up" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Finish mock" }).first()).toBeVisible();
});

test("an open mock is resumed from the list, and papers that cannot be mocks link to practice", async ({
  page,
}) => {
  const doc = await documentId(page.request, "Mtp P1");
  const mock = await postJson<{ id: number }>(page.request, "/api/mocks", me.csrf_token, {
    document_id: doc,
  });
  await page.goto("/mocks");
  const resume = page.getByRole("link", { name: "Resume Mtp P1" });
  await expect(resume).toBeVisible();
  await resume.click();
  await expect(page).toHaveURL(new RegExp(`/mocks/${mock.id}$`));
  await expect(page.getByRole("timer", { name: "Time left" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Questions" })).toBeVisible();

  await page.goto("/mocks");
  await page.getByRole("button", { name: "Papers without a timed version" }).click();
  await expect(page.getByRole("heading", { name: "Papers without a timed version" })).toBeVisible();
  const practise = page.getByRole("link", { name: "Practise Rtp P1" });
  await expect(practise).toBeVisible();
  await expect(practise).toHaveAttribute("href", /\/practice\/session\?document=\d+/);
  await expect(page.getByText("do not add up to the paper's total marks")).toBeVisible();
  const listed = await getJson<{ items: { id: number }[] }>(
    page.request,
    "/api/documents?mockable=true&limit=200",
  );
  expect(listed.items.length).toBeGreaterThan(0);
  await expect(page.getByRole("button", { name: /^Start mock, / })).toHaveCount(
    listed.items.length,
  );
});

test("the start dialog rejects a bad time limit", async ({ page }) => {
  await page.goto("/mocks");
  await page.getByRole("button", { name: "Start mock, Mtp P1" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Time limit (minutes)").fill("-3");
  await dialog.getByRole("button", { name: "Start mock" }).click();
  await expect(dialog.getByText("Enter a number of minutes above zero")).toBeVisible();
  await expect(page).toHaveURL(/\/mocks$/);
});
