/**
 * Playwright configuration for Ground Control desktop app E2E tests.
 *
 * Tests run against the Vite dev server (port 1420) with the backend REST API
 * and WebSocket mocked at the network layer via page.route().  This approach
 * works in CI without a compiled Tauri binary.
 *
 * To run: pnpm exec playwright test
 * To run with UI: pnpm exec playwright test --ui
 */

import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",

  // One retry in CI to absorb transient flakiness.
  retries: process.env.CI ? 1 : 0,

  // Parallel workers - disabled in CI to keep output readable.
  workers: process.env.CI ? 1 : undefined,

  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],

  use: {
    baseURL: "http://localhost:1420",
    // Collect trace on first retry.
    trace: "on-first-retry",
    // Capture screenshot and video on every failure.
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    // Tight viewport to match the default Tauri window size.
    viewport: { width: 1200, height: 800 },
    // Treat Tauri-specific APIs as available in the browser context.
    ignoreHTTPSErrors: true,
  },

  // Spin up the Vite dev server before the suite starts.
  webServer: {
    command: "pnpm dev",
    url: "http://localhost:1420",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },

  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});

