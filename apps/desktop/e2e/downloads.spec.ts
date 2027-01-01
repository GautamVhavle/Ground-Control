/**
 * E2E: Model storage and Whisper model cards.
 *
 * Models are managed from the Models page. This spec covers disk-usage reporting,
 * installed model cards, loading and unloading a speech model.
 */

import { test, expect } from "@playwright/test";
import {
  MOCK_SPEECH_STATUS,
  MOCK_TINYASR_ENGINE,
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
    await expect(page.getByRole("button", { name: `Load ${MODEL_NAME}`, exact: true })).toHaveCount(
      0,
    );
  });

  test("offers Download for a model that is not installed", async ({ page }) => {
    await mockBackend(page, {
      "/api/models": [{ ...MOCK_WHISPER_BASE_MODEL, is_installed: false }],
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByRole("button", { name: `Download ${MODEL_NAME}` })).toBeEnabled();
    await expect(page.getByRole("button", { name: `Load ${MODEL_NAME}`, exact: true })).toHaveCount(
      0,
    );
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
    await expect(
      page.locator('[data-model-id="phonon-2.5-multilingual"]').getByText("Recommended", {
        exact: true,
      }),
    ).toBeVisible();
    await expect(
      page.locator('[data-model-id="whisper-large-v3-turbo"]').getByText("Recommended", {
        exact: true,
      }),
    ).toBeVisible();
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

    await expect
      .poll(() => posted)
      .toEqual({
        source_path: "/Users/me/models/phonon-one",
        engine: "phonon",
        name: "My Phonon One",
        model_id: "my-phonon-one",
      });
  });

  test("shows Telegram TinyASR packs with CPU metadata and provider mark", async ({ page }) => {
    const pack = {
      ...MOCK_WHISPER_BASE_MODEL,
      id: "tinyasr-en-ru-uk",
      name: "TinyASR English, Russian & Ukrainian",
      model_type: "tinyasr",
      engine: "tinyasr",
      provider: "Telegram",
      path: "/models/tinyasr-en-ru-uk",
      size_bytes: 39_930_618,
      is_installed: false,
      description: "Telegram TinyASR INT4 pack for English, Russian & Ukrainian.",
      tags: ["tinyasr", "telegram", "pack", "cpu", "multilingual"],
      languages: ["en", "ru", "uk"],
      compatibility: { level: "compatible", summary: "Compatible", reasons: [] },
    };
    await mockBackend(page, {
      "/api/models": [pack],
      "/api/models/engines": [MOCK_TINYASR_ENGINE],
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.locator('img[data-model-logo="Telegram"]').first()).toBeVisible();
    await expect(page.getByText("CPU only, SIMD optimized").first()).toBeVisible();
    await expect(page.getByText("English, Russian +1")).toBeVisible();
    await expect(page.getByRole("button", { name: /Download TinyASR English/ })).toBeEnabled();
  });

  test("filters TinyASR packs by language and keeps the model card readable", async ({ page }) => {
    const hindi = {
      ...MOCK_WHISPER_BASE_MODEL,
      id: "tinyasr-hi-mr-ur",
      name: "TinyASR Hindi, Marathi & Urdu",
      model_type: "tinyasr",
      engine: "tinyasr",
      provider: "Telegram",
      languages: ["hi", "hi-Deva", "mr", "mr-Deva", "ur"],
      is_installed: false,
      tags: ["tinyasr", "telegram", "pack", "cpu"],
      size_bytes: 31_845_582,
    };
    const french = {
      ...MOCK_WHISPER_BASE_MODEL,
      id: "tinyasr-fr-de",
      name: "TinyASR French & German",
      model_type: "tinyasr",
      engine: "tinyasr",
      provider: "Telegram",
      languages: ["fr", "de"],
      is_installed: false,
      tags: ["tinyasr", "telegram", "pack", "cpu"],
      size_bytes: 32_274_593,
    };
    await mockBackend(page, {
      "/api/models": [hindi, french],
      "/api/models/engines": [MOCK_TINYASR_ENGINE],
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await page.getByLabel("Filter by language").selectOption("hi");
    await expect(page.getByText("TinyASR Hindi, Marathi & Urdu")).toBeVisible();
    await expect(page.getByText("TinyASR French & German")).toHaveCount(0);
    await expect(page.getByText(/Showing 1 of 2/)).toBeVisible();
    await page.getByRole("button", { name: "Reset" }).click();
    await expect(page.getByText("TinyASR French & German")).toBeVisible();
  });

  test("expands the TinyASR pack shelf and supports custom TinyASR import", async ({ page }) => {
    const packs = Array.from({ length: 7 }, (_, index) => ({
      ...MOCK_WHISPER_BASE_MODEL,
      id: index === 0 ? "tinyasr-en-ru-uk" : `tinyasr-pack-${index}`,
      name: index === 0 ? "TinyASR English, Russian & Ukrainian" : `TinyASR Pack ${index}`,
      model_type: "tinyasr",
      engine: "tinyasr",
      provider: "Telegram",
      languages: ["en"],
      is_installed: index === 0,
      tags: ["tinyasr", "telegram", "pack", "cpu"],
      size_bytes: 40_000_000 + index,
    }));
    let posted: unknown = null;
    await mockBackend(page, {
      "/api/models": packs,
      "/api/models/engines": [MOCK_TINYASR_ENGINE],
    });
    await page.route("**/api/models/import", async (route) => {
      posted = route.request().postDataJSON();
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ ...packs[0], id: "my-tinyasr", tags: ["imported", "tinyasr"] }),
      });
    });
    await page.goto("/");
    await navigateTo(page, "Models");

    await expect(page.getByRole("button", { name: "Show all 7 TinyASR packs" })).toBeVisible();
    await expect(page.getByText("TinyASR Pack 6")).toHaveCount(0);
    await page.getByRole("button", { name: "Show all 7 TinyASR packs" }).click();
    await expect(page.getByText("TinyASR Pack 6")).toBeVisible();

    await page.getByRole("button", { name: "Import model" }).click();
    await page.getByLabel("Import engine").selectOption("tinyasr");
    await expect(page.getByText(/one \*\.tzf or \*\.tzf\.gz pack/)).toBeVisible();
    await page.getByLabel("Model source path").fill("/Users/me/models/my-tinyasr");
    await page.getByLabel("Imported model name").fill("My TinyASR");
    await page.getByLabel("Imported model ID").fill("my-tinyasr");
    await page.getByRole("button", { name: "Link model" }).click();
    await expect
      .poll(() => posted)
      .toEqual({
        source_path: "/Users/me/models/my-tinyasr",
        engine: "tinyasr",
        name: "My TinyASR",
        model_id: "my-tinyasr",
      });
  });
});
