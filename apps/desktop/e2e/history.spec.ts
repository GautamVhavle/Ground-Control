/**
 * E2E: History page.
 *
 * Covers the empty state, browsing a transcript, favouriting, deleting and the
 * search / favourites filters (which currently do not reach the backend).
 */

import { test, expect, type Page, type Request } from "@playwright/test";
import { MOCK_HISTORY_EMPTY, mockBackend, navigateTo } from "./helpers";

const MOCK_TRANSCRIPT = {
  id: 1,
  created_at: "2025-01-15T10:30:00Z",
  language: "en",
  speech_model: "whisper-base",
  llm_model: null,
  raw_text: "The quick brown fox jumps over the lazy dog",
  corrected_text: null,
  latency_ms: 320,
  audio_duration_ms: 4000,
  device: "Built-in Microphone",
  favorite: false,
  tags: [],
};

const MOCK_HISTORY_ONE = {
  items: [MOCK_TRANSCRIPT],
  total: 1,
  page: 1,
  page_size: 20,
  total_pages: 1,
};

/** Open the History page with the given `/api/history` response. */
async function openHistory(page: Page, history: unknown): Promise<void> {
  await mockBackend(page, { "/api/history": history, "/api/history/search": history });
  await page.goto("/");
  await navigateTo(page, "History");
  await expect(page.getByRole("heading", { name: "History", level: 1 })).toBeVisible();
}

/** Select the mock transcript so its detail panel is shown. */
async function selectTranscript(page: Page): Promise<void> {
  await page.getByRole("button", { name: /quick brown fox/ }).click();
  await expect(page.getByRole("button", { name: "Delete transcript" })).toBeVisible();
}

test.describe("History page", () => {
  test("shows the empty state when there are no transcripts", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_EMPTY);

    await expect(page.getByText("No transcripts found")).toBeVisible();
    await expect(page.getByText("0 total")).toBeVisible();
  });

  test("lists transcripts and prompts to select one", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_ONE);

    await expect(page.getByText("1 total")).toBeVisible();
    await expect(page.getByRole("button", { name: /quick brown fox/ })).toBeVisible();
    await expect(page.getByText("Select a transcript to view details")).toBeVisible();
  });

  test("selecting a transcript shows its details", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_ONE);
    await selectTranscript(page);

    await expect(page.getByText("Raw transcription")).toBeVisible();
    await expect(page.getByText("whisper-base")).toBeVisible();
    await expect(page.getByText("320ms latency")).toBeVisible();
    await expect(page.getByText("4s", { exact: true })).toBeVisible();
  });

  test("favouriting a transcript sends a PATCH to the backend", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_ONE);
    await page.route("**/api/history/1/favorite", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ ...MOCK_TRANSCRIPT, favorite: true }),
      }),
    );
    await selectTranscript(page);
    const patched: Promise<Request> = page.waitForRequest(
      (req) => req.url().endsWith("/api/history/1/favorite") && req.method() === "PATCH",
    );

    await page.getByRole("button", { name: "Add to favorites" }).click();

    const request = await patched;
    expect(request.postDataJSON()).toEqual({ favorite: true });
  });

  test("deleting a transcript asks for confirmation and sends a DELETE", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_ONE);
    await page.route("**/api/history/1", (route) =>
      route.request().method() === "DELETE"
        ? route.fulfill({ status: 204 })
        : route.fallback(),
    );
    await selectTranscript(page);
    const deleted: Promise<Request> = page.waitForRequest(
      (req) => req.url().endsWith("/api/history/1") && req.method() === "DELETE",
    );

    await page.getByRole("button", { name: "Delete transcript" }).click();
    const dialog = page.getByRole("dialog", { name: "Delete transcript" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Delete", exact: true }).click();

    await deleted;
  });

  test("cancelling the delete dialog keeps the transcript", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_ONE);
    await selectTranscript(page);

    await page.getByRole("button", { name: "Delete transcript" }).click();
    const dialog = page.getByRole("dialog", { name: "Delete transcript" });
    await dialog.getByRole("button", { name: "Cancel" }).click();

    await expect(dialog).toBeHidden();
    await expect(page.getByRole("button", { name: /quick brown fox/ })).toBeVisible();
  });

  test("the Favorites filter toggles its pressed state", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_EMPTY);
    const favorites = page.getByRole("button", { name: "Favorites", exact: true });

    await expect(favorites).toHaveAttribute("aria-pressed", "false");
    await favorites.click();
    await expect(favorites).toHaveAttribute("aria-pressed", "true");
  });

  test("clearing a search resets the input", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_EMPTY);
    const search = page.getByRole("textbox", { name: "Search transcripts" });

    await search.fill("fox");
    await search.press("Enter");
    await expect(page.getByRole("button", { name: "Clear search" }).first()).toBeVisible();
    await page.getByRole("button", { name: "Clear search" }).first().click();

    await expect(search).toHaveValue("");
  });

  test("searching sends the query to the backend", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_EMPTY);
    const search = page.getByRole("textbox", { name: "Search transcripts" });
    const queried: Promise<Request> = page.waitForRequest(
      (req) => /\/api\/history(\/search)?\?/.test(req.url()) && /[?&](q|search)=fox/.test(req.url()),
      { timeout: 3000 },
    );

    await search.fill("fox");
    await search.press("Enter");

    await queried;
  });

  test("the Favorites filter sends favorite_only to the backend", async ({ page }) => {
    await openHistory(page, MOCK_HISTORY_EMPTY);
    const filtered: Promise<Request> = page.waitForRequest(
      (req) => req.url().includes("/api/history?") && req.url().includes("favorite_only=true"),
      { timeout: 3000 },
    );

    await page.getByRole("button", { name: "Favorites", exact: true }).click();

    await filtered;
  });
});
