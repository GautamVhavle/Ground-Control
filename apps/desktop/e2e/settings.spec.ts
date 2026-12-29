/**
 * E2E: Settings page.
 *
 * Covers tab navigation, toggling switches (verifying the PATCH sent to the backend),
 * and the hotkey rows.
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

  test("shows the five settings tabs with General selected", async ({ page }) => {
    for (const name of ["General", "Speech", "LLM", "Clipboard", "Advanced"]) {
      await expect(page.getByRole("tab", { name })).toBeVisible();
    }
    await expect(page.getByRole("tab", { name: "General" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  test("General tab reflects the stored startup preferences", async ({ page }) => {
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

  test("shows the configured record hotkey and an unset cancel hotkey", async ({ page }) => {
    await expect(page.getByRole("button", { name: "Record record hotkey" })).toHaveText(
      "Ctrl + Shift + R",
    );
    await expect(page.getByRole("button", { name: "Record cancel hotkey" })).toHaveText(
      "Not set",
    );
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

  test("Speech tab shows the voice activity detection switch", async ({ page }) => {
    await page.getByRole("tab", { name: "Speech" }).click();

    await expect(page.getByRole("switch", { name: "Enable VAD" })).toBeChecked();
    await expect(page.getByRole("spinbutton", { name: "VAD sensitivity" })).toHaveValue("0.5");
  });

  test("LLM tab enables LLM correction through the settings API", async ({ page }) => {
    await mockSettingsPatch(page);
    const patched = nextSettingsPatch(page);

    await page.getByRole("tab", { name: "LLM" }).click();
    const toggle = page.getByRole("switch", { name: "Enable LLM" });
    await expect(toggle).not.toBeChecked();
    await toggle.click();

    const request = await patched;
    expect(request.postDataJSON()).toEqual({ llm: { enabled: true } });
    await expect(toggle).toBeChecked();
  });

  test("Clipboard tab shows auto-copy on and auto-paste off", async ({ page }) => {
    await page.getByRole("tab", { name: "Clipboard" }).click();

    await expect(page.getByRole("switch", { name: "Auto-copy" })).toBeChecked();
    await expect(page.getByRole("switch", { name: "Auto-paste" })).not.toBeChecked();
  });

  test("Advanced tab shows GPU acceleration and the CPU thread count", async ({ page }) => {
    await page.getByRole("tab", { name: "Advanced" }).click();

    await expect(page.getByRole("switch", { name: "GPU acceleration" })).not.toBeChecked();
    await expect(page.getByRole("spinbutton", { name: "CPU threads" })).toHaveValue("4");
  });
});
