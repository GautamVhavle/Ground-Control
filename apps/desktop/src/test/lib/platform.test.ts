/**
 * Unit tests for platform detection and platform-aware hotkey labels.
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import {
  detectPlatform,
  formatHotkeyLabel,
  hotkeyLabels,
  isMacOS,
  isWindowsPlatform,
  keyDisplayLabel,
} from "@/lib/platform";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("detectPlatform", () => {
  it("detects macOS from the webview user agent and platform", () => {
    expect(
      detectPlatform({
        userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15",
        platform: "MacIntel",
      }),
    ).toBe("macos");
    expect(detectPlatform({ platform: "macOS" })).toBe("macos");
  });

  it("detects Windows", () => {
    expect(
      detectPlatform({ userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", platform: "Win32" }),
    ).toBe("windows");
  });

  it("detects Linux", () => {
    expect(detectPlatform({ userAgent: "Mozilla/5.0 (X11; Linux x86_64)", platform: "Linux x86_64" })).toBe(
      "linux",
    );
  });

  it("falls back to Windows for unknown hosts such as jsdom", () => {
    expect(detectPlatform({ userAgent: "", platform: "" })).toBe("windows");
  });

  it("reads the global navigator when no hints are passed", () => {
    vi.stubGlobal("navigator", {
      userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
      platform: "MacIntel",
    });
    expect(detectPlatform()).toBe("macos");
    expect(isMacOS()).toBe(true);
    expect(isWindowsPlatform()).toBe(false);
  });
});

describe("keyDisplayLabel", () => {
  it("uses macOS modifier names on macOS", () => {
    expect(keyDisplayLabel("alt", "macos")).toBe("Option");
    expect(keyDisplayLabel("win", "macos")).toBe("Cmd");
    expect(keyDisplayLabel("meta", "macos")).toBe("Cmd");
    expect(keyDisplayLabel("cmd", "macos")).toBe("Cmd");
    expect(keyDisplayLabel("ctrl", "macos")).toBe("Ctrl");
    expect(keyDisplayLabel("shift", "macos")).toBe("Shift");
  });

  it("uses Windows modifier names on Windows", () => {
    expect(keyDisplayLabel("alt", "windows")).toBe("Alt");
    expect(keyDisplayLabel("win", "windows")).toBe("Win");
    expect(keyDisplayLabel("meta", "windows")).toBe("Win");
    expect(keyDisplayLabel("ctrl", "windows")).toBe("Ctrl");
  });

  it("formats common keys and single characters the same on both platforms", () => {
    expect(keyDisplayLabel(" ", "macos")).toBe("Space");
    expect(keyDisplayLabel("space", "windows")).toBe("Space");
    expect(keyDisplayLabel("escape", "macos")).toBe("Esc");
    expect(keyDisplayLabel("v", "macos")).toBe("V");
    expect(keyDisplayLabel("F9", "windows")).toBe("F9");
    expect(keyDisplayLabel("", "macos")).toBe("");
  });
});

describe("hotkey labels", () => {
  it("formats the macOS default hotkey", () => {
    expect(formatHotkeyLabel("alt+space", "macos")).toBe("Option + Space");
    expect(hotkeyLabels("alt+space", "macos")).toEqual(["Option", "Space"]);
  });

  it("formats the Windows default hotkey", () => {
    expect(formatHotkeyLabel("ctrl+space", "windows")).toBe("Ctrl + Space");
  });

  it("formats mixed-case stored combinations", () => {
    expect(formatHotkeyLabel("Ctrl+Shift+R", "windows")).toBe("Ctrl + Shift + R");
    expect(formatHotkeyLabel("win+shift+s", "windows")).toBe("Win + Shift + S");
  });
});
