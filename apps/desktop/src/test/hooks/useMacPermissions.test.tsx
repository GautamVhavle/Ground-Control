/**
 * Unit tests for useMacPermissions - native Tauri status, backend status, prompt and restart.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

const mockInvoke = vi.fn<(command: string, args?: Record<string, unknown>) => Promise<unknown>>();
const mockIsTauri = vi.fn<() => boolean>();
const mockIsMacOS = vi.fn<() => boolean>();
const mockFetchPermissions = vi.fn();
const mockReloadHotkeys = vi.fn();

vi.mock("@tauri-apps/api/core", () => ({
  invoke: (command: string, args?: Record<string, unknown>) => mockInvoke(command, args),
  isTauri: () => mockIsTauri(),
}));
vi.mock("@/lib/platform", () => ({ isMacOS: () => mockIsMacOS() }));
vi.mock("@/services/http", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/http")>()),
  fetchPermissions: () => mockFetchPermissions(),
  reloadHotkeys: () => mockReloadHotkeys(),
}));

import { useMacPermissions } from "@/hooks/useMacPermissions";
import { useConnectionStore } from "@/stores/connection";

function wrapper({ children }: { children: ReactNode }): React.JSX.Element {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

const backendStatus = { platform: "macos", accessibility: false, screen_recording: false, microphone: null };

afterEach(cleanup);

beforeEach(() => {
  vi.clearAllMocks();
  mockIsMacOS.mockReturnValue(true);
  mockIsTauri.mockReturnValue(true);
  mockFetchPermissions.mockResolvedValue(backendStatus);
  mockReloadHotkeys.mockResolvedValue({ reloaded: true });
  useConnectionStore.setState({ status: "connected", backendUrl: "http://127.0.0.1:8741" });
});

describe("useMacPermissions", () => {
  it("uses the native app status and reports when a restart is required", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: true,
      screen_recording: false,
      microphone: true,
    });

    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    await waitFor(() => expect(result.current.status?.accessibility).toBe(true));
    expect(result.current.status?.screen_recording).toBe(false);
    expect(result.current.status?.microphone).toBe(true);
    expect(result.current.restartRequired).toBe(true);
    expect(mockInvoke).toHaveBeenCalledWith("mac_permission_status", undefined);
  });

  it("reports a not-requested Microphone as null", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: false,
      screen_recording: false,
      microphone: null,
    });

    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.status?.microphone).toBeNull();
  });

  it("recognises a fresh Accessibility grant when the cached AX probe is still false", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: false,
      post_events: true,
      input_monitoring: true,
      screen_recording: false,
      microphone: true,
    });
    mockFetchPermissions.mockResolvedValue({
      ...backendStatus,
      accessibility: false,
      post_events: true,
      input_monitoring: true,
    });

    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    await waitFor(() => expect(result.current.status?.accessibility).toBe(true));
    expect(result.current.pasteAvailable).toBe(true);
    expect(result.current.restartRequired).toBe(true);
  });

  it("clears restartRequired once the backend also reports Accessibility", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: true,
      screen_recording: false,
      microphone: false,
    });
    mockFetchPermissions.mockResolvedValue({ ...backendStatus, accessibility: true });

    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    await waitFor(() => expect(result.current.status?.accessibility).toBe(true));
    expect(result.current.restartRequired).toBe(false);
  });

  it("requests a permission prompt and re-checks status", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: false,
      screen_recording: false,
      microphone: null,
    });
    const { result } = renderHook(() => useMacPermissions(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    mockInvoke.mockClear();

    await act(() => result.current.requestPermission("screen_recording"));

    await waitFor(() =>
      expect(mockInvoke).toHaveBeenCalledWith("request_mac_permission", {
        pane: "screen_recording",
      }),
    );
    await waitFor(() => expect(mockInvoke).toHaveBeenCalledWith("mac_permission_status", undefined));
  });

  it("reloads the backend hotkey listener on recheck when Accessibility is granted", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: true,
      screen_recording: false,
      microphone: true,
    });
    const { result } = renderHook(() => useMacPermissions(), { wrapper });
    await waitFor(() => expect(result.current.status?.accessibility).toBe(true));
    await waitFor(() => expect(result.current.isChecking).toBe(false));
    mockFetchPermissions.mockResolvedValueOnce({ ...backendStatus, accessibility: true, hotkey_listener_active: false });
    mockFetchPermissions.mockResolvedValue({ ...backendStatus, accessibility: true, hotkey_listener_active: true });
    mockFetchPermissions.mockClear();

    await act(() => result.current.refresh());

    await waitFor(() => expect(mockReloadHotkeys).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(mockFetchPermissions).toHaveBeenCalled());
    expect(mockFetchPermissions.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("does not reload the hotkey listener when Accessibility is not granted", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: false,
      screen_recording: false,
      microphone: null,
    });
    const { result } = renderHook(() => useMacPermissions(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    await act(() => result.current.refresh());

    await waitFor(() => expect(mockFetchPermissions.mock.calls.length).toBeGreaterThanOrEqual(2));
    expect(mockReloadHotkeys).not.toHaveBeenCalled();
  });

  it("refreshes on return from System Settings without restarting a working listener", async () => {
    mockInvoke.mockResolvedValue({ accessibility: true, microphone: false, input_monitoring: false, screen_recording: false });
    mockFetchPermissions.mockResolvedValue({ ...backendStatus, accessibility: true, hotkey_listener_active: true });
    const { result } = renderHook(() => useMacPermissions(), { wrapper });
    await waitFor(() => expect(result.current.isChecking).toBe(false));
    mockInvoke.mockResolvedValue({ accessibility: true, microphone: true, input_monitoring: true, screen_recording: false });
    act(() => window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(result.current.status?.microphone).toBe(true));
    expect(result.current.status?.input_monitoring).toBe(true);
    expect(mockReloadHotkeys).not.toHaveBeenCalled();
  });

  it("restarts the app through the Tauri command", () => {
    mockInvoke.mockResolvedValue({
      accessibility: false,
      screen_recording: false,
      microphone: null,
    });
    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    act(() => result.current.restartApp());

    expect(mockInvoke).toHaveBeenCalledWith("restart_app", undefined);
  });

  it("falls back to the backend status outside Tauri", async () => {
    mockIsTauri.mockReturnValue(false);
    mockFetchPermissions.mockResolvedValue({ ...backendStatus, screen_recording: true });

    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    await waitFor(() => expect(result.current.status?.screen_recording).toBe(true));
    expect(result.current.restartRequired).toBe(false);
    expect(mockInvoke).not.toHaveBeenCalledWith("mac_permission_status", undefined);
  });

  it("requests the microphone prompt through the native command", async () => {
    mockInvoke.mockResolvedValue({
      accessibility: true,
      screen_recording: true,
      microphone: null,
    });
    const { result } = renderHook(() => useMacPermissions(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    mockInvoke.mockClear();

    await act(() => result.current.requestPermission("microphone"));

    await waitFor(() =>
      expect(mockInvoke).toHaveBeenCalledWith("request_mac_permission", { pane: "microphone" }),
    );
    await waitFor(() => expect(mockInvoke).toHaveBeenCalledWith("mac_permission_status", undefined));
  });

  it("keeps an unknown native status separate from a denied grant", async () => {
    mockInvoke.mockRejectedValue(new Error("Native probe failed"));
    const { result } = renderHook(() => useMacPermissions(), { wrapper });
    await waitFor(() => expect(result.current.failed).toBe(true));
    expect(result.current.status).toBeNull();
  });

  it("makes no requests off macOS", () => {
    mockIsMacOS.mockReturnValue(false);

    const { result } = renderHook(() => useMacPermissions(), { wrapper });

    expect(result.current.isMac).toBe(false);
    expect(result.current.status).toBeNull();
    expect(mockFetchPermissions).not.toHaveBeenCalled();
    expect(mockInvoke).not.toHaveBeenCalled();
  });
});
