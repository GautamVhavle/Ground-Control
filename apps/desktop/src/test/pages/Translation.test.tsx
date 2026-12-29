/**
 * Unit tests for the Translation page component.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Translation } from "@/pages/Translation";
import type { LLMProviderStatusResponse, SettingsResponse } from "@/types/api";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";

// ---------------------------------------------------------------------------
// Mocks - TanStack Query
// ---------------------------------------------------------------------------

const mockUseQuery = vi.fn();
const mockUseMutation = vi.fn();
const mockUseQueryClient = vi.fn();
const mockMutate = vi.fn();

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
// Mocks - navigation store
// ---------------------------------------------------------------------------

const mockNavigate = vi.fn();

vi.mock("@/stores/navigation", () => ({
  useNavigationStore: vi.fn((selector?: (s: { navigate: typeof mockNavigate }) => unknown) =>
    selector ? selector({ navigate: mockNavigate }) : { navigate: mockNavigate },
  ),
}));

// ---------------------------------------------------------------------------
// Mocks - HTTP services and notifications
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchSettings: vi.fn(),
  patchSettings: vi.fn(),
  fetchLLMStatus: vi.fn(),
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
  llm_enabled: true,
};

const LLM_STATUS_UNAVAILABLE: LLMProviderStatusResponse = {
  ...BASE_LLM_STATUS,
  is_available: false,
};

const BASE_SETTINGS: SettingsResponse = {
  general: { start_on_login: false, start_minimized: false, onboarding_completed: true, hourly_rate: 50 },
  speech: { active_model_id: null, language: "en", vad_enabled: true, vad_sensitivity: 0.5, streaming_transcription: false },
  llm: {
    enabled: true,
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
    translation_language: "en",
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
  settings = BASE_SETTINGS,
  llmStatus = BASE_LLM_STATUS,
  isLoading = false,
  isError = false,
  refetch = vi.fn(),
}: {
  settings?: SettingsResponse | null;
  llmStatus?: LLMProviderStatusResponse | null;
  isLoading?: boolean;
  isError?: boolean;
  refetch?: ReturnType<typeof vi.fn>;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "settings") return { data: settings, isLoading, isError, refetch };
    if (queryKey[0] === "llm-status") return { data: llmStatus, isLoading: false };
    return { data: undefined, isLoading: false };
  });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  mockMutate.mockReset();
  mockUseMutation.mockReturnValue({ mutate: mockMutate, isPending: false });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn() });
  setupQueries();
});

// ── Heading ─────────────────────────────────────────────────────────────────

describe("Translation - heading", () => {
  it("renders the Translation heading", () => {
    render(<Translation />);
    expect(screen.getByRole("heading", { name: /translation/i })).toBeInTheDocument();
  });

  it("renders the subtitle", () => {
    render(<Translation />);
    expect(screen.getByText(/translate transcriptions into any language/i)).toBeInTheDocument();
  });
});

// ── Loading state ────────────────────────────────────────────────────────────

describe("Translation - loading state", () => {
  it("shows a spinner while settings are loading", () => {
    setupQueries({ settings: null, isLoading: true });
    render(<Translation />);
    expect(screen.getByText(/loading settings/i)).toBeInTheDocument();
  });

  it("shows a recoverable error instead of spinning forever when settings fail", () => {
    const refetch = vi.fn();
    setupQueries({ settings: null, isError: true, refetch });
    render(<Translation />);

    expect(screen.getByRole("alert")).toHaveTextContent(/settings could not be loaded/i);
    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(refetch).toHaveBeenCalledOnce();
  });
});

// ── LLM not ready banner ─────────────────────────────────────────────────────

describe("Translation - LLM not configured banner", () => {
  it("shows the LLM not configured banner when LLM is unavailable", () => {
    setupQueries({ llmStatus: LLM_STATUS_UNAVAILABLE });
    render(<Translation />);
    expect(screen.getByText(/llm not configured/i)).toBeInTheDocument();
  });

  it("hides the banner when LLM is available", () => {
    setupQueries({ llmStatus: BASE_LLM_STATUS });
    render(<Translation />);
    expect(screen.queryByText(/llm not configured/i)).not.toBeInTheDocument();
  });

  it("shows Configure LLM button when LLM unavailable", () => {
    setupQueries({ llmStatus: LLM_STATUS_UNAVAILABLE });
    render(<Translation />);
    expect(screen.getByRole("button", { name: /configure llm/i })).toBeInTheDocument();
  });

  it("clicking Configure LLM navigates to llms page", () => {
    setupQueries({ llmStatus: LLM_STATUS_UNAVAILABLE });
    render(<Translation />);
    fireEvent.click(screen.getByRole("button", { name: /configure llm/i }));
    expect(mockNavigate).toHaveBeenCalledWith("llms");
  });
});

// ── Translation toggle ───────────────────────────────────────────────────────

describe("Translation - enable toggle", () => {
  it("renders the enable translation switch", () => {
    render(<Translation />);
    expect(screen.getByRole("switch", { name: /enable translation/i })).toBeInTheDocument();
  });

  it("switch is unchecked when translation_enabled is false", () => {
    setupQueries({ settings: { ...BASE_SETTINGS, llm: { ...BASE_SETTINGS.llm, translation_enabled: false } } });
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    expect(sw).toHaveAttribute("aria-checked", "false");
  });

  it("switch is checked when translation_enabled is true", () => {
    setupQueries({ settings: { ...BASE_SETTINGS, llm: { ...BASE_SETTINGS.llm, translation_enabled: true } } });
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    expect(sw).toHaveAttribute("aria-checked", "true");
  });

  it("switch is NOT disabled when LLM is unavailable", () => {
    setupQueries({ llmStatus: LLM_STATUS_UNAVAILABLE });
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    expect(sw).not.toBeDisabled();
  });

  it("switch is enabled when LLM is available", () => {
    setupQueries({ llmStatus: BASE_LLM_STATUS });
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    expect(sw).not.toBeDisabled();
  });

  it("switch is disabled while mutation is pending", () => {
    mockUseMutation.mockReturnValue({ mutate: mockMutate, isPending: true });
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    expect(sw).toBeDisabled();
  });

  it("toggling the switch calls patchSettings with translation_enabled", () => {
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    fireEvent.click(sw);
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({ llm: expect.objectContaining({ translation_enabled: true }) })
    );
  });

  it("toggling switch while LLM unavailable still calls patchSettings", () => {
    setupQueries({ llmStatus: LLM_STATUS_UNAVAILABLE });
    render(<Translation />);
    const sw = screen.getByRole("switch", { name: /enable translation/i });
    fireEvent.click(sw);
    expect(mockMutate).toHaveBeenCalled();
  });
});

// ── Language selector ─────────────────────────────────────────────────────────

describe("Translation - language selector", () => {
  it("renders the target language trigger", () => {
    render(<Translation />);
    expect(screen.getByRole("combobox", { name: /target translation language/i })).toBeInTheDocument();
  });

  it("shows the selected language label from settings", () => {
    setupQueries({ settings: { ...BASE_SETTINGS, llm: { ...BASE_SETTINGS.llm, translation_language: "en" } } });
    render(<Translation />);
    // The trigger button should display "English" - match within the combobox trigger
    const trigger = screen.getByRole("combobox", { name: /target translation language/i });
    expect(trigger).toHaveTextContent("English");
  });

  it("language selector is enabled when translation enabled", () => {
    setupQueries({ settings: { ...BASE_SETTINGS, llm: { ...BASE_SETTINGS.llm, translation_enabled: true } } });
    render(<Translation />);
    expect(screen.getByRole("combobox", { name: /target translation language/i })).not.toBeDisabled();
  });
});

// ── How it works section ──────────────────────────────────────────────────────

describe("Translation - how it works", () => {
  it("renders the how it works info block", () => {
    render(<Translation />);
    expect(screen.getByText(/how translation works/i)).toBeInTheDocument();
  });

  it("mentions single LLM call", () => {
    render(<Translation />);
    expect(screen.getByText(/same llm call/i)).toBeInTheDocument();
  });
});

// ── Works with transformations ────────────────────────────────────────────────

describe("Translation - works alongside transformations", () => {
  it("renders the transformations note", () => {
    render(<Translation />);
    expect(screen.getByText(/works alongside transformations/i)).toBeInTheDocument();
  });

  it("Transformations link navigates to modes page", () => {
    render(<Translation />);
    const link = screen.getByRole("button", { name: /transformations/i });
    fireEvent.click(link);
    expect(mockNavigate).toHaveBeenCalledWith("modes");
  });
});

