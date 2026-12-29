/**
 * Unit tests for the Developer page component.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Developer } from "@/pages/Developer";
import type { HealthResponse, SettingsResponse } from "@/types/api";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";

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
  backendState: "running" as string,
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
  fetchHealth: vi.fn(),
  fetchSettings: vi.fn(),
  patchSettings: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_HEALTH: HealthResponse = {
  status: "ok",
  version: "0.2.0",
  uptime_seconds: 120,
  modules: ["speech", "database"],
};

const BASE_SETTINGS: SettingsResponse = {
  general: { start_on_login: false, start_minimized: false, onboarding_completed: true, hourly_rate: 50 },
  speech: { active_model_id: null, language: "en", vad_enabled: true, vad_sensitivity: 0.5, streaming_transcription: false },
  llm: {
    enabled: false,
    provider: "ollama",
    active_model_id: null,
    prompt_template: "{text}",
    temperature: 0.3,
    max_tokens: 1024,
    api_base_url: null,
    api_model_name: null,
    api_key: null,
    azure_endpoint: null,
    azure_deployment_name: null,
    azure_api_version: "",
    translation_enabled: false,
    translation_language: "de",
  },
  corrections: {
    enabled: true,
    model_id: null,
    temperature: 0.0,
    max_tokens: 1024,
  },
  audio: {
    device_id: null,
    output_device_id: null,
    sample_rate: 16000,
    gain: 1.0,
    noise_suppression: false,
    whisper_mode: false,
  },
  clipboard: { auto_copy: true, auto_paste: false, paste_delay_ms: 50 },
  downloads: { custom_model_dir: null, max_concurrent_downloads: 2 },
  advanced: { gpu_enabled: false, cpu_threads: 4, log_level: "INFO" },
  hotkeys: { record_combination: "Ctrl+Shift+R", cancel_combination: null },
  updates: { auto_check: true, dismissed_version: null },
  voice_agent: VOICE_AGENT_SETTINGS_FIXTURE,
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const mockRefetchHealth = vi.fn();

function setupQueries({
  health = BASE_HEALTH,
  settings = BASE_SETTINGS,
  isLoading = false,
}: {
  health?: HealthResponse | null;
  settings?: SettingsResponse | null;
  isLoading?: boolean;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "health") {
      return { data: health, isLoading, isFetching: false, refetch: mockRefetchHealth };
    }
    if (queryKey[0] === "settings") return { data: settings, isLoading };
    return { data: undefined, isLoading: false };
  });
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn(), setQueryData: vi.fn() });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  fakeConnection.status = "connected";
  fakeConnection.backendState = "running";
  setupQueries();
});

describe("Developer - static content", () => {
  it("renders the Developer heading", () => {
    render(<Developer />);
    expect(screen.getByRole("heading", { name: /developer/i })).toBeInTheDocument();
  });

  it("renders System Information card", () => {
    render(<Developer />);
    expect(screen.getByText("System Information")).toBeInTheDocument();
  });

  it("renders Debug Controls card", () => {
    render(<Developer />);
    expect(screen.getByText("Debug Controls")).toBeInTheDocument();
  });
});

describe("Developer - health data", () => {
  it("shows backend version", () => {
    render(<Developer />);
    expect(screen.getByText("0.2.0")).toBeInTheDocument();
  });

  it("shows uptime in seconds", () => {
    render(<Developer />);
    expect(screen.getByText("120s")).toBeInTheDocument();
  });

  it("shows health status badge", () => {
    render(<Developer />);
    expect(screen.getByText("ok")).toBeInTheDocument();
  });

  it("shows backend URL", () => {
    render(<Developer />);
    expect(screen.getByText("http://127.0.0.1:8741")).toBeInTheDocument();
  });

  it("shows loaded module badges", () => {
    render(<Developer />);
    expect(screen.getByText("speech")).toBeInTheDocument();
    expect(screen.getByText("database")).toBeInTheDocument();
  });

  it("does not show health details when health is null", () => {
    setupQueries({ health: null });
    render(<Developer />);
    expect(screen.queryByText("Backend version")).not.toBeInTheDocument();
  });
});

describe("Developer - health is not polled", () => {
  it("fetches health once without a refetch interval", () => {
    render(<Developer />);
    const calls = mockUseQuery.mock.calls as [
      { queryKey: string[]; refetchInterval?: unknown; staleTime?: number },
    ][];
    const healthOpts = calls.find(([opts]) => opts.queryKey[0] === "health")?.[0];
    expect(healthOpts).toBeDefined();
    expect(healthOpts?.refetchInterval).toBeUndefined();
    expect(healthOpts?.staleTime).toBe(0);
  });

  it("refetches details when the refresh button is clicked", () => {
    render(<Developer />);
    fireEvent.click(screen.getByRole("button", { name: "Refresh system information" }));
    expect(mockRefetchHealth).toHaveBeenCalledTimes(1);
  });

  it("reads backend up/down from the connection store", () => {
    render(<Developer />);
    expect(screen.getByText("up")).toBeInTheDocument();
  });

  it("shows the shell-reported state when the backend is down", () => {
    fakeConnection.backendState = "failed";
    render(<Developer />);
    expect(screen.getByText("failed")).toBeInTheDocument();
  });
});

describe("Developer - loading state", () => {
  it("shows loading spinner while data is loading", () => {
    setupQueries({ isLoading: true, health: null, settings: null });
    render(<Developer />);
    expect(screen.getByText(/loading/i)).toBeInTheDocument();
    expect(screen.queryByText("System Information")).not.toBeInTheDocument();
  });
});

describe("Developer - log level control", () => {
  it("shows the debug mode toggle", () => {
    render(<Developer />);
    expect(screen.getByLabelText("Debug mode")).toBeInTheDocument();
  });

  it("shows the log level selector", () => {
    render(<Developer />);
    expect(screen.getByLabelText("Log level")).toBeInTheDocument();
  });
});

