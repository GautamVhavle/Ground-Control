/**
 * Runtime platform detection and platform-aware key labels.
 *
 * The webview's navigator hints are enough to tell macOS from Windows/Linux; tests run in
 * jsdom (unknown platform), which intentionally falls back to the Windows behaviour so
 * existing unit expectations stay stable.
 */

/** Desktop platforms the UI adapts to. */
export type DesktopPlatform = "macos" | "windows" | "linux";

/** Minimal navigator shape used for detection (injectable for tests). */
export interface NavigatorHints {
  userAgent?: string;
  platform?: string;
}

/**
 * Detect the desktop platform from navigator-like hints.
 *
 * @param hints - Navigator fields; defaults to the global `navigator`.
 * @returns The detected platform; unknown hosts fall back to `"windows"`.
 */
export function detectPlatform(
  hints: NavigatorHints = typeof navigator === "undefined" ? {} : navigator,
): DesktopPlatform {
  const platform = hints.platform ?? "";
  const userAgent = hints.userAgent ?? "";
  if (/mac/i.test(platform) || /mac os x|macintosh/i.test(userAgent)) return "macos";
  if (/linux|x11/i.test(platform) || /linux|x11/i.test(userAgent)) return "linux";
  return "windows";
}

/**
 * Whether the UI is running on macOS.
 *
 * @returns `true` when the platform is detected as macOS.
 */
export function isMacOS(): boolean {
  return detectPlatform() === "macos";
}

/**
 * Whether the UI is running on Windows (the default for unknown hosts such as jsdom).
 *
 * @returns `true` when the platform is detected as Windows.
 */
export function isWindowsPlatform(): boolean {
  return detectPlatform() === "windows";
}

const COMMON_KEY_LABELS: Record<string, string> = {
  " ": "Space",
  space: "Space",
  arrowup: "Up",
  arrowdown: "Down",
  arrowleft: "Left",
  arrowright: "Right",
  escape: "Esc",
  backspace: "Backspace",
  enter: "Enter",
  tab: "Tab",
  delete: "Delete",
  insert: "Insert",
  home: "Home",
  end: "End",
  pageup: "PageUp",
  pagedown: "PageDown",
};

const MAC_MODIFIER_LABELS: Record<string, string> = {
  control: "Ctrl",
  ctrl: "Ctrl",
  shift: "Shift",
  alt: "Option",
  option: "Option",
  meta: "Cmd",
  cmd: "Cmd",
  win: "Cmd",
  command: "Cmd",
};

const WINDOWS_MODIFIER_LABELS: Record<string, string> = {
  control: "Ctrl",
  ctrl: "Ctrl",
  shift: "Shift",
  alt: "Alt",
  option: "Alt",
  meta: "Win",
  cmd: "Win",
  win: "Win",
  command: "Win",
};

/**
 * Display form of one key name for the given platform (`meta` → `Cmd` on macOS, `Win` on
 * Windows; `alt` → `Option` on macOS; single characters are upper-cased).
 *
 * @param key - A single key name as stored in settings (e.g. `"ctrl"`, `"v"`, `"F9"`).
 * @param platform - Platform whose key names should be shown.
 * @returns The human-readable key label.
 */
export function keyDisplayLabel(key: string, platform: DesktopPlatform = detectPlatform()): string {
  if (key === " ") return "Space";
  const lower = key.trim().toLowerCase();
  if (lower === "") return "";
  const modifiers = platform === "macos" ? MAC_MODIFIER_LABELS : WINDOWS_MODIFIER_LABELS;
  const label = modifiers[lower] ?? COMMON_KEY_LABELS[lower];
  if (label !== undefined) return label;
  return lower.length === 1 ? lower.toUpperCase() : lower.charAt(0).toUpperCase() + lower.slice(1);
}

/**
 * Split a hotkey combination into platform-aware display labels.
 *
 * @param combination - Stored hotkey combination such as `"alt+space"` or `"Ctrl+Shift+R"`.
 * @param platform - Platform whose key names should be shown.
 * @returns One label per key, e.g. `["Option", "Space"]`.
 */
export function hotkeyLabels(
  combination: string,
  platform: DesktopPlatform = detectPlatform(),
): string[] {
  return combination
    .split("+")
    .map((key) => key.trim())
    .filter((key) => key !== "")
    .map((key) => keyDisplayLabel(key, platform));
}

/**
 * Format a hotkey combination for inline text, e.g. `"alt+space"` → `"Option + Space"`.
 *
 * @param combination - Stored hotkey combination.
 * @param platform - Platform whose key names should be shown.
 * @returns The display string joining key labels with `" + "`.
 */
export function formatHotkeyLabel(
  combination: string,
  platform: DesktopPlatform = detectPlatform(),
): string {
  return hotkeyLabels(combination, platform).join(" + ");
}
