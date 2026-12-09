import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.CASTUDY_BROWSER_PORT ?? 8765);
const ci = Boolean(process.env.CI);

// The server is a disposable seeded Postgres plus the test build (`pnpm build:test`);
// it never touches the dev database (castudy/testing/browser_server.py).
export default defineConfig({
  testDir: "tests/browser",
  workers: 1,
  forbidOnly: ci,
  retries: 0,
  reporter: ci ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: `http://127.0.0.1:${PORT}`, trace: "retain-on-failure" },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
    },
    {
      name: "webkit",
      use: { ...devices["Desktop Safari"], viewport: { width: 1280, height: 800 } },
    },
  ],
  webServer: {
    command: `uv run --project .. python -m castudy.testing.browser_server --dist dist-test --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/openapi.json`,
    reuseExistingServer: !ci,
    timeout: 120_000,
    stdout: "pipe",
    gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
  },
});
