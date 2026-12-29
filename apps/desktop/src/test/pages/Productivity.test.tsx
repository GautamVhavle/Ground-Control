/**
 * Unit tests for the Productivity page - connection banner and stats query wiring.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { Productivity } from "@/pages/Productivity";
import type { HistoryStats } from "@/types/api";

const refetch = vi.fn();
let queryState: {
  data: HistoryStats | undefined;
  isLoading: boolean;
  isError: boolean;
  refetch: () => void;
};
let connectionStatus = "connected";

vi.mock("@/hooks/useHistoryStats", () => ({ useHistoryStats: () => queryState }));

vi.mock("@/stores/connection", () => ({
  useConnectionStore: (selector: (s: { status: string }) => unknown) =>
    selector({ status: connectionStatus }),
}));

vi.mock("@/components/ProductivityStats", () => ({
  ProductivityStats: (props: {
    stats: HistoryStats | undefined;
    isLoading: boolean;
    isError: boolean;
    onRetry: () => void;
  }) => (
    <div>
      <span>words:{props.stats?.total_word_count ?? "none"}</span>
      <span>loading:{String(props.isLoading)}</span>
      <span>error:{String(props.isError)}</span>
      <button onClick={props.onRetry}>retry</button>
    </div>
  ),
}));

beforeEach(() => {
  vi.clearAllMocks();
  connectionStatus = "connected";
  queryState = { data: undefined, isLoading: false, isError: false, refetch };
});

describe("Productivity page", () => {
  it("passes the stats query result to ProductivityStats", () => {
    queryState = {
      ...queryState,
      data: {
        total_count: 2,
        total_audio_duration_ms: 1000,
        average_latency_ms: 10,
        total_word_count: 17,
      },
    };
    render(<Productivity />);
    expect(screen.getByText("words:17")).toBeInTheDocument();
  });

  it("forwards loading and error flags", () => {
    queryState = { ...queryState, isLoading: true, isError: true };
    render(<Productivity />);
    expect(screen.getByText("loading:true")).toBeInTheDocument();
    expect(screen.getByText("error:true")).toBeInTheDocument();
  });

  it("refetches stats when retry is requested", () => {
    render(<Productivity />);
    fireEvent.click(screen.getByRole("button", { name: "retry" }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("shows a connecting banner while the backend is connecting", () => {
    connectionStatus = "connecting";
    render(<Productivity />);
    expect(screen.getByText("Connecting to backend…")).toBeInTheDocument();
  });

  it("shows a waiting banner when disconnected", () => {
    connectionStatus = "disconnected";
    render(<Productivity />);
    expect(screen.getByText("Waiting for connection to load your history")).toBeInTheDocument();
  });

  it("hides the banner when connected", () => {
    render(<Productivity />);
    expect(screen.queryByText(/Connecting to backend|Waiting for connection/)).toBeNull();
  });
});
