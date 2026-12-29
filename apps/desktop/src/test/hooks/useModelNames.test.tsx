/**
 * Unit tests for useModelNames (id -> display name map) and formatLatencyMs.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { formatLatencyMs, useModelNames } from "@/hooks/useModelNames";
import { useConnectionStore } from "@/stores/connection";
import type { ModelInfoResponse } from "@/types/api";

const mockFetchModels = vi.fn<(url?: string) => Promise<ModelInfoResponse[]>>();

vi.mock("@/services/http", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/http")>()),
  fetchModels: (url?: string) => mockFetchModels(url),
}));

function wrapper({ children }: { children: ReactNode }): React.JSX.Element {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function makeModel(id: string, name: string): ModelInfoResponse {
  return { id, name, engine: "phonon" } as ModelInfoResponse;
}

beforeEach(() => {
  vi.clearAllMocks();
  useConnectionStore.setState({ status: "connected", backendUrl: "http://127.0.0.1:8741" });
});

describe("useModelNames", () => {
  it("is empty while loading, then maps ids to names", async () => {
    mockFetchModels.mockResolvedValue([
      makeModel("phonon-2", "Phonon-2"),
      makeModel("whisper-small", "Whisper small"),
    ]);

    const { result } = renderHook(() => useModelNames(), { wrapper });

    expect(result.current.size).toBe(0);
    await waitFor(() => expect(result.current.get("phonon-2")).toBe("Phonon-2"));
    expect(result.current.get("whisper-small")).toBe("Whisper small");
    expect(mockFetchModels).toHaveBeenCalledWith("http://127.0.0.1:8741");
  });

  it("stays empty when the request fails", async () => {
    mockFetchModels.mockRejectedValue(new Error("boom"));

    const { result } = renderHook(() => useModelNames(), { wrapper });

    await waitFor(() => expect(mockFetchModels).toHaveBeenCalled());
    expect(result.current.size).toBe(0);
  });

  it("does not fetch without a backend url", () => {
    useConnectionStore.setState({ backendUrl: "" });

    const { result } = renderHook(() => useModelNames(), { wrapper });

    expect(result.current.size).toBe(0);
    expect(mockFetchModels).not.toHaveBeenCalled();
  });
});

describe("formatLatencyMs", () => {
  it.each([
    [118, "118 ms"],
    [0, "0 ms"],
    [999.4, "999 ms"],
    [1000, "1.0 s"],
    [1234, "1.2 s"],
    [999.6, "1.0 s"],
  ])("formats %d ms as %s", (ms, expected) => {
    expect(formatLatencyMs(ms)).toBe(expected);
  });
});
