/**
 * E2E: First launch scenario.
 *
 * Verifies that the app starts up, establishes a (mocked) backend connection,
 * and renders the Dashboard with the expected empty-state content.
 */

import { test, expect } from "@playwright/test";
import { mockBackend, navigateTo } from "./helpers";

const NAV_LABELS = [
  "Dashboard",
  "Speech Models",
  "LLMs",
  "Transformations",
  "Translation",
  "History",
  "Productivity",
  "Audio",
  "Settings",
  "Developer",
  "About",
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

test("Dashboard shows speech engine card with no model loaded", async ({ page }) => {
  await expect(page.getByText("Speech Engine")).toBeVisible({ timeout: 5000 });
  await expect(page.getByText("No model", { exact: true })).toBeVisible();
});

test("Dashboard shows the configured record hotkey hint", async ({ page }) => {
  await expect(page.getByText("Press Ctrl+Shift+R or click to record")).toBeVisible({
    timeout: 5000,
  });
});

test("Dashboard shows LLM Correction card as disabled by default", async ({ page }) => {
  await expect(page.getByText("LLM Correction")).toBeVisible({ timeout: 5000 });
  await expect(page.getByText("Disabled", { exact: true })).toBeVisible();
});

test("Dashboard shows the Productivity card", async ({ page }) => {
  await expect(page.getByText("View metrics")).toBeVisible({ timeout: 5000 });
});

test("About page reports the connected backend version", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Dashboard", exact: true })).toBeVisible();
  await navigateTo(page, "About");
  await expect(page.getByText("Backend v1.2.3")).toBeVisible({ timeout: 5000 });
});
