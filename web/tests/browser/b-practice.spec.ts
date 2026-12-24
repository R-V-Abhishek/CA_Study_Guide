// Exit 3 (practise one MCQ and one descriptive item, open the source page, attempts +2) and the
// practice flow's edges: outdated items, weak areas, the chooser.
import { conceptId, documentId, getJson, postJson, remaining } from "./b-helpers";
import { expect, signIn, test, type SignedIn } from "./fixtures";

let me: SignedIn;
test.beforeEach(async ({ page }, info) => {
  me = await signIn(
    page.request,
    `dev|lane-b-practice-${info.title.replace(/\W+/g, "-")}-${info.project.name}`,
    "Lane B",
  );
});

test("practise an MCQ and a descriptive item, and open the source page", async ({ page }) => {
  // T2 holds one MCQ and one illustration (descriptive): exactly two unattempted items.
  const concept = await conceptId(page.request, 1, "P1/M1/C1/U1/T2");
  const scope = `concept=${concept}&mode=unattempted`;
  const before = await remaining(page.request, scope);
  expect(before).toBe(2);

  await page.goto(`/practice/session?${scope}`);
  await expect(page.getByRole("heading", { level: 1, name: "Practice" })).toBeVisible();
  await expect(page.getByText(`${before} not yet attempted in this set`)).toBeVisible();

  // The source page opens beside the question, and closes again.
  await page.getByRole("button", { name: "Show the source page" }).click();
  await expect(page.getByRole("img", { name: /^Source page 1 of / })).toBeVisible();
  await page.getByRole("button", { name: "Hide the source page" }).click();
  await expect(page.getByRole("img", { name: /^Source page/ })).toHaveCount(0);

  const seen = { mcq: false, descriptive: false };
  for (let i = 0; i < 2; i++) {
    const options = page.getByRole("group", { name: "Choose an answer" });
    await expect(page.getByRole("article")).toBeVisible();
    if (await options.isVisible()) {
      seen.mcq = true;
      await options.getByRole("button", { name: /^A\./ }).click(); // the key of the seeded MCQ
      await expect(page.getByRole("status").filter({ hasText: "Correct." })).toBeVisible();
      await expect(
        options.getByRole("button", { name: /^A\..*your answer, correct$/ }),
      ).toBeVisible();
    } else {
      seen.descriptive = true;
      await expect(page.getByRole("group", { name: "How did you do?" })).toHaveCount(0);
      await page.getByRole("button", { name: "Show answer" }).click();
      await expect(page.getByText("FIFO cost is 100.")).toBeVisible();
      await page
        .getByRole("group", { name: "How did you do?" })
        .getByRole("button", { name: "Got it" })
        .click();
      await expect(page.getByRole("status").filter({ hasText: "Recorded: Got it." })).toBeVisible();
    }
    await page.getByRole("button", { name: "Next question" }).click();
  }
  expect(seen).toEqual({ mcq: true, descriptive: true });
  await expect(page.getByText("You have attempted everything here")).toBeVisible();
  expect(await remaining(page.request, scope)).toBe(before - 2);
});

test("a wrong MCQ answer shows the key and counts as an attempt", async ({ page }) => {
  const doc = await documentId(page.request, "Rtp P1");
  const scope = `document=${doc}&mode=unattempted`;
  const before = await remaining(page.request, scope);
  await page.goto(`/practice/session?${scope}`);
  const options = page.getByRole("group", { name: "Choose an answer" });
  await expect(options).toBeVisible(); // Q1 is the first MCQ, key B
  await options.getByRole("button", { name: /^A\./ }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Incorrect. The answer is B." }),
  ).toBeVisible();
  await expect(options.getByRole("button", { name: /^B\./ })).toBeDisabled();
  // Both the chosen option and the key stay marked, and the key is stated once.
  await expect(options.getByRole("button", { name: /^A\..*your answer$/ })).toBeVisible();
  await expect(options.getByRole("button", { name: /^B\..*correct$/ })).toBeVisible();
  await expect(page.getByText(/^Correct option:/)).toHaveCount(0);
  expect(await remaining(page.request, scope)).toBe(before - 1);
});

