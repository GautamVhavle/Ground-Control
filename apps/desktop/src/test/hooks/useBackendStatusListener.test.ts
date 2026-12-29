/**
 * Unit tests for useBackendStatusListener - Tauri event feeds the connection store.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { useBackendStatusListener } from "@/hooks/useBackendStatusListener";
import { useConnectionStore } from "@/stores/connection";

type StatusHandler = (event: { payload: { state: string } }) => void;

const mockListen = vi.fn();
const mockUnlisten = vi.fn();

vi.mock("@tauri-apps/api/event", () => ({
  listen: (...args: unknown[]) => mockListen(...args) as unknown,
}));

let emit: StatusHandler = () => undefined;

beforeEach(() => {
  vi.clearAllMocks();
  useConnectionStore.setState({ backendState: "unknown" });
  mockListen.mockImplementation((_event: string, handler: StatusHandler) => {
    emit = handler;
    return Promise.resolve(mockUnlisten);
  });
});

describe("useBackendStatusListener", () => {
  it("subscribes to backend-status-changed", async () => {
    renderHook(() => useBackendStatusListener());
    await waitFor(() => expect(mockListen).toHaveBeenCalledTimes(1));
    expect(mockListen.mock.calls[0]?.[0]).toBe("backend-status-changed");
  });

  it("flips the store state when the event arrives", async () => {
    renderHook(() => useBackendStatusListener());
    await waitFor(() => expect(mockListen).toHaveBeenCalled());

    act(() => emit({ payload: { state: "failed" } }));
    expect(useConnectionStore.getState().backendState).toBe("failed");

    act(() => emit({ payload: { state: "running" } }));
    expect(useConnectionStore.getState().backendState).toBe("running");
  });

  it("ignores unknown states", async () => {
    renderHook(() => useBackendStatusListener());
    await waitFor(() => expect(mockListen).toHaveBeenCalled());

    act(() => emit({ payload: { state: "bogus" } }));
    expect(useConnectionStore.getState().backendState).toBe("unknown");
  });

  it("calls onRunning only for the running state", async () => {
    const onRunning = vi.fn();
    renderHook(() => useBackendStatusListener({ onRunning }));
    await waitFor(() => expect(mockListen).toHaveBeenCalled());

    act(() => emit({ payload: { state: "starting" } }));
    expect(onRunning).not.toHaveBeenCalled();
    act(() => emit({ payload: { state: "running" } }));
    expect(onRunning).toHaveBeenCalledTimes(1);
  });

  it("calls onUnavailable when the Tauri API is missing", async () => {
    mockListen.mockRejectedValue(new Error("not in tauri"));
    const onUnavailable = vi.fn();
    renderHook(() => useBackendStatusListener({ onUnavailable }));
    await waitFor(() => expect(onUnavailable).toHaveBeenCalledTimes(1));
  });

  it("unsubscribes on unmount", async () => {
    const { unmount } = renderHook(() => useBackendStatusListener());
    await waitFor(() => expect(mockListen).toHaveBeenCalled());
    await act(async () => {
      await Promise.resolve();
    });
    unmount();
    expect(mockUnlisten).toHaveBeenCalledTimes(1);
  });

  it("unsubscribes immediately when unmounted before listen resolves", async () => {
    let resolveListen: (fn: () => void) => void = () => undefined;
    mockListen.mockImplementation(
      () =>
        new Promise<() => void>((resolve) => {
          resolveListen = resolve;
        }),
    );
    const { unmount } = renderHook(() => useBackendStatusListener());
    unmount();
    await act(async () => {
      resolveListen(mockUnlisten);
      await Promise.resolve();
    });
    expect(mockUnlisten).toHaveBeenCalledTimes(1);
  });
});
