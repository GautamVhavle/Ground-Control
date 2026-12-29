/**
 * Shared, non-visual helpers for the Voice Agent components (labels and error text).
 *
 * Kept separate from the `.tsx` components so those files only export components
 * (React Fast Refresh requirement).
 */

import { keyDisplayLabel } from "@/lib/platform";
import type { VoiceEngineState } from "@/types/api";

/** Visual tone of a status chip. */
export type ChipTone = "ok" | "busy" | "neutral" | "warn" | "bad";

/**
 * Human label for the voice engine lifecycle state.
 *
 * @param state - Engine state from the Voice Agent store (`null` before the first status).
 * @returns Short user-facing label.
 */
export function engineStateLabel(state: VoiceEngineState | null): string {
  switch (state) {
    case "ready":
      return "Voice ready";
    case "loading":
      return "Loading voice…";
    case "unavailable":
      return "Voice not installed";
    case "error":
      return "Voice unavailable";
    case "stopped":
    case null:
      return "Voice idle";
  }
}

/**
 * Chip tone for the voice engine lifecycle state.
 *
 * @param state - Engine state from the Voice Agent store.
 * @returns The tone used to colour the status chip.
 */
export function engineStateTone(state: VoiceEngineState | null): ChipTone {
  switch (state) {
    case "ready":
      return "ok";
    case "loading":
      return "busy";
    case "unavailable":
      return "warn";
    case "error":
      return "bad";
    case "stopped":
    case null:
      return "neutral";
  }
}

/**
 * Turn an unknown thrown value into a short user-facing message.
 *
 * @param error - Anything caught from a failed request.
 * @returns The error message, or a generic fallback.
 */
export function describeError(error: unknown): string {
  return error instanceof Error && error.message ? error.message : "Something unexpected happened.";
}

