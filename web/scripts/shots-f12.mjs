// Screenshots for the integrator's and owner's review (F1/F2 exit 14): every F1/F2 page with
// realistic state, light at 1280x800 (full page), plus dark for a subset.
//
//   node scripts/shots-f12.mjs <base-url> <out-dir>
//
// Run against the browser-test server (disposable database, dev sign-in):
//   uv run --project .. python -m castudy.testing.browser_server --dist dist-test --port 8773
//   node scripts/shots-f12.mjs http://127.0.0.1:8773 ../data/spikes/F1-F2/build-shots
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const [baseURL, outDir] = process.argv.slice(2);
if (!baseURL || !outDir) {
  console.error("usage: node scripts/shots-f12.mjs <base-url> <out-dir>");
  process.exit(2);
}
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch();
const context = await browser.newContext({ baseURL, viewport: { width: 1280, height: 800 } });
const request = context.request;
const ok = async (response) => {
  if (!response.ok())
    throw new Error(`${response.url()}: ${response.status()} ${await response.text()}`);
  return response.status() === 204 ? null : response.json();
};
const me = await ok(
  await request.post("/api/auth/dev-login", {
    data: { subject: "dev|shots-f12", display_name: "Shots" },
  }),
);
const headers = { "X-CSRF-Token": me.csrf_token };
const plusDays = (day, n) => {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};

// State: settings, an applied draft, a chapter marked today, a topic yesterday, one answered mock.
await ok(
  await request.put("/api/settings", {
    headers,
    data: {
      exam_date: plusDays(me.today, 60),
      papers: [1, 4],
      study_weekdays: [0, 1, 2, 3, 4, 5, 6],
      hours_per_week: "20",
      minutes_per_topic: 45,
      daily_pages: 4,
      revision_intervals: [3, 7, 21, 60],
      show_outdated: false,
    },
  }),
);
await ok(await request.post("/api/plan/draft", { headers, data: { apply: true } }));
const tree = await ok(await request.get("/api/concepts/tree?paper=1"));
const chapter = tree.nodes.find((n) => n.kind === "chapter");
const topic = tree.nodes.filter((n) => n.kind === "topic").at(-1);
await ok(
  await request.post("/api/study/marks", {
    headers,
    data: { concept_id: chapter.id, pass_no: 1, day: me.today, apply: true },
  }),
);
await ok(
  await request.post("/api/study/marks", {
    headers,
    data: { concept_id: topic.id, pass_no: 1, day: plusDays(me.today, -1), apply: true },
  }),
);
const docs = await ok(await request.get("/api/documents?mockable=true"));
const mtp = docs.items[0];
const mock = await ok(await request.post("/api/mocks", { headers, data: { document_id: mtp.id } }));
const answerable = mock.questions.filter(
  (q) => !mock.questions.some((c) => c.parent_item_id === q.item_id),
);
await ok(
  await request.post(`/api/mocks/${mock.id}/answers`, {
    headers,
    data: { item_id: answerable[0].item_id, grade: "partly" },
  }),
);
const finished = await ok(
  await request.post("/api/mocks", { headers, data: { document_id: mtp.id } }),
);
await ok(
  await request.post(`/api/mocks/${finished.id}/answers`, {
    headers,
    data: { item_id: answerable[0].item_id, grade: "got" },
  }),
);
await ok(await request.post(`/api/mocks/${finished.id}/finish`, { headers }));
const table = (await ok(await request.get("/api/items?q=statement%20cost"))).items[0];
const rtp = (await ok(await request.get("/api/documents?category=rtp&paper=1"))).items[0];
const month = me.today.slice(0, 7);

const PAGES = [
  ["today", "/", "Today", true],
  ["plan-calendar", `/plan/calendar?month=${month}`, "Plan", true],
  ["plan-weeks", `/plan/calendar?month=${month}&view=weeks`, "Plan", false],
  ["plan-topics", `/plan/topics?concept=${chapter.id}`, "Plan", true],
  ["plan-draft", "/plan/draft", "Plan", false],
  ["plan-day", `/plan/days/${plusDays(me.today, -1)}`, "Plan", false],
  ["library", "/library", "Library", true],
  ["library-concept", `/library/concepts/${chapter.id}`, null, false],
  ["library-documents", "/library/documents", null, false],
  ["reader", `/library/items/${table.id}`, null, true],
  ["source-page", `/library/documents/${rtp.id}/pages/1`, null, false],
  ["search", "/library/search?q=194J", null, false],
  ["attention", "/attention?tab=leftover", "Attention", true],
  ["attention-sources", "/attention/sources", null, false],
  ["practice", "/practice", "Practice", false],
  ["practice-session", `/practice/session?document=${rtp.id}&mode=any`, null, true],
  ["mocks", "/mocks", "Mocks", false],
  ["mock-run", `/mocks/${mock.id}`, null, true],
  ["mock-result", `/mocks/${finished.id}`, null, false],
];

const page = await context.newPage();
for (const theme of ["light", "dark"]) {
  await page.emulateMedia({ colorScheme: theme });
  for (const [name, path, heading, dark] of PAGES) {
    if (theme === "dark" && !dark) continue;
    await page.goto(path);
    if (heading) await page.getByRole("heading", { level: 1, name: heading }).waitFor();
    else await page.getByRole("heading", { level: 1 }).first().waitFor();
    if (name === "plan-draft") await page.getByRole("button", { name: /Preview draft/ }).click();
    await page.evaluate(`document.documentElement.dataset.theme = ${JSON.stringify(theme)}`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(outDir, `${name}-${theme}.png`), fullPage: true });
  }
}
await browser.close();
console.log(`shots in ${outDir}`);
