/**
 * Unit tests for the LLMs page component.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { LLMs } from "@/pages/LLMs";
import type { LLMProviderStatusResponse, SettingsResponse } from "@/types/api";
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
  fetchLLMStatus: vi.fn(),
  toggleLLM: vi.fn(),
  generateLLM: vi.fn(),
  fetchSettings: vi.fn(),
  patchSettings: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_LLM_STATUS: LLMProviderStatusResponse = {
  provider_id: "ollama",
  display_name: "Ollama",
  is_local: true,
  model_id: "llama3",
  model_name: "LLaMA 3",
  is_available: true,
  llm_enabled: false,
};

const BASE_SETTINGS: SettingsResponse = {
  general: { start_on_login: false, start_minimized: false, onboarding_completed: true, hourly_rate: 50 },
  speech: { active_model_id: null, language: "en", vad_enabled: true, vad_sensitivity: 0.5, streaming_transcription: false },
  llm: {
    enabled: false,
    provider: "ollama",
    active_model_id: null,
    prompt_template: "Correct this: {text}",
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

function setupQueries({
  llmStatus = BASE_LLM_STATUS,
  settings = BASE_SETTINGS,
  isLoading = false,
}: {
  llmStatus?: LLMProviderStatusResponse | null;
  settings?: SettingsResponse | null;
  isLoading?: boolean;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "llm-status") return { data: llmStatus, isLoading };
    if (queryKey[0] === "settings") return { data: settings, isLoading };
    return { data: undefined, isLoading: false };
  });
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn() });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  setupQueries();
});

describe("LLMs - heading", () => {
  it("renders the AI Provider heading", () => {
    render(<LLMs />);
    expect(screen.getByRole("heading", { name: /ai provider/i })).toBeInTheDocument();
  });
});

describe("LLMs - loading state", () => {
  it("shows loading spinner while fetching", () => {
    setupQueries({ isLoading: true, llmStatus: null, settings: null });
    render(<LLMs />);
    expect(screen.getByText(/loading/i)).toBeInTheDocument();
  });

  it("hides content while loading", () => {
    setupQueries({ isLoading: true, llmStatus: null, settings: null });
    render(<LLMs />);
    expect(screen.queryByLabelText("Enable LLM correction")).not.toBeInTheDocument();
  });
});

describe("LLMs - loaded state", () => {
  it("renders the LLM enable toggle", () => {
    render(<LLMs />);
    expect(screen.getByLabelText("Enable LLM correction")).toBeInTheDocument();
  });

  it("renders the test prompt textarea", () => {
    render(<LLMs />);
    expect(screen.getByLabelText("Raw transcription input")).toBeInTheDocument();
  });

  it("renders the Run correction button", () => {
    render(<LLMs />);
    expect(screen.getByRole("button", { name: /run correction/i })).toBeInTheDocument();
  });

  it("shows 'Connected' badge when provider is available", () => {
    render(<LLMs />);
    expect(screen.getByText("Connected")).toBeInTheDocument();
  });

  it("shows 'Not connected' badge when provider is unavailable", () => {
    setupQueries({
      llmStatus: { ...BASE_LLM_STATUS, is_available: false },
    });
    render(<LLMs />);
    expect(screen.getByText("Not connected")).toBeInTheDocument();
  });

});