const FENCE_LINE = /^\s{0,3}(```|~~~)/;
const HEADING_LINE = /^\s{0,3}#{1,6}(?:\s+|$)/;
const HEADING_CLOSER = /\s+#+\s*$/;
const RULE_LINE = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/;
const BLOCKQUOTE_PREFIX = /^\s{0,3}(?:>\s?)+/;
const LIST_MARKER = /^\s*(?:[-*+•]|\d{1,3}[.)])(?:\s+|$)/;
const TASK_BOX = /^\[[ xX]\]\s+/;
const TABLE_RULE_LINE = /^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const TABLE_LINE = /^\s*\|.*\|?\s*$/;

/** Shorten a URL to its host (plus an ellipsis when there is a path). */
function shortenUrl(url: string): string {
  const match = /^https?:\/\/(?:www\.)?([^/\s?#]*)(.*)$/i.exec(url);
  if (!match) return url;
  const host = match[1] ?? "";
  const rest = match[2] ?? "";
  if (host === "") return "";
  return rest.replace(/^[/?#]*$/, "") === "" ? host : `${host}/…`;
}

/** Strip inline markdown from one already block-cleaned line. */
function stripInline(input: string): string {
  let line = input;

  // Escaped markdown characters are literal: hide them from the passes below.
  const escaped: string[] = [];
  line = line.replace(/\\([\\`*_{}[\]()#+\-.!|>~<])/g, (_m, ch: string) => {
    escaped.push(ch);
    return `\uE000${escaped.length - 1}\uE001`;
  });

  // Links and images: keep the label. Then the unfinished forms a stream can end on.
  line = line.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1");
  line = line.replace(/!?\[([^\]]*)\]\([^)]*$/, "$1");
  line = line.replace(/\[([^\]]*)\]\[[^\]]*\]/g, "$1");
  line = line.replace(/\[([^\]]*)\]/g, "$1");
  line = line.replace(/\[([^\]]*)$/, "$1");

  // Autolinks and bare URLs (a trailing sentence punctuation mark is not part of the URL).
  line = line.replace(/<(https?:\/\/[^>\s]*)>?/gi, "$1");
  line = line.replace(/https?:\/\/[^\s<>()\]]*/gi, (url) => {
    const trailing = /[.,;:!?'"]+$/.exec(url)?.[0] ?? "";
    return shortenUrl(url.slice(0, url.length - trailing.length)) + trailing;
  });

  // Inline code, HTML tags, strikethrough.
  line = line.replace(/`+/g, "");
  line = line.replace(/<\/?[a-zA-Z][^<>]*>/g, "");
  line = line.replace(/~~/g, "");

  // Emphasis: delimiters touching text. A lone "*" between spaces ("2 * 3") is kept.
  line = line.replace(/\*+(?=\S)|(?<=\S)\*+/g, "");
  line = line.replace(/(^|\W)_+(?=\S)/g, "$1").replace(/(?<=\S)_+(?=\W|$)/g, "");

  line = line.replace(/\uE000(\d+)\uE001/g, (_m, index: string) => escaped[Number(index)] ?? "");
  return line.replace(/[ \t]+/g, " ").trim();
}

/**
 * Turn (possibly partial) LLM markdown into plain text fit for captions.
 *
 * The backend streams the raw answer, so the input may end mid-construct: an unclosed
 * `**`, a half-typed link, an open code fence. None of those may leak markup. Block
 * structure is kept as line breaks (headings, list items and paragraphs each get their
 * own line, blank lines are collapsed), fenced code becomes "(code)", links keep their
 * label and bare URLs are shortened to their host.
 *
 * @param markdown - Raw answer text, complete or still streaming.
 * @returns Plain text with `\n` line breaks and no markdown syntax.
 */
export function toPlainSpeechText(markdown: string): string {
  const lines = markdown.replace(/\r\n?/g, "\n").split("\n");
  const out: string[] = [];
  let inFence = false;

  for (const raw of lines) {
    if (FENCE_LINE.test(raw)) {
      if (!inFence) out.push("(code)");
      inFence = !inFence;
      continue;
    }
    if (inFence) continue;

    if (RULE_LINE.test(raw) || TABLE_RULE_LINE.test(raw)) {
      out.push("");
      continue;
    }

    let line = raw;
    line = line.replace(BLOCKQUOTE_PREFIX, "");
    if (HEADING_LINE.test(line)) {
      line = line.replace(HEADING_LINE, "").replace(HEADING_CLOSER, "");
    } else {
      line = line.replace(LIST_MARKER, "").replace(TASK_BOX, "");
    }
    if (TABLE_LINE.test(line) && line.includes("|")) {
      line = line
        .split("|")
        .map((cell) => cell.trim())
        .filter((cell) => cell !== "")
        .join(", ");
    }
    out.push(stripInline(line));
  }

  return out
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/**
 * Split a hotkey label such as "Ctrl+Alt+V" into its individual keys for keycap rendering.
 *
 * @param label - Human label of a key combination.
 * @returns The trimmed, non-empty keys in order (an empty array for a blank label).
 */
export function splitHotkey(label: string): string[] {
  return label
    .split("+")
    .map((key) => key.trim())
    .filter((key) => key !== "");
}

/**
 * Display form of one key for a keycap: "ctrl" → "Ctrl", "v" → "V", "F9" stays "F9".
 * On macOS `alt` renders as `Option` and `win`/`meta` as `Cmd`.
 *
 * @param key - A single key name as stored in the settings.
 * @returns The platform-aware key label.
 */
export function formatKeycap(key: string): string {
  return keyDisplayLabel(key);
}

/** Tailwind classes for each chip tone (semantic tokens only). */
export const CHIP_TONE_CLASSES: Record<ChipTone, string> = {
  ok: "border-agent-mint/30 bg-agent-mint/10 text-agent-mint",
  busy: "border-agent-cyan/30 bg-agent-cyan/10 text-agent-cyan",
  neutral: "border-border bg-muted/60 text-muted-foreground",
  warn: "border-agent-amber/30 bg-agent-amber/10 text-agent-amber",
  bad: "border-destructive/30 bg-destructive/10 text-destructive",
};
