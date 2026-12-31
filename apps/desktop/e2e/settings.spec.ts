/**
 * E2E: Settings page.
 *
 * Covers the unified settings layout, toggling switches (verifying the PATCH sent to the
 * backend), hotkey rows, local AI controls and diagnostics.
 */

import { test, expect, type Page, type Request } from "@playwright/test";
import { MOCK_SETTINGS, mockBackend, navigateTo } from "./helpers";

type SettingsSection = keyof typeof MOCK_SETTINGS;

/**
 * Intercept `PATCH /api/settings` and echo back the settings with the patch applied.
 * GET requests fall through to the default mock.
 */
async function mockSettingsPatch(page: Page): Promise<void> {
  await page.route("**/api/settings", async (route) => {
    const request = route.request();
    if (request.method() !== "PATCH") {
      await route.fallback();
      return;
    }
    const patch = request.postDataJSON() as Partial<
      Record<SettingsSection, Record<string, unknown>>
    >;
    const updated: Record<string, unknown> = { ...MOCK_SETTINGS };
    for (const [section, values] of Object.entries(patch)) {
      updated[section] = { ...MOCK_SETTINGS[section as SettingsSection], ...values };
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(updated),
    });
  });
}

/** Start waiting for the next `PATCH /api/settings` request. */
function nextSettingsPatch(page: Page): Promise<Request> {
  return page.waitForRequest(
    (req) => req.url().endsWith("/api/settings") && req.method() === "PATCH",
  );
}

test.describe("Settings page", () => {
  test.beforeEach(async ({ page }) => {
    await mockBackend(page);
    await page.goto("/");
    await navigateTo(page, "Settings");
    await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
  });

  test("shows the unified settings sections without legacy tabs", async ({ page }) => {
    for (const heading of [
      "Application",
      "Dictation shortcuts",
      "Dictation",
      "Local AI",
      "Paste",
      "Advanced",
    ]) {
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    }
    await expect(page.getByRole("tab")).toHaveCount(0);
  });

  test("application section reflects the stored startup preferences", async ({ page }) => {
    await expect(page.getByRole("switch", { name: "Start on login" })).not.toBeChecked();
    await expect(page.getByRole("switch", { name: "Start minimized" })).not.toBeChecked();
  });

  test("toggling Start on login saves the setting", async ({ page }) => {
    await mockSettingsPatch(page);
    const patched = nextSettingsPatch(page);

    await page.getByRole("switch", { name: "Start on login" }).click();

    const request = await patched;
    expect(request.postDataJSON()).toEqual({ general: { start_on_login: true } });
    await expect(page.getByRole("switch", { name: "Start on login" })).toBeChecked();
  });

  test("toggling Start minimized saves the setting", async ({ page }) => {
    await mockSettingsPatch(page);
    const patched = nextSettingsPatch(page);

    await page.getByRole("switch", { name: "Start minimized" }).click();

    const request = await patched;
    expect(request.postDataJSON()).toEqual({ general: { start_minimized: true } });
  });

  test("shows record, Voice Agent and cancel hotkeys", async ({ page }) => {
    await expect(page.getByRole("button", { name: "Record record hotkey" })).toHaveText(
      "Ctrl + Shift + R",
    );
    await expect(page.getByRole("button", { name: "Record voice_agent hotkey" })).toHaveText(
      "Ctrl + Shift + V",
    );
    await expect(page.getByRole("button", { name: "Record cancel hotkey" })).toHaveText(
      "Not set",
    );
  });

  test("floating overlay and setup controls are available", async ({ page }) => {
    await expect(page.getByRole("button", { name: "Reopen floating overlay" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Restart setup wizard" })).toBeVisible();
  });

  test("removing the record hotkey calls the hotkey API", async ({ page }) => {
    await page.route("**/api/hotkeys/record", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({}),
      }),
    );
    const deleted = page.waitForRequest(
      (req) => req.url().endsWith("/api/hotkeys/record") && req.method() === "DELETE",
    );

    await page.getByRole("button", { name: "Remove record hotkey" }).click();

    await deleted;
  });

  test("dictation section shows voice activity controls", async ({ page }) => {
    await expect(page.getByRole("switch", { name: "Enable VAD" })).toBeChecked();
    await expect(page.getByRole("spinbutton", { name: "VAD sensitivity" })).toHaveValue("0.5");
    await expect(page.getByRole("heading", { name: "Dictation", exact: true })).toBeVisible();
  });

  test("local AI controls expose provider, temperature and token settings", async ({ page }) => {
    await expect(page.getByRole("heading", { name: "Local AI", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Choose engine" })).toBeVisible();
    await expect(page.getByRole("spinbutton", { name: "LLM temperature" })).toHaveValue("0.3");
    await expect(page.getByRole("spinbutton", { name: "Max tokens" })).toHaveValue("1024");
    await expect(page.getByRole("button", { name: "AI Providers" })).toBeVisible();
  });

  test("editing the AI temperature saves through the settings API", async ({ page }) => {
    await mockSettingsPatch(page);
    const patched = nextSettingsPatch(page);

    const temperature = page.getByRole("spinbutton", { name: "LLM temperature" });
    await temperature.fill("0.55");
    await temperature.press("Tab");

    const request = await patched;
    expect(request.postDataJSON()).toEqual({ llm: { temperature: 0.55 } });
  });

  test("paste section shows auto-paste off and clipboard restoration on", async ({ page }) => {
    await expect(page.getByRole("switch", { name: "Auto-paste" })).not.toBeChecked();
    await expect(page.getByRole("switch", { name: "Put my clipboard back" })).toBeChecked();
  });

  test("advanced section shows the CPU thread count and log level", async ({ page }) => {
    await expect(page.getByRole("spinbutton", { name: "CPU threads" })).toHaveValue("4");
    await expect(page.getByRole("combobox", { name: "Log level" })).toContainText("INFO");
  });
});
