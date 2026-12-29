/**
 * Unit tests for useHistoryStats - query key, fetcher wiring, and enablement.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import { HISTORY_STATS_QUERY_KEY, useHistoryStats } from "@/hooks/useHistoryStats";

const mockUseQuery = vi.fn();
const fetchHistoryStats = vi.fn();
let backendUrl = "http://127.0.0.1:8741";

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
}));

vi.mock("@/services/http", () => ({
  fetchHistoryStats: (...args: unknown[]) => fetchHistoryStats(...args) as unknown,
}));

vi.mock("@/stores/connection", () => ({
  useConnectionStore: (selector: (s: { backendUrl: string }) => unknown) =>
    selector({ backendUrl }),
}));

interface CapturedOptions {
  queryKey: unknown[];
  queryFn: () => unknown;
  enabled: boolean;
}

function capturedOptions(): CapturedOptions {
  return mockUseQuery.mock.calls[0]?.[0] as CapturedOptions;
}

beforeEach(() => {
  vi.clearAllMocks();
  backendUrl = "http://127.0.0.1:8741";
  mockUseQuery.mockReturnValue({ data: undefined });
});

describe("useHistoryStats", () => {
  it("keys the query under the history prefix", () => {
    renderHook(() => useHistoryStats());
    expect(capturedOptions().queryKey).toEqual([...HISTORY_STATS_QUERY_KEY, backendUrl]);
  });

  it("fetches stats from the connected backend", () => {
    renderHook(() => useHistoryStats());
    capturedOptions().queryFn();
    expect(fetchHistoryStats).toHaveBeenCalledWith(backendUrl);
  });

  it("is disabled until a backend URL is known", () => {
    backendUrl = "";
    renderHook(() => useHistoryStats());
    expect(capturedOptions().enabled).toBe(false);
  });

  it("does not poll", () => {
    renderHook(() => useHistoryStats());
    expect(capturedOptions()).not.toHaveProperty("refetchInterval");
  });
});
