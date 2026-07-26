import { defineConfig } from "@playwright/test";

// PLAYWRIGHT_CHROMIUM_PATH lets this run against a pre-installed browser
// (this repo's dev sandbox ships one at /opt/pw-browsers/chromium) instead
// of downloading one; CI installs its own via `playwright install` and
// leaves this unset.
export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  fullyParallel: true,
  use: {
    baseURL: process.env.A11Y_BASE_URL || "http://localhost:3100",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH }
      : undefined,
  },
});
