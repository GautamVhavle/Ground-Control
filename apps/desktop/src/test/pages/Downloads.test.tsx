/**
 * Unit tests for the Downloads page component.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { Downloads } from "@/pages/Downloads";
import type { DownloadJobResponse, DiskUsageResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Mocks - useWebSocketMessages (no-op - Downloads uses real-time WS updates)
// ---------------------------------------------------------------------------

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: vi.fn(),
}));

// ---------------------------------------------------------------------------
// Mocks - TanStack Query
// ---------------------------------------------------------------------------

const mockUseQuery = vi.fn();
const mockUseMutation = vi.fn();
const mockUseQueryClient = vi.fn();

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
  useMutation: (...args: unknown[]) => mockUseMutation(...args) as unknown,
  useQueryClient: () => mockUseQueryClient() as unknown,
}));

// ---------------------------------------------------------------------------
// Mocks - connection store
// ---------------------------------------------------------------------------

const fakeConnection = {
  status: "connected" as "connected" | "disconnected" | "connecting" | "error",
  backendUrl: "http://127.0.0.1:8741",
};

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector?: (s: typeof fakeConnection) => unknown) =>
    selector ? selector(fakeConnection) : fakeConnection,
  ),
}));

// ---------------------------------------------------------------------------
// Mocks - HTTP services and notifications
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchModels: vi.fn(),
  fetchDownloads: vi.fn(),
  fetchDiskUsage: vi.fn(),
  pauseDownload: vi.fn(),
  resumeDownload: vi.fn(),
  cancelDownload: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeJob(overrides: Partial<DownloadJobResponse> = {}): DownloadJobResponse {
  return {
    id: "job-1",
    url: "https://example.com/model.bin",
    filename: "model.bin",
    state: "downloading",
    total_bytes: 148_000_000,
    downloaded_bytes: 74_000_000,
    progress: 0.5,
    error_message: null,
    model_id: null,
    ...overrides,
  };
}

const BASE_DISK_USAGE: DiskUsageResponse = {
  used_bytes: 500_000_000,
  model_dir: "/models",
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function setupQueries({
  downloads = [] as DownloadJobResponse[],
  diskUsage = BASE_DISK_USAGE,
  isLoading = false,
}: {
  downloads?: DownloadJobResponse[];
  diskUsage?: DiskUsageResponse | null;
  isLoading?: boolean;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "downloads") return { data: downloads, isLoading };
    if (queryKey[0] === "disk-usage") return { data: diskUsage, isLoading: false };
    return { data: undefined, isLoading: false };
  });
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false, variables: undefined });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn() });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  setupQueries();
});

describe("Downloads - heading", () => {
  it("renders the Downloads heading", () => {
    render(<Downloads />);
    expect(screen.getByRole("heading", { name: /downloads/i })).toBeInTheDocument();
  });
});

describe("Downloads - loading state", () => {
  it("shows loading spinner while fetching", () => {
    setupQueries({ isLoading: true });
    render(<Downloads />);
    expect(screen.getByText(/loading downloads/i)).toBeInTheDocument();
  });

  it("hides active/history sections while loading", () => {
    setupQueries({ isLoading: true });
    render(<Downloads />);
    expect(screen.queryByText(/no active downloads/i)).not.toBeInTheDocument();
  });
});

describe("Downloads - empty state", () => {
  it("shows 'No active downloads' when queue is empty", () => {
    setupQueries({ downloads: [] });
    render(<Downloads />);
    expect(screen.getByText(/no active downloads/i)).toBeInTheDocument();
  });

  it("shows Active section header with count zero", () => {
    setupQueries({ downloads: [] });
    render(<Downloads />);
    expect(screen.getByText(/active \(0\)/i)).toBeInTheDocument();
  });

  it("does not show History section when there are no completed jobs", () => {
    setupQueries({ downloads: [] });
    render(<Downloads />);
    expect(screen.queryByRole("heading", { name: /history/i })).not.toBeInTheDocument();
  });
});

describe("Downloads - with active downloads", () => {
  it("renders a download job filename", () => {
    setupQueries({ downloads: [makeJob({ filename: "whisper-base.bin" })] });
    render(<Downloads />);
    expect(screen.getByText("whisper-base.bin")).toBeInTheDocument();
  });

  it("renders Downloading state badge for an active job", () => {
    setupQueries({ downloads: [makeJob({ state: "downloading" })] });
    render(<Downloads />);
    expect(screen.getByText("Downloading")).toBeInTheDocument();
  });

  it("renders Paused state badge", () => {
    setupQueries({ downloads: [makeJob({ state: "paused" })] });
    render(<Downloads />);
    expect(screen.getByText("Paused")).toBeInTheDocument();
  });

  it("renders pause button for a downloading job", () => {
    setupQueries({ downloads: [makeJob({ state: "downloading" })] });
    render(<Downloads />);
    expect(screen.getByRole("button", { name: /pause/i })).toBeInTheDocument();
  });

  it("renders resume button for a paused job", () => {
    setupQueries({ downloads: [makeJob({ state: "paused" })] });
    render(<Downloads />);
    expect(screen.getByRole("button", { name: /resume/i })).toBeInTheDocument();
  });

  it("renders cancel button for an active job", () => {
    setupQueries({ downloads: [makeJob({ state: "downloading" })] });
    render(<Downloads />);
    expect(screen.getByRole("button", { name: /cancel/i })).toBeInTheDocument();
  });

  it("shows active count in section header", () => {
    setupQueries({ downloads: [makeJob({ state: "downloading" })] });
    render(<Downloads />);
    expect(screen.getByText(/active \(1\)/i)).toBeInTheDocument();
  });
});

describe("Downloads - history section", () => {
  it("shows History section when completed jobs exist", () => {
    setupQueries({
      downloads: [makeJob({ state: "completed", filename: "done.bin" })],
    });
    render(<Downloads />);
    expect(screen.getByRole("heading", { name: /history/i })).toBeInTheDocument();
    expect(screen.getByText("Completed")).toBeInTheDocument();
  });

  it("shows failed job in history", () => {
    setupQueries({
      downloads: [makeJob({ state: "failed", filename: "broken.bin" })],
    });
    render(<Downloads />);
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });
});

describe("Downloads - disk usage", () => {
  it("shows disk usage when available", () => {
    setupQueries({ diskUsage: { used_bytes: 500_000_000, model_dir: "/models" } });
    render(<Downloads />);
    // 500 MB formatted - 476.8 MB
    expect(screen.getByText(/used/i)).toBeInTheDocument();
  });

  it("does not show disk usage when null", () => {
    setupQueries({ diskUsage: null });
    render(<Downloads />);
    expect(screen.queryByText(/used/i)).not.toBeInTheDocument();
  });
});

