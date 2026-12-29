/**
 * Unit tests for the History page component.
 */

import { type ReactNode } from "react";
import { describe, expect, it, beforeEach, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { History } from "@/pages/History";
import type { ModelInfoResponse, TranscriptRecord } from "@/types/api";

// ---------------------------------------------------------------------------
// Mocks - framer-motion
// ---------------------------------------------------------------------------

vi.mock("framer-motion", () => ({
  m: {
    div: ({
      children,
      className,
    }: {
      children?: ReactNode;
      className?: string;
      [k: string]: unknown;
    }) => <div className={className}>{children}</div>,
    button: ({
      children,
      className,
      onClick,
    }: {
      children?: ReactNode;
      className?: string;
      onClick?: () => void;
      [k: string]: unknown;
    }) => (
      <button className={className} onClick={onClick}>
        {children}
      </button>
    ),
  },
  AnimatePresence: ({ children }: { children?: ReactNode }) => <>{children}</>,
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
  fetchHistory: vi.fn(),
  fetchModels: vi.fn(),
  updateFavorite: vi.fn(),
  deleteTranscript: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeRecord(overrides: Partial<TranscriptRecord> = {}): TranscriptRecord {
  return {
    id: 1,
    created_at: "2024-01-15T10:30:00",
    language: "en",
    speech_model: "base",
    llm_model: null,
    raw_text: "Hello world",
    corrected_text: null,
    latency_ms: 400,
    stt_latency_ms: null,
    audio_duration_ms: 2000,
    device: "default",
    favorite: false,
    tags: [],
    ...overrides,
  };
}

function makePage(items: TranscriptRecord[]) {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 20,
    total_pages: 1,
  };
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeModel(id: string, name: string): ModelInfoResponse {
  return { id, name, engine: "phonon" } as ModelInfoResponse;
}

function setupQuery(
  items: TranscriptRecord[] = [],
  isLoading = false,
  models: ModelInfoResponse[] = [],
): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) =>
    queryKey[0] === "models"
      ? { data: models, isLoading: false }
      : { data: makePage(items), isLoading },
  );
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false, variables: undefined });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn() });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  setupQuery();
});

describe("History - heading and search bar", () => {
  it("renders the History heading", () => {
    render(<History />);
    expect(screen.getByRole("heading", { name: /history/i })).toBeInTheDocument();
  });

  it("renders the search input", () => {
    render(<History />);
    expect(screen.getByLabelText(/search transcripts/i)).toBeInTheDocument();
  });

  it("renders the Favorites toggle button", () => {
    render(<History />);
    expect(screen.getByRole("button", { name: /favorites/i })).toBeInTheDocument();
  });
});

describe("History - loading state", () => {
  it("shows loading spinner while fetching", () => {
    setupQuery([], true);
    render(<History />);
    expect(screen.getByText(/loading history/i)).toBeInTheDocument();
  });
});

describe("History - empty state", () => {
  it("shows 'No transcripts found' when list is empty", () => {
    render(<History />);
    expect(screen.getByText(/no transcripts found/i)).toBeInTheDocument();
  });
});

describe("History - with data", () => {
  it("renders transcript items", () => {
    setupQuery([makeRecord({ raw_text: "First transcript" })]);
    render(<History />);
    expect(screen.getByText("First transcript")).toBeInTheDocument();
  });

  it("shows total count in subtitle", () => {
    setupQuery([makeRecord()]);
    render(<History />);
    expect(screen.getByText(/1 total/i)).toBeInTheDocument();
  });

  it("shows 'Select a transcript to view details' prompt when nothing is selected", () => {
    setupQuery([makeRecord()]);
    render(<History />);
    expect(screen.getByText(/select a transcript/i)).toBeInTheDocument();
  });

  it("renders multiple transcript items", () => {
    setupQuery([makeRecord({ id: 1, raw_text: "Alpha" }), makeRecord({ id: 2, raw_text: "Beta" })]);
    render(<History />);
    expect(screen.getByText("Alpha")).toBeInTheDocument();
    expect(screen.getByText("Beta")).toBeInTheDocument();
  });
});

describe("History - model and latency", () => {
  it("shows the model display name chip and total latency in the list", () => {
    setupQuery(
      [makeRecord({ speech_model: "phonon-2", latency_ms: 118 })],
      false,
      [makeModel("phonon-2", "Phonon-2")],
    );
    render(<History />);
    expect(screen.getByLabelText("Model: Phonon-2")).toHaveTextContent("Phonon-2");
    expect(screen.getByText("118 ms")).toBeInTheDocument();
  });

  it("falls back to the raw id when the model is not in the registry", () => {
    setupQuery([makeRecord({ speech_model: "small" })]);
    render(<History />);
    expect(screen.getByLabelText("Model: small")).toHaveTextContent("small");
  });

  it("hides the chip for unknown legacy models", () => {
    setupQuery([makeRecord({ speech_model: "unknown" })]);
    render(<History />);
    expect(screen.queryByLabelText(/^model:/i)).not.toBeInTheDocument();
  });

  it("formats latencies of a second or more in seconds", () => {
    setupQuery([makeRecord({ latency_ms: 1234 })]);
    render(<History />);
    expect(screen.getByText("1.2 s")).toBeInTheDocument();
  });

  it("shows total and STT latency in the detail panel when STT latency is present", () => {
    setupQuery([makeRecord({ latency_ms: 400, stt_latency_ms: 118 })]);
    render(<History />);
    fireEvent.click(screen.getByText("Hello world"));
    expect(screen.getByText("400 ms total")).toBeInTheDocument();
    expect(screen.getByText("118 ms speech-to-text")).toBeInTheDocument();
  });

  it("hides the STT latency in the detail panel when it is null", () => {
    setupQuery([makeRecord({ latency_ms: 400, stt_latency_ms: null })]);
    render(<History />);
    fireEvent.click(screen.getByText("Hello world"));
    expect(screen.getByText("400 ms total")).toBeInTheDocument();
    expect(screen.queryByText(/speech-to-text/i)).not.toBeInTheDocument();
  });
});

