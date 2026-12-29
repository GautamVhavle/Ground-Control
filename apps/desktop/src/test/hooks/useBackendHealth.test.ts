/**
 * Unit tests for useBackendHealth - up/down derived from the connection store.
 */

import { beforeEach, describe, expect, it } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { useConnectionStore } from "@/stores/connection";

beforeEach(() => {
  useConnectionStore.setState({ status: "disconnected", backendState: "unknown" });
});

describe("useBackendHealth", () => {
  it("is down while the WebSocket is disconnected", () => {
    const { result } = renderHook(() => useBackendHealth());
    expect(result.current.isUp).toBe(false);
  });

  it("is up when connected and the shell has no objection", () => {
    useConnectionStore.setState({ status: "connected" });
    const { result } = renderHook(() => useBackendHealth());
    expect(result.current.isUp).toBe(true);
  });

  it("is down when the shell reports failed or restarting", () => {
    useConnectionStore.setState({ status: "connected", backendState: "running" });
    const { result } = renderHook(() => useBackendHealth());
    expect(result.current.isUp).toBe(true);

    act(() => useConnectionStore.getState()._setBackendState("restarting"));
    expect(result.current.isUp).toBe(false);
    expect(result.current.state).toBe("restarting");

    act(() => useConnectionStore.getState()._setBackendState("failed"));
    expect(result.current.isUp).toBe(false);
  });
});
