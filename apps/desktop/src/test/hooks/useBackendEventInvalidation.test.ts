/**
 * Unit tests for useBackendEventInvalidation - WS events invalidate cached queries.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import { useBackendEventInvalidation } from "@/hooks/useBackendEventInvalidation";
import { HISTORY_STATS_QUERY_KEY } from "@/hooks/useHistoryStats";
import type { WebSocketMessage } from "@/types/api";

const invalidateQueries = vi.fn();
let capturedHandler: ((msg: WebSocketMessage) => void) | null = null;

vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({ invalidateQueries }),
}));

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: (_type: string, handler: (msg: WebSocketMessage) => void) => {
    capturedHandler = handler;
  },
}));

function send(type: WebSocketMessage["type"]): void {
  capturedHandler?.({ type, payload: {}, timestamp: "" } as WebSocketMessage);
}

function invalidatedKeys(): string[] {
  return invalidateQueries.mock.calls.map(
    (c) => (c[0] as { queryKey: string[] }).queryKey[0] ?? "",
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  capturedHandler = null;
  renderHook(() => useBackendEventInvalidation());
});

describe("useBackendEventInvalidation", () => {
  it("invalidates history queries on transcription_result", () => {
    send("transcription_result");
    expect(invalidatedKeys()).toEqual(["history"]);
  });

  it("invalidates with a prefix that matches the history stats query key", () => {
    send("transcription_result");
    const filters = invalidateQueries.mock.calls[0]?.[0] as { queryKey: string[] };
    expect(HISTORY_STATS_QUERY_KEY.slice(0, filters.queryKey.length)).toEqual(filters.queryKey);
  });

  it.each([
    "speech_model_loading",
    "speech_model_loaded",
    "speech_model_error",
    "speech_model_unloaded",
  ] as const)("invalidates speech-status on %s", (type) => {
    send(type);
    expect(invalidatedKeys()).toEqual(["speech-status"]);
  });

  it("ignores unrelated events", () => {
    send("vad_result");
    expect(invalidateQueries).not.toHaveBeenCalled();
  });
});
