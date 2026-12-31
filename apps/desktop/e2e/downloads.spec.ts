/**
 * E2E: Model storage and Whisper model cards.
 *
 * Models are managed from the Models page. This spec covers disk-usage reporting,
 * installed model cards, loading and unloading a speech model.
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
    await navigateTo(page, "Models");

    await expect(page.getByRole("heading", { name: "Models", level: 1 })).toBeVisible();
    await expect(page.getByText("150 MB", { exact: true })).toBeVisible();
  });

  test("lists an installed model with Downloaded badge and Load button", async ({ page }) => {
    await mockBackend(page, { "/api/models": [MOCK_WHISPER_BASE_MODEL] });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByText(MODEL_NAME)).toBeVisible();
    await expect(page.getByText("Balanced speed and accuracy")).toBeVisible();
    await expect(page.getByText("Downloaded", { exact: true })).toBeVisible();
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
    await navigateTo(page, "Models");

    const loadRequest = page.waitForRequest(
      (req) => req.url().endsWith("/api/speech/load") && req.method() === "POST",
    );
    await page.getByRole("button", { name: `Load ${MODEL_NAME}` }).click();

    const request = await loadRequest;
    expect(request.postDataJSON()).toEqual({ model_id: "whisper-base" });
  });

  test("marks the loaded model as Active and offers Unload", async ({ page }) => {
    await mockBackend(page, {
      "/api/models": [MOCK_WHISPER_BASE_MODEL],
      "/api/speech/status": {
        ...MOCK_SPEECH_STATUS,
        is_loaded: true,
        model_id: "whisper-base",
        display_name: MODEL_NAME,
        device: "cpu",
        compute_type: "int8",
      },
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByText("Active", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: `Unload ${MODEL_NAME}` })).toBeEnabled();
    await expect(page.getByRole("button", { name: `Load ${MODEL_NAME}`, exact: true })).toHaveCount(0);
  });

  test("offers Download for a model that is not installed", async ({ page }) => {
    await mockBackend(page, {
      "/api/models": [{ ...MOCK_WHISPER_BASE_MODEL, is_installed: false }],
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByRole("button", { name: `Download ${MODEL_NAME}` })).toBeEnabled();
    await expect(
      page.getByRole("button", { name: `Load ${MODEL_NAME}`, exact: true }),
    ).toHaveCount(0);
  });

  test("shows an empty state when no models are registered", async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByText("No speech models found")).toBeVisible();
  });

  test("shows Phonon and Whisper provider logos across recommended models", async ({ page }) => {
    const phonon = {
      ...MOCK_WHISPER_BASE_MODEL,
      id: "phonon-2.5-multilingual",
      name: "Phonon 2.5 Multilingual",
      model_type: "phonon",
      engine: "phonon",
      description: "Phonon 2.5 dictation for 25 languages.",
      size_bytes: 177_871_642,
      is_installed: false,
      tags: ["phonon", "multilingual", "recommended"],
      languages: ["en", "es", "fr"],
    };
    const whisper = {
      ...MOCK_WHISPER_BASE_MODEL,
      id: "whisper-large-v3-turbo",
      name: "Whisper Large v3 Turbo",
      description: "Fast multilingual Whisper in CTranslate2 format.",
      size_bytes: 1_621_665_983,
      is_installed: false,
      tags: ["whisper", "multilingual", "recommended"],
    };
    await mockBackend(page, { "/api/models": [phonon, whisper] });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.locator('img[data-model-logo="Fermion Research"]')).toBeVisible();
    await expect(page.locator('img[data-model-logo="OpenAI Whisper"]')).toBeVisible();
    await expect(page.getByText("Phonon 2.5 Multilingual")).toBeVisible();
    await expect(page.getByText("Whisper Large v3 Turbo")).toBeVisible();
    await expect(page.getByText("Recommended", { exact: true })).toHaveCount(2);
  });

  test("shows compatibility limits on a large model before download", async ({ page }) => {
    const large = {
      ...MOCK_WHISPER_BASE_MODEL,
      id: "whisper-large-v3",
      name: "Whisper Large v3",
      description: "Highest-accuracy multilingual Whisper in CTranslate2 format.",
      size_bytes: 3_090_835_702,
      is_installed: false,
      compatibility: {
        level: "limited",
        summary: "Compatible, with limits",
        reasons: ["Recommends 8 GB RAM; this PC has less, so transcription may be slower."],
      },
    };
    await mockBackend(page, { "/api/models": [large] });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByText("Limited", { exact: true })).toBeVisible();
    await expect(page.getByText(/CTranslate2/)).toBeVisible();
    await expect(page.getByText(/Recommends 8 GB RAM/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Download Whisper Large v3" })).toBeEnabled();
  });

  test("custom Phonon import posts engine, linked path, name and id", async ({ page }) => {
    let posted: unknown = null;
    await mockBackend(page);
    await page.route("**/api/models/import", async (route) => {
      posted = route.request().postDataJSON();
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...MOCK_WHISPER_BASE_MODEL,
          id: "my-phonon-one",
          name: "My Phonon One",
          model_type: "phonon",
          engine: "phonon",
          path: "/Users/me/models/phonon-one",
          tags: ["imported", "phonon"],
        }),
      });
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await page.getByRole("button", { name: "Import model" }).click();
    await page.getByLabel("Import engine").selectOption("phonon");
    await page.getByLabel("Model source path").fill("/Users/me/models/phonon-one");
    await page.getByLabel("Imported model name").fill("My Phonon One");
    await page.getByLabel("Imported model ID").fill("my-phonon-one");
    await page.getByRole("button", { name: "Link model" }).click();

    await expect.poll(() => posted).toEqual({
      source_path: "/Users/me/models/phonon-one",
      engine: "phonon",
      name: "My Phonon One",
      model_id: "my-phonon-one",
    });
  });
});
