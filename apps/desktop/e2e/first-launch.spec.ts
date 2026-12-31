/**
 * E2E: First launch scenario.
 *
 * Verifies that the app starts up, establishes a (mocked) backend connection,
 * and renders the Dashboard with the expected empty-state content.
 */

import { test, expect } from "@playwright/test";
import { MOCK_SPEECH_STATUS, mockBackend, navigateTo } from "./helpers";

const NAV_LABELS = [
  "Dashboard",
  "Ask AI",
  "Voice Agent",
  "Models",
  "Transformations",
  "History",
  "About",
  "Settings",
] as const;

test.beforeEach(async ({ page }) => {
  await mockBackend(page);
  await page.goto("/");
});

test("renders the Ground Control wordmark in the sidebar", async ({ page }) => {
  await expect(page.getByLabel("Application navigation").getByText("Ground Control")).toBeVisible();
});

test("sidebar shows every primary navigation item", async ({ page }) => {
  const nav = page.getByLabel("Application navigation");
  for (const label of NAV_LABELS) {
    await expect(nav.getByRole("button", { name: label, exact: true })).toBeVisible();
  }
  await nav.getByRole("button", { name: "More", exact: true }).click();
  for (const label of ["AI Providers", "Audio & Mic", "Translation"]) {
    await expect(nav.getByRole("button", { name: label, exact: true })).toBeVisible();
  }
});

test("Dashboard is the active page on launch", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Dashboard", exact: true })).toBeVisible();
  await expect(
    page.getByLabel("Application navigation").getByRole("button", { name: "Dashboard", exact: true }),
  ).toHaveAttribute("aria-current", "page");
});

test("Dashboard shows the record control", async ({ page }) => {
  await expect(page.getByRole("button", { name: "Start recording" })).toBeVisible({
    timeout: 5000,
  });
});

test("Dashboard prompts for a speech model when none is loaded", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Choose a speech model" })).toBeVisible({
    timeout: 5000,
  });
  await expect(page.getByText("No model", { exact: true })).toBeVisible();
});

test("Dashboard shows the active record and Voice Agent shortcuts", async ({ page }) => {
  await mockBackend(page, {
    "/api/speech/status": { ...MOCK_SPEECH_STATUS, is_loaded: true, model_id: "phonon-2.5-en" },
  });
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Ready to dictate" })).toBeVisible({ timeout: 5000 });
  await expect(page.getByText("for Voice Agent")).toBeVisible();
});

test("Dashboard shows Cloud-capable polish status separately from the optional LLM provider", async ({
  page,
}) => {
  await expect(page.getByRole("button", { name: /Polish On.*Apple ready/i })).toBeVisible({
    timeout: 5000,
  });
});

test("About page reports the connected backend version", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Dashboard", exact: true })).toBeVisible();
  await navigateTo(page, "About");
  await expect(page.getByText("Backend v1.2.3")).toBeVisible({ timeout: 5000 });
});
