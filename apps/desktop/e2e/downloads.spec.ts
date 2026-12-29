/**
 * E2E: Model storage and Whisper model cards.
 *
 * The standalone Downloads page was removed; speech models are now bundled with the
 * installer and managed from the Speech Models page. This spec covers the equivalent
 * user-facing behaviour: disk-usage reporting, bundled / missing model
 * cards, and loading and unloading a model.
 */

import { test, expect } from "@playwright/test";
import {
  MOCK_SPEECH_STATUS,
  MOCK_WHISPER_BASE_MODEL,
  mockBackend,
  navigateTo,
} from "./helpers";

const MODEL_NAME = MOCK_WHISPER_BASE_MODEL.name;

test.describe("Speech model storage and cards", () => {
  test("shows total model disk usage in the page header", async ({ page }) => {
    await mockBackend(page, {
      "/api/models/disk-usage": {
        used_bytes: 157_286_400,
        model_dir: "C:\\models",
      },
    });
    await page.goto("/");
    await navigateTo(page, "Speech Models");

    await expect(page.getByRole("heading", { name: "Speech Models", level: 1 })).toBeVisible();
    await expect(page.getByText("150 MB used")).toBeVisible();
  });

  test("lists a bundled model with its Bundled badge and a Load button", async ({ page }) => {
    await mockBackend(page, { "/api/models": [MOCK_WHISPER_BASE_MODEL] });
    await page.goto("/");
    await navigateTo(page, "Speech Models");

    await expect(page.getByText(MODEL_NAME)).toBeVisible();
    await expect(page.getByText("Balanced speed and accuracy")).toBeVisible();
    await expect(page.getByText("Bundled", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: `Load ${MODEL_NAME}` })).toBeEnabled();
  });

  test("clicking Load asks the backend to load the selected model", async ({ page }) => {
    await mockBackend(page, { "/api/models": [MOCK_WHISPER_BASE_MODEL] });
    await page.route("**/api/speech/load", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...MOCK_SPEECH_STATUS,
          is_loaded: true,
          model_size: "base",
        }),
      }),
    );
    await page.goto("/");
    await navigateTo(page, "Speech Models");

    const loadRequest = page.waitForRequest(
      (req) => req.url().endsWith("/api/speech/load") && req.method() === "POST",
    );
    await page.getByRole("button", { name: `Load ${MODEL_NAME}` }).click();

    const request = await loadRequest;
    expect(request.postDataJSON()).toEqual({ model_size: "whisper-base" });
  });

  test("marks the loaded model as Active and offers Unload", async ({ page }) => {
    await mockBackend(page, {
      "/api/models": [MOCK_WHISPER_BASE_MODEL],
      "/api/speech/status": {
        ...MOCK_SPEECH_STATUS,
        is_loaded: true,
        model_size: "base",
        device: "cpu",
        compute_type: "int8",
      },
    });
    await page.goto("/");
    await navigateTo(page, "Speech Models");

    await expect(page.getByText("Active", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: `Unload ${MODEL_NAME}` })).toBeEnabled();
    await expect(page.getByRole("button", { name: `Load ${MODEL_NAME}`, exact: true })).toHaveCount(0);
  });

  test("flags a model whose files are missing", async ({ page }) => {
    await mockBackend(page, {
      "/api/models": [{ ...MOCK_WHISPER_BASE_MODEL, is_installed: false }],
    });
    await page.goto("/");
    await navigateTo(page, "Speech Models");

    await expect(page.getByText("Model files missing")).toBeVisible();
    await expect(page.getByRole("button", { name: `Load ${MODEL_NAME}`, exact: true })).toHaveCount(0);
  });

  test("shows an empty state when no Whisper models are registered", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");
    await navigateTo(page, "Speech Models");

    await expect(page.getByText("No Whisper models found")).toBeVisible();
  });
});
