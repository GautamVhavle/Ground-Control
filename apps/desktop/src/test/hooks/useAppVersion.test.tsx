/**
 * Unit tests for useAppVersion - Tauri version with a /api/health fallback.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { useAppVersion } from "@/hooks/useAppVersion";
import { useConnectionStore } from "@/stores/connection";

const mockGetVersion = vi.fn<() => Promise<string>>();
const mockIsTauri = vi.fn<() => boolean>();
const mockFetchHealth = vi.fn<(url?: string) => Promise<{ version: string }>>();

vi.mock("@tauri-apps/api/app", () => ({ getVersion: () => mockGetVersion() }));
vi.mock("@tauri-apps/api/core", () => ({ isTauri: () => mockIsTauri() }));
vi.mock("@/services/http", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/http")>()),
  fetchHealth: (url?: string) => mockFetchHealth(url),
}));

function wrapper({ children }: { children: ReactNode }): React.JSX.Element {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  vi.clearAllMocks();
  useConnectionStore.setState({ status: "connected", backendUrl: "http://127.0.0.1:8741" });
});

describe("useAppVersion", () => {
  it("resolves the version from Tauri when running in the shell", async () => {
    mockIsTauri.mockReturnValue(true);
    mockGetVersion.mockResolvedValue("1.2.3");

    const { result } = renderHook(() => useAppVersion(), { wrapper });

    expect(result.current.isLoading).toBe(true);
    await waitFor(() => expect(result.current.version).toBe("1.2.3"));
    expect(result.current.isLoading).toBe(false);
    expect(mockFetchHealth).not.toHaveBeenCalled();
  });

  it("falls back to the backend health version outside Tauri", async () => {
    mockIsTauri.mockReturnValue(false);
    mockFetchHealth.mockResolvedValue({ version: "4.5.6" });

    const { result } = renderHook(() => useAppVersion(), { wrapper });

    await waitFor(() => expect(result.current.version).toBe("4.5.6"));
    expect(mockFetchHealth).toHaveBeenCalledWith("http://127.0.0.1:8741");
    expect(mockGetVersion).not.toHaveBeenCalled();
  });

  it("waits for a backend connection before using the fallback", () => {
    mockIsTauri.mockReturnValue(false);
    useConnectionStore.setState({ status: "disconnected" });

    const { result } = renderHook(() => useAppVersion(), { wrapper });

    expect(result.current.version).toBeNull();
    expect(result.current.isLoading).toBe(true);
    expect(mockFetchHealth).not.toHaveBeenCalled();
  });

  it("reports null and stops loading when the version cannot be resolved", async () => {
    mockIsTauri.mockReturnValue(true);
    mockGetVersion.mockRejectedValue(new Error("unavailable"));

    const { result } = renderHook(() => useAppVersion(), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.version).toBeNull();
  });
});
