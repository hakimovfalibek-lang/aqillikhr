import { defineConfig, devices } from "@playwright/test";

/** Ishga tushirish: docs/TEST.md. Muhit: BACKEND_PYTHON, BOT_PYTHON, TEST_DATABASE_URL, FACE_SAMPLES. */
const PORT = 8790, desktop = { ...devices["Desktop Chrome"], viewport: { width: 1360, height: 850 } };
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  workers: 4,
  reporter: [["list"]],
  outputDir: process.env.E2E_OUT ?? "./test-results",
  use: { baseURL: `http://127.0.0.1:${PORT}`, locale: "uz-UZ", timezoneId: "Asia/Tashkent", trace: "off", screenshot: "only-on-failure", launchOptions: process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {} },
  projects: [{ name: "chromium", use: desktop }],
  webServer: {
    command: `"${process.env.BOT_PYTHON ?? "python"}" e2e/stack.py`,
    url: "http://127.0.0.1:8791/",
    timeout: 60_000,
    reuseExistingServer: false,
    stdout: "ignore",
    stderr: process.env.E2E_LOG ? "pipe" : "ignore",
    gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
  },
});
