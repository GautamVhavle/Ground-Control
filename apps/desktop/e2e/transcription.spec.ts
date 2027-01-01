/**
 * E2E: speech model selection and AI provider configuration.
 */

import { test, expect } from "@playwright/test";
import { MOCK_LLM_STATUS, MOCK_WHISPER_BASE_MODEL, mockBackend, navigateTo } from "./helpers";

const MOCK_LLM_STATUS_READY = {
  ...MOCK_LLM_STATUS,
  is_available: true,
  llm_enabled: true,
};

test.describe("Speech models", () => {
  test("shows an empty message when no models are registered", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByText("No speech models found")).toBeVisible();
  });

  test("lists an installed model with a Load action", async ({ page }) => {
    await mockBackend(page, { "/api/models": [MOCK_WHISPER_BASE_MODEL] });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByRole("button", { name: "Load Whisper Base" })).toBeVisible();
  });
});

test.describe("AI provider", () => {
  test("shows the provider disabled by default", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");
    await navigateTo(page, "AI Providers");

    await expect(page.getByRole("heading", { name: "AI Provider", level: 1 })).toBeVisible();
    await expect(page.getByRole("switch", { name: "Enable LLM correction" })).not.toBeChecked();
    await expect(page.getByText("Not connected", { exact: true })).toBeVisible();
  });

  test("shows Connected when the provider is available", async ({ page }) => {
    await mockBackend(page, { "/api/llm/status": MOCK_LLM_STATUS_READY });
    await page.goto("/");
    await navigateTo(page, "AI Providers");

    await expect(page.getByText("Connected", { exact: true })).toBeVisible();
    await expect(page.getByRole("switch", { name: "Enable LLM correction" })).toBeChecked();
  });

  test("toggling the provider posts to the backend", async ({ page }) => {
    await mockBackend(page, {
      "/api/llm/status": { ...MOCK_LLM_STATUS_READY, llm_enabled: false },
    });
    await page.route("**/api/llm/toggle", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_LLM_STATUS_READY),
      }),
    );
    await page.goto("/");
    await navigateTo(page, "AI Providers");
    const toggled = page.waitForRequest(
      (req) => req.url().endsWith("/api/llm/toggle") && req.method() === "POST",
    );

    await page.getByRole("switch", { name: "Enable LLM correction" }).click();

    const request = await toggled;
    expect(request.postDataJSON()).toEqual({ enabled: true });
  });

  test("the test panel is locked while the provider is disabled", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");
    await navigateTo(page, "AI Providers");
    await page.getByText("Test active mode").click();

    await expect(page.getByText("Enable the provider above to run a test.")).toBeVisible();
    await page.getByRole("textbox", { name: "Raw transcription input" }).fill("hello world");
    await expect(page.getByRole("button", { name: "Run correction" })).toBeDisabled();
  });

  test("running a correction shows the provider output", async ({ page }) => {
    await mockBackend(page, { "/api/llm/status": MOCK_LLM_STATUS_READY });
    await page.route("**/api/llm/generate", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ text: "Hello, world." }),
      }),
    );
    await page.goto("/");
    await navigateTo(page, "AI Providers");
    await page.getByText("Test active mode").click();
    const generated = page.waitForRequest(
      (req) => req.url().endsWith("/api/llm/generate") && req.method() === "POST",
    );

    await page.getByRole("textbox", { name: "Raw transcription input" }).fill("hello world");
    const run = page.getByRole("button", { name: "Run correction" });
    await expect(run).toBeEnabled();
    await run.click();

    const request = await generated;
    expect(request.postDataJSON()).toMatchObject({
      prompt: expect.stringContaining("hello world"),
    });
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
    await navigateTo(page, "AI Providers");
    const initialised = page.waitForRequest(
      (req) => req.url().endsWith("/api/llm/initialize") && req.method() === "POST",
    );

    await page.getByRole("button", { name: "Test connection" }).click();

    await initialised;
  });
});
