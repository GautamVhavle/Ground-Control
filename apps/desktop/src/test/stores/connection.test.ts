/**
 * Unit tests for the connection Zustand store - state transitions.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useConnectionStore } from "@/stores/connection";
import { WebSocketClient } from "@/services/websocket";

// ---------------------------------------------------------------------------
// Mock WebSocketClient
// ---------------------------------------------------------------------------

const mockStart = vi.fn();
const mockStop = vi.fn();
const mockOnStatus = vi.fn();
const mockOnMessage = vi.fn();

vi.mock("@/services/websocket", () => ({
  WebSocketClient: vi.fn(function FakeWebSocketClient() {
    return {
      start: mockStart,
      stop: mockStop,
      send: vi.fn(),
      onStatus: mockOnStatus.mockReturnValue(() => undefined),
      onMessage: mockOnMessage.mockReturnValue(() => undefined),
    };
  }),
  toWebSocketUrl: (backendUrl: string): string => `mock-ws:${backendUrl}`,
}));

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function resetStore(): void {
  useConnectionStore.setState({
    status: "disconnected",
    backendState: "unknown",
    hasConnected: false,
    backendUrl: "http://127.0.0.1:8741",
    error: null,
    client: null,
  });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  resetStore();
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("useConnectionStore", () => {
  it("starts with an unknown backend state and updates it", () => {
    expect(useConnectionStore.getState().backendState).toBe("unknown");
    act(() => useConnectionStore.getState()._setBackendState("running"));
    expect(useConnectionStore.getState().backendState).toBe("running");
  });

  it("tracks hasConnected: false until the first connect, then sticky across drops", () => {
    expect(useConnectionStore.getState().hasConnected).toBe(false);
    act(() => useConnectionStore.getState()._setStatus("connecting"));
    expect(useConnectionStore.getState().hasConnected).toBe(false);
    act(() => useConnectionStore.getState()._setStatus("connected"));
    expect(useConnectionStore.getState().hasConnected).toBe(true);
    act(() => useConnectionStore.getState()._setStatus("error", "lost"));
    expect(useConnectionStore.getState().hasConnected).toBe(true);
  });

  it("disconnect() resets hasConnected", () => {
    act(() => useConnectionStore.getState()._setStatus("connected"));
    act(() => useConnectionStore.getState().disconnect());
    expect(useConnectionStore.getState().hasConnected).toBe(false);
  });

  it("starts with disconnected status", () => {
    const { result } = renderHook(() => useConnectionStore((s) => s.status));
    expect(result.current).toBe("disconnected");
  });

  it("connect() creates a WebSocketClient and calls start()", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect());
    expect(mockStart).toHaveBeenCalledOnce();
  });

  it("connect() builds the client URL with toWebSocketUrl", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect("http://127.0.0.1:9000"));
    expect(vi.mocked(WebSocketClient)).toHaveBeenCalledWith("mock-ws:http://127.0.0.1:9000");
  });

  it("connect() registers an onStatus handler", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect());
    expect(mockOnStatus).toHaveBeenCalledOnce();
  });

  it("_setStatus updates the status field", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current._setStatus("connected"));
    expect(result.current.status).toBe("connected");
  });

  it("_setStatus sets error to null when not provided", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current._setStatus("error", "Something went wrong"));
    act(() => result.current._setStatus("connected"));
    expect(result.current.error).toBeNull();
  });

  it("disconnect() calls stop() on the client", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect());
    act(() => result.current.disconnect());
    expect(mockStop).toHaveBeenCalledOnce();
  });

  it("disconnect() resets status to disconnected", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect());
    act(() => result.current._setStatus("connected"));
    act(() => result.current.disconnect());
    expect(result.current.status).toBe("disconnected");
  });

  it("disconnect() clears the client reference", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect());
    act(() => result.current.disconnect());
    expect(result.current.client).toBeNull();
  });

  it("connect() with custom URL stores the backendUrl", () => {
    const { result } = renderHook(() => useConnectionStore());
    act(() => result.current.connect("http://127.0.0.1:9000"));
    expect(result.current.backendUrl).toBe("http://127.0.0.1:9000");
  });
});

