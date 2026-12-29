/** Native paste dispatch tests for completed dictation events. */

import { describe, expect, it } from "vitest";

import { shortcutErrorMessage, shouldRequestNativePaste } from "@/hooks/useDesktopEvents";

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

describe("shortcutErrorMessage", () => {
  it("uses the structured message from the native shell", () => {
    expect(
      shortcutErrorMessage({ action: "start", message: "Ground Control could not open your microphone." }),
    ).toBe("Ground Control could not open your microphone.");
  });

  it("accepts legacy strings and hides unknown payloads", () => {
    expect(shortcutErrorMessage("Local service did not respond.")).toBe(
      "Local service did not respond.",
    );
    expect(shortcutErrorMessage({ nope: true })).toMatch(/could not start recording/i);
  });
});
