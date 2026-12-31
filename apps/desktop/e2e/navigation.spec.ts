/**
 * E2E: Navigation scenario.
 *
 * Verifies that clicking sidebar nav items switches the active page correctly
 * and that each page renders its heading.
 */

import { test, expect } from "@playwright/test";
import { mockBackend, navigateTo } from "./helpers";

test.beforeEach(async ({ page }) => {
  await mockBackend(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Dashboard", exact: true })).toBeVisible();
});

const PAGES: readonly { nav: string; heading: string }[] = [
  { nav: "Ask AI", heading: "Ask AI" },
  { nav: "Voice Agent", heading: "Voice Agent" },
  { nav: "Models", heading: "Models" },
  { nav: "Transformations", heading: "Transformations" },
  { nav: "AI Providers", heading: "AI Provider" },
  { nav: "Translation", heading: "Translation" },
  { nav: "History", heading: "History" },
  { nav: "Audio & Mic", heading: "Audio & Mic" },
  { nav: "Settings", heading: "Settings" },
  { nav: "About", heading: "About" },
];

for (const { nav, heading } of PAGES) {
  test(`navigates to ${nav} page`, async ({ page }) => {
    await navigateTo(page, nav);
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible({
      timeout: 5000,
    });
  });
}

test("sidebar has no Downloads entry (model downloads live under Models)", async ({
  page,
}) => {
  await expect(
    page.getByLabel("Application navigation").getByRole("button", { name: "Downloads" }),
  ).toHaveCount(0);
});

test("navigates back to Dashboard from another page", async ({ page }) => {
  await navigateTo(page, "History");
  await expect(page.getByRole("heading", { name: "History", exact: true })).toBeVisible({
    timeout: 5000,
  });

  await navigateTo(page, "Dashboard");
  await expect(page.getByRole("heading", { name: "Dashboard", exact: true })).toBeVisible({
    timeout: 5000,
  });
});

test("active nav item is marked with aria-current", async ({ page }) => {
  const nav = page.getByLabel("Application navigation");
  await navigateTo(page, "History");

  await expect(nav.getByRole("button", { name: "History", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(nav.getByRole("button", { name: "Dashboard", exact: true })).not.toHaveAttribute(
    "aria-current",
    "page",
  );
});
