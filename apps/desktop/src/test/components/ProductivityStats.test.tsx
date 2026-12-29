/**
 * Unit tests for ProductivityStats - settings are not polled; saving the rate invalidates settings.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ProductivityStats } from "@/components/ProductivityStats";
import { useProductivityStore } from "@/stores/productivity";
import type { HistoryStats } from "@/types/api";

const mockUseQuery = vi.fn();
const mockUseMutation = vi.fn();
const invalidateQueries = vi.fn();

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
  useMutation: (...args: unknown[]) => mockUseMutation(...args) as unknown,
  useQueryClient: () => ({ invalidateQueries }),
}));

vi.mock("framer-motion", () => ({
  m: {
    div: ({ children, className }: { children?: import("react").ReactNode; className?: string }) => (
      <div className={className}>{children}</div>
    ),
  },
}));

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector?: (s: { backendUrl: string }) => unknown) => {
    const state = { backendUrl: "http://127.0.0.1:8741" };
    return selector ? selector(state) : state;
  }),
}));

vi.mock("@/services/http", () => ({ fetchSettings: vi.fn(), patchSettings: vi.fn() }));
vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

const mutate = vi.fn();
const onRetry = vi.fn();

const STATS: HistoryStats = {
  total_count: 1234,
  total_audio_duration_ms: 600000,
  average_latency_ms: 300,
  total_word_count: 12000,
};

function renderStats(
  overrides: Partial<{ stats: HistoryStats; isLoading: boolean; isError: boolean }> = {},
): void {
  render(
    <ProductivityStats
      stats={overrides.stats}
      isLoading={overrides.isLoading ?? false}
      isError={overrides.isError ?? false}
      onRetry={onRetry}
    />,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  useProductivityStore.setState({ hourlyRate: 50 });
  mockUseQuery.mockReturnValue({ data: undefined });
  mockUseMutation.mockReturnValue({ mutate, isPending: false });
});

describe("ProductivityStats", () => {
  it("renders the heading", () => {
    renderStats();
    expect(screen.getByText("Your Productivity Impact")).toBeInTheDocument();
  });

  it("does not poll the settings query", () => {
    renderStats();
    const opts = mockUseQuery.mock.calls[0]?.[0] as { queryKey: string[]; refetchInterval?: unknown };
    expect(opts.queryKey[0]).toBe("settings");
    expect(opts.refetchInterval).toBeUndefined();
  });

  it("invalidates settings after the rate is saved", () => {
    renderStats();
    const mutationOpts = mockUseMutation.mock.calls[0]?.[0] as {
      onSuccess: (data: unknown, rate: number) => void;
    };
    mutationOpts.onSuccess(undefined, 75);
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["settings"] });
  });

  it("saves a valid rate through the mutation", () => {
    renderStats();
    const input = screen.getByLabelText("Hourly rate");
    fireEvent.change(input, { target: { value: "80" } });
    fireEvent.click(screen.getByRole("button", { name: "Set" }));
    expect(mutate).toHaveBeenCalledWith(80);
  });

  it("renders values from the stats query", () => {
    renderStats({ stats: STATS });
    expect(screen.getByText((1234).toLocaleString())).toBeInTheDocument();
    expect(screen.getByText((12000).toLocaleString())).toBeInTheDocument();
    // 12000 words at the default $50 rate: (12000/40 - 12000/120) / 60 = 3.3h, $167.
    expect(screen.getAllByText("3.3h").length).toBeGreaterThan(0);
    expect(screen.getAllByText("$167").length).toBeGreaterThan(0);
  });

  it("shows the empty call to action when there are no words", () => {
    renderStats({ stats: { ...STATS, total_count: 0, total_word_count: 0 } });
    expect(
      screen.getByText("Start recording to see your time and productivity savings"),
    ).toBeInTheDocument();
  });

  it("shows skeletons instead of values while loading", () => {
    renderStats({ isLoading: true });
    expect(screen.getByRole("status", { name: "Loading Transcriptions" })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Loading Words spoken" })).toBeInTheDocument();
    expect(screen.queryByText("Start recording to see your time and productivity savings")).toBeNull();
  });

  it("does not show skeletons once stats are loaded", () => {
    renderStats({ stats: STATS, isLoading: true });
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows an error with a retry action when the stats request fails", () => {
    renderStats({ isError: true });
    expect(screen.getByRole("alert")).toHaveTextContent("Could not load your productivity data.");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("does not show the error alert on success", () => {
    renderStats({ stats: STATS });
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
