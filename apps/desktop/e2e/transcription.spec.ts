/**
 * E2E: transcription pipeline pages.
 *
 * Covers the Speech Models list (engine selection) and the optional LLM
 * post-processing page (enable toggle, status, test panel).
 */

import { test, expect, type Request } from "@playwright/test";
import {
  MOCK_LLM_STATUS,
  MOCK_WHISPER_BASE_MODEL,
  mockBackend,
  navigateTo,
} from "./helpers";

const MOCK_LLM_STATUS_READY = {
  ...MOCK_LLM_STATUS,
  is_available: true,
  llm_enabled: true,
};

test.describe("Speech models", () => {
  test("shows an empty message when no Whisper models are registered", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");

    await navigateTo(page, "Speech Models");

    await expect(page.getByText("No Whisper models found")).toBeVisible();
  });

  test("lists an installed model with a Load action", async ({ page }) => {
    await mockBackend(page, { "/api/models": [MOCK_WHISPER_BASE_MODEL] });
    await page.goto("/");

    await navigateTo(page, "Speech Models");

    await expect(page.getByRole("button", { name: "Load Whisper Base" })).toBeVisible();
  });
});

test.describe("LLM post-processing", () => {
  test("shows the LLM page with correction disabled by default", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");

    await navigateTo(page, "LLMs");

    await expect(
      page.getByRole("heading", { name: "LLM Post-Processing", level: 1 }),
    ).toBeVisible();
    await expect(page.getByRole("switch", { name: "Enable LLM correction" })).not.toBeChecked();
    await expect(page.getByText("Not connected")).toBeVisible();
    await expect(page.getByText("Active mode:")).toContainText("Default");
  });

  test("shows Connected when the provider is available", async ({ page }) => {
    await mockBackend(page, { "/api/llm/status": MOCK_LLM_STATUS_READY });
    await page.goto("/");

    await navigateTo(page, "LLMs");

    await expect(page.getByText("Connected", { exact: true })).toBeVisible();
    await expect(page.getByRole("switch", { name: "Enable LLM correction" })).toBeChecked();
  });

  test("toggling correction posts the new state to the backend", async ({ page }) => {
    await mockBackend(page);
    await page.route("**/api/llm/toggle", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_LLM_STATUS_READY),
      }),
    );
    await page.goto("/");
    await navigateTo(page, "LLMs");
    const toggled: Promise<Request> = page.waitForRequest(
      (req) => req.url().endsWith("/api/llm/toggle") && req.method() === "POST",
    );

    await page.getByRole("switch", { name: "Enable LLM correction" }).click();

    const request = await toggled;
    expect(request.postDataJSON()).toEqual({ enabled: true });
  });

  test("the test panel is locked while correction is disabled", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");

    await navigateTo(page, "LLMs");

    await expect(page.getByText("Enable LLM correction above to run tests.")).toBeVisible();
    await page.getByRole("textbox", { name: "Raw transcription input" }).fill("hello world");
    await expect(page.getByRole("button", { name: "Run correction" })).toBeDisabled();
  });

  test("running a correction shows the LLM output", async ({ page }) => {
    await mockBackend(page, { "/api/llm/status": MOCK_LLM_STATUS_READY });
    await page.route("**/api/llm/generate", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ text: "Hello, world." }),
      }),
    );
    await page.goto("/");
    await navigateTo(page, "LLMs");
    const generated: Promise<Request> = page.waitForRequest(
      (req) => req.url().endsWith("/api/llm/generate") && req.method() === "POST",
    );

    await page.getByRole("textbox", { name: "Raw transcription input" }).fill("hello world");
    const run = page.getByRole("button", { name: "Run correction" });
    await expect(run).toBeEnabled();
    await run.click();

    const request = await generated;
    expect(request.postDataJSON()).toMatchObject({ prompt: expect.stringContaining("hello world") });
    await expect(page.getByText("Hello, world.")).toBeVisible();
  });

  test("Test connection initialises the provider", async ({ page }) => {
    await mockBackend(page);
    await page.route("**/api/llm/initialize", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_LLM_STATUS_READY),
      }),
    );
    await page.goto("/");
    await navigateTo(page, "LLMs");
    const initialised: Promise<Request> = page.waitForRequest(
      (req) => req.url().endsWith("/api/llm/initialize") && req.method() === "POST",
    );

    await page.getByRole("button", { name: "Test connection" }).click();

    await initialised;
  });
});
