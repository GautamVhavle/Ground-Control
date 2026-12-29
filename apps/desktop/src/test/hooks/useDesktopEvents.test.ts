/** Native paste dispatch tests for completed dictation events. */

import { describe, expect, it } from "vitest";

import { shouldRequestNativePaste } from "@/hooks/useDesktopEvents";

describe("shouldRequestNativePaste", () => {
  it("dispatches only for a deferred completed transcript inside Tauri", () => {
    expect(
      shouldRequestNativePaste(
        "transcription_result",
        { text: "hello", paste_deferred: true },
        true,
      ),
    ).toBe(true);
  });

  it("ignores legacy, non-deferred, and browser events", () => {
    expect(
      shouldRequestNativePaste("transcription_result", { text: "hello" }, true),
    ).toBe(false);
    expect(
      shouldRequestNativePaste(
        "transcription_result",
        { text: "hello", paste_deferred: true },
        false,
      ),
    ).toBe(false);
    expect(
      shouldRequestNativePaste("status_update", { paste_deferred: true }, true),
    ).toBe(false);
  });
});