test("outdated items follow the setting and the toggle", async ({ page }) => {
  const doc = await documentId(page.request, "Rtp P4");
  await page.goto(`/practice/session?document=${doc}&mode=unattempted`);
  await expect(page.getByText("Rates of TDS on contract payments")).toBeVisible();
  const toggle = page.getByRole("checkbox", { name: "Include outdated questions" });
  await expect(toggle).not.toBeChecked();
  await toggle.check();
  await expect(page.getByText("Discuss TDS on fees for professional services")).toBeVisible();
  await expect(page.getByText("may be outdated", { exact: true })).toBeVisible();
});

test("an empty session says so and offers a way on", async ({ page }) => {
  const concept = await conceptId(page.request, 1, "P1/M1/C2/T2");
  await page.goto(`/practice/session?concept=${concept}&mode=weak`);
  await expect(page.getByText("No weak questions here")).toBeVisible();
  await expect(page.getByRole("link", { name: "Practise any question here" })).toBeVisible();
});

test("weak areas link into weak-mode practice", async ({ page }) => {
  const doc = await documentId(page.request, "Mtp P1");
  const next = await getJson<{ item: { id: number } | null }>(
    page.request,
    `/api/practice/next?document=${doc}&kind=question`,
  );
  expect(next.item).not.toBeNull();
  await postJson(page.request, "/api/attempts", me.csrf_token, {
    item_id: next.item!.id,
    grade: "missed",
  });
  await page.goto("/practice");
  const link = page.getByRole("link", { name: /^Practise weak questions in / });
  await expect(link.first()).toBeVisible();
  await link.first().click();
  await expect(page).toHaveURL(/\/practice\/session\?concept=\d+&mode=weak$/);
  await expect(page.getByRole("button", { name: "Show answer" })).toBeVisible();
});

test("the chooser offers topics and documents", async ({ page }) => {
  await page.goto("/practice");
  await expect(page.getByRole("heading", { level: 1, name: "Practice" })).toBeVisible();
  await page.getByRole("link", { name: "Choose a chapter" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Choose questions" })).toBeVisible();
  const practise = page.getByRole("link", { name: /^Practise Rtp P1$/ });
  await expect(practise).toBeVisible();
  await expect(practise).toHaveAttribute(
    "href",
    /\/practice\/session\?document=\d+&mode=unattempted$/,
  );
  await page.getByLabel("Which questions").selectOption("weak");
  await expect(practise).toHaveAttribute("href", /mode=weak$/);
  const tree = page.getByRole("list", { name: "Paper 1 chapters" });
  await expect(tree).toBeVisible();
  const rows = tree.getByRole("link", { name: "Practise", exact: true });
  expect(await rows.count()).toBeGreaterThan(0);
  await expect(page.getByRole("link", { name: "Practise all of Paper 1" })).toHaveAttribute(
    "href",
    /concept=\d+&mode=weak$/,
  );
  await page.getByLabel("Paper", { exact: true }).selectOption("4");
  await expect(page.getByRole("list", { name: "Paper 4 chapters" })).toBeVisible();
  await expect(page.getByRole("link", { name: /^Practise Rtp P4$/ })).toBeVisible();
});

test("a practice question can be answered by keyboard alone", async ({ page, browserName }) => {
  const doc = await documentId(page.request, "Rtp P1");
  await page.goto(`/practice/session?document=${doc}&mode=unattempted`);
  const options = page.getByRole("group", { name: "Choose an answer" });
  await expect(options).toBeVisible();
  await page.getByRole("link", { name: "Skip to content" }).focus();
  await page.keyboard.press("Enter");
  const target = options.getByRole("button", { name: /^B\./ });
  let steps = 0;
  while (!(await target.evaluate((el) => el === document.activeElement))) {
    await page.keyboard.press("Tab"); // buttons, unlike links, are reached by Tab in WebKit too
    expect(++steps, `B should be reachable by Tab in ${browserName}`).toBeLessThan(60);
  }
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Correct." })).toBeVisible();
  const nextButton = page.getByRole("button", { name: "Next question" });
  while (!(await nextButton.evaluate((el) => el === document.activeElement))) {
    await page.keyboard.press("Tab");
    expect(++steps).toBeLessThan(80);
  }
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: /^MCQ 2/ })).toBeVisible();
});
