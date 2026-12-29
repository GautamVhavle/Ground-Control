/**
 * Unit tests for the useWebSocketMessages hook.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { useConnectionStore } from "@/stores/connection";
import type { WebSocketMessage } from "@/types/api";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

type MessageHandler = (msg: WebSocketMessage) => void;

let capturedHandlers: MessageHandler[] = [];
const mockOnMessage = vi.fn((handler: MessageHandler) => {
  capturedHandlers.push(handler);
  return () => {
    capturedHandlers = capturedHandlers.filter((h) => h !== handler);
  };
});

const fakeClient = {
  start: vi.fn(),
  stop: vi.fn(),
  send: vi.fn(),
  onStatus: vi.fn(() => () => undefined),
  onMessage: mockOnMessage,
};

vi.mock("@/stores/connection", () => {
  const store = {
    status: "connected" as const,
    client: null as typeof fakeClient | null,
    backendUrl: "http://127.0.0.1:8741",
    error: null,
    connect: vi.fn(),
    disconnect: vi.fn(),
    _setStatus: vi.fn(),
  };

  const useConnectionStore = vi.fn(<T>(selector?: (s: typeof store) => T) =>
    selector ? selector(store) : store,
  ) as unknown as typeof import("@/stores/connection").useConnectionStore & {
    _mockStore: typeof store;
  };

  (useConnectionStore as unknown as { _mockStore: typeof store })._mockStore = store;

  return { useConnectionStore };
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function setClient(client: typeof fakeClient | null): void {
  const store = (
    useConnectionStore as unknown as { _mockStore: { client: typeof fakeClient | null } }
  )._mockStore;
  store.client = client;
}

function makeMessage(type: WebSocketMessage["type"]): WebSocketMessage {
  return { type, payload: {} };
}

function emitMessage(msg: WebSocketMessage): void {
  capturedHandlers.forEach((h) => h(msg));
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  capturedHandlers = [];
  setClient(fakeClient);
});

afterEach(() => {
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useWebSocketMessages", () => {
  it("subscribes to the client onMessage when mounted", () => {
    const handler = vi.fn();
    renderHook(() => useWebSocketMessages("ping", handler));
    expect(mockOnMessage).toHaveBeenCalledOnce();
  });

  it("calls the handler for matching message type", () => {
    const handler = vi.fn();
    renderHook(() => useWebSocketMessages("ping", handler));

    act(() => emitMessage(makeMessage("ping")));

    expect(handler).toHaveBeenCalledOnce();
    expect(handler).toHaveBeenCalledWith(expect.objectContaining({ type: "ping" }));
  });

  it("does not call the handler for non-matching message type", () => {
    const handler = vi.fn();
    renderHook(() => useWebSocketMessages("ping", handler));

    act(() => emitMessage(makeMessage("pong")));

    expect(handler).not.toHaveBeenCalled();
  });

  it("wildcard '*' receives all message types", () => {
    const handler = vi.fn();
    renderHook(() => useWebSocketMessages("*", handler));

    act(() => {
      emitMessage(makeMessage("ping"));
      emitMessage(makeMessage("pong"));
      emitMessage(makeMessage("error"));
    });

    expect(handler).toHaveBeenCalledTimes(3);
  });

  it("unsubscribes on unmount", () => {
    const handler = vi.fn();
    const { unmount } = renderHook(() => useWebSocketMessages("ping", handler));
    unmount();

    act(() => emitMessage(makeMessage("ping")));

    expect(handler).not.toHaveBeenCalled();
  });

  it("does not subscribe when client is null", () => {
    setClient(null);
    const handler = vi.fn();
    renderHook(() => useWebSocketMessages("ping", handler));
    expect(mockOnMessage).not.toHaveBeenCalled();
  });

  it("passes the full message object to the handler", () => {
    const handler = vi.fn();
    renderHook(() => useWebSocketMessages("*", handler));

    const msg: WebSocketMessage = { type: "transcription_result", payload: { text: "hello" } };
    act(() => emitMessage(msg));

    expect(handler).toHaveBeenCalledWith(msg);
  });

  it("handles multiple subscribers for the same type independently", () => {
    const h1 = vi.fn();
    const h2 = vi.fn();
    renderHook(() => useWebSocketMessages("ping", h1));
    renderHook(() => useWebSocketMessages("ping", h2));

    act(() => emitMessage(makeMessage("ping")));

    expect(h1).toHaveBeenCalledOnce();
    expect(h2).toHaveBeenCalledOnce();
  });
});
