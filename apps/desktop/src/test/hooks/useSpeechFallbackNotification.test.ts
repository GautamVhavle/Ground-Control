/**
 * Unit tests for useSpeechFallbackNotification - fallback loads raise one warning.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook } from "@testing-library/react";

import { useSpeechFallbackNotification } from "@/hooks/useSpeechFallbackNotification";
import type { WebSocketMessage } from "@/types/api";

const mockWarning = vi.fn();
let capturedHandler: ((msg: WebSocketMessage) => void) | null = null;
let modelNames: ReadonlyMap<string, string> = new Map();

vi.mock("@/stores/notifications", () => ({
  notify: { warning: (...args: unknown[]) => mockWarning(...args) as unknown },
}));

vi.mock("@/hooks/useModelNames", () => ({
  useModelNames: () => modelNames,
}));

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: (_type: string, handler: (msg: WebSocketMessage) => void) => {
    capturedHandler = handler;
  },
}));

function emitLoaded(payload: Record<string, unknown>): void {
  capturedHandler?.({ type: "speech_model_loaded", payload });
}

beforeEach(() => {
  vi.clearAllMocks();
  capturedHandler = null;
  modelNames = new Map([["phonon-2", "Phonon-2"]]);
  renderHook(() => useSpeechFallbackNotification());
});

describe("useSpeechFallbackNotification", () => {
  it("pushes a single warning naming the failed and the loaded model", () => {
    emitLoaded({
      model_id: "whisper-small",
      display_name: "Whisper Small",
      fallback_from: "phonon-2",
    });
    expect(mockWarning).toHaveBeenCalledTimes(1);
    expect(mockWarning).toHaveBeenCalledWith(
      "Speech model fallback",
      "Phonon-2 couldn't start, so Whisper Small is in use. See logs.",
    );
  });

  it("falls back to raw ids when display names are unknown", () => {
    emitLoaded({ model_id: "whisper-small", display_name: null, fallback_from: "other-model" });
    expect(mockWarning).toHaveBeenCalledWith(
      "Speech model fallback",
      "other-model couldn't start, so whisper-small is in use. See logs.",
    );
  });

  it("stays silent for a normal load", () => {
    emitLoaded({ model_id: "phonon-2", display_name: "Phonon-2", fallback_from: null });
    expect(mockWarning).not.toHaveBeenCalled();
  });

  it("ignores other event types", () => {
    capturedHandler?.({
      type: "speech_model_error",
      payload: { fallback_from: "phonon-2" },
    });
    expect(mockWarning).not.toHaveBeenCalled();
  });
});
