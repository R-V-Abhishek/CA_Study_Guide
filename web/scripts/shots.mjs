// Screenshots for the owner's review (F0 exit 8): sign-in, Today and Settings (plus one with a
// field error) and the /design gallery (full page) in light and dark at 1280x800, and Settings
// and the gallery at 375 px.
//
//   node scripts/shots.mjs <base-url> <out-dir>
//
// Run against the browser-test server (disposable database, dev sign-in):
//   uv run --project .. python -m castudy.testing.browser_server --dist dist-test --port 8773
//   node scripts/shots.mjs http://127.0.0.1:8773 ../data/spikes/F0/build-shots
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const [baseURL, outDir] = process.argv.slice(2);
if (!baseURL || !outDir) {
  console.error("usage: node scripts/shots.mjs <base-url> <out-dir>");
  process.exit(2);
}
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch();
try {
  for (const theme of ["light", "dark"]) {
    const context = await browser.newContext({
      baseURL,
      colorScheme: theme,
      viewport: { width: 1280, height: 800 },
    });
    const page = await context.newPage();
    const shoot = (name) => page.screenshot({ path: join(outDir, `${name}-${theme}.png`) });
    const setTheme = () =>
      page.evaluate(`document.documentElement.dataset.theme = ${JSON.stringify(theme)}`);

    await page.goto("/sign-in");
    await page.getByRole("heading", { level: 1, name: "Sign in" }).waitFor();
    await setTheme();
    await shoot("sign-in");

    const login = await context.request.post("/api/auth/dev-login", {
      data: { subject: "dev|shots", display_name: "Shots" },
    });
    if (!login.ok()) throw new Error(`dev sign-in failed: ${login.status()}`);

    await page.goto("/");
    await page.getByRole("heading", { level: 1, name: "Today" }).waitFor();
    await setTheme();
    await shoot("today");

    await page.goto("/settings");
    await page.getByRole("button", { name: "Save settings" }).waitFor();
    await setTheme();
    await shoot("settings");

    await page.getByLabel("Hours a week").fill("0");
    await page.getByRole("button", { name: "Save settings" }).click();
    await page.locator('[aria-invalid="true"]').first().waitFor();
    await shoot("settings-error");

    await page.getByRole("button", { name: "Discard changes" }).click();
    await page.setViewportSize({ width: 375, height: 800 });
    await shoot("settings-375");

    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/design");
    await page.getByRole("heading", { level: 1, name: "Design system" }).waitFor();
    await setTheme();
    await page.evaluate("document.fonts.ready");
    await page.screenshot({ path: join(outDir, `design-${theme}-full.png`), fullPage: true });
    if (theme === "light") {
      await page.setViewportSize({ width: 375, height: 800 });
      await page.screenshot({ path: join(outDir, "design-375-full.png"), fullPage: true });
    }
    await context.close();
  }
} finally {
  await browser.close();
}
console.log(`screenshots in ${outDir}`);
