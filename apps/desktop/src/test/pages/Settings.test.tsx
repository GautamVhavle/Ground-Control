/**
 * Unit tests for the Settings page component.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Settings } from "@/pages/Settings";
import { UpdaterContext } from "@/hooks/useUpdateCheck";
import { createFakeUpdater, UPDATE_INFO } from "@/test/lib/fakeUpdater";
import { useUpdatesStore } from "@/stores/updates";
import type { SettingsResponse, SpeechEngineStatus } from "@/types/api";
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
// Mocks - app version hook
// ---------------------------------------------------------------------------

const fakeAppVersion: { version: string | null; isLoading: boolean } = {
  version: "1.2.3",
  isLoading: false,
};

vi.mock("@/hooks/useAppVersion", () => ({
  useAppVersion: () => fakeAppVersion,
}));

// ---------------------------------------------------------------------------
// Mocks - HTTP services and notifications
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchSettings: vi.fn(),
  patchSettings: vi.fn(),
  fetchSpeechStatus: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_SETTINGS: SettingsResponse = {
  general: {
    start_on_login: true,
    start_minimized: false,
    onboarding_completed: true,
    hourly_rate: 50,
  },
  speech: {
    active_model_id: null,
    language: "en",
    vad_enabled: true,
    vad_sensitivity: 0.5,
    streaming_transcription: false,
  },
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
  advanced: { gpu_enabled: true, cpu_threads: 4, log_level: "INFO" },
  hotkeys: { record_combination: "Ctrl+Shift+R", cancel_combination: null },
  updates: { auto_check: true, dismissed_version: null },
  voice_agent: VOICE_AGENT_SETTINGS_FIXTURE,
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const PHONON_STATUS: SpeechEngineStatus = {
  is_loaded: true,
  is_loading: false,
  model_id: "phonon-2",
  engine: "phonon",
  display_name: "Phonon-2",
  languages: ["en"],
  model_size: null,
  device: "cpu",
  compute_type: null,
  fallback_from: null,
  language_supported: false,
};

function setupQuery(
  settings: SettingsResponse | null = BASE_SETTINGS,
  isLoading = false,
  speechStatus?: SpeechEngineStatus,
): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) =>
    queryKey[0] === "speech-status"
      ? { data: speechStatus, isLoading: false }
      : { data: settings, isLoading },
  );
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn(), setQueryData: vi.fn() });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  useUpdatesStore.getState().reset();
  fakeAppVersion.version = "1.2.3";
  fakeAppVersion.isLoading = false;
  setupQuery();
});

describe("Settings - app version", () => {
  it("shows the app version in the header", () => {
    render(<Settings />);
    expect(screen.getAllByText("v1.2.3")).toHaveLength(2);
    expect(screen.getByLabelText("Application version 1.2.3")).toBeInTheDocument();
  });

  it("shows a placeholder when the version could not be resolved", () => {
    fakeAppVersion.version = null;
    render(<Settings />);
    expect(screen.getByText("v-")).toBeInTheDocument();
    expect(screen.getByLabelText("Application version")).toBeInTheDocument();
  });

  it("shows no version text while the version is loading", () => {
    fakeAppVersion.version = null;
    fakeAppVersion.isLoading = true;
    render(<Settings />);
    expect(screen.queryByText("v-")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/application version/i)).not.toBeInTheDocument();
    expect(screen.getByText("Application preferences")).toBeInTheDocument();
  });
});

describe("Settings - loading state", () => {
  it("shows loading spinner while settings are loading", () => {
    setupQuery(null, true);
    render(<Settings />);
    expect(screen.getByText(/loading settings/i)).toBeInTheDocument();
  });

  it("renders the Settings heading even while loading", () => {
    setupQuery(null, true);
    render(<Settings />);
    expect(screen.getByRole("heading", { name: /settings/i })).toBeInTheDocument();
  });

  it("does not show settings sections while loading", () => {
    setupQuery(null, true);
    render(<Settings />);
    expect(screen.queryByRole("heading", { name: /dictation/i })).not.toBeInTheDocument();
  });
});

describe("Settings - loaded state", () => {
  it("renders the Settings heading", () => {
    render(<Settings />);
    expect(screen.getByRole("heading", { name: /settings/i })).toBeInTheDocument();
  });

  it("renders every settings section on one page without tabs", () => {
    render(<Settings />);
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
    for (const heading of [
      "Application",
      "Dictation shortcuts",
      "Dictation",
      "Local AI",
      "Paste",
      "Advanced",
      "Software update",
    ]) {
      expect(screen.getByRole("heading", { name: heading })).toBeInTheDocument();
    }
  });

  it("shows the primary application controls immediately", () => {
    render(<Settings />);
    expect(screen.getByLabelText("Start on login")).toBeInTheDocument();
    expect(screen.getByLabelText("Start minimized")).toBeInTheDocument();
  });

  it("shows the record hotkey", () => {
    render(<Settings />);
    expect(screen.getByText("Ctrl + Shift + R")).toBeInTheDocument();
  });

  it("does not show duplicate or non-functional macOS controls", () => {
    render(<Settings />);
    expect(screen.queryByText("Enable LLM correction")).not.toBeInTheDocument();
    expect(screen.queryByText("Auto-copy")).not.toBeInTheDocument();
    expect(screen.getByText("Local Polish engine")).toBeInTheDocument();
    expect(screen.getByText("AI temperature")).toBeInTheDocument();
  });
});

describe("Settings - updates", () => {
  it("shows the installed version and in-app update controls", () => {
    render(<Settings />);
    expect(screen.getByRole("heading", { name: "Software update" })).toBeInTheDocument();
    expect(screen.getAllByText("v1.2.3")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Check for updates" })).toBeEnabled();
    expect(screen.getByRole("switch", { name: "Check for updates automatically" })).toBeChecked();
  });

  it("checks and automatically downloads an available update", async () => {
    const fake = createFakeUpdater();
    fake.checkForUpdate.mockResolvedValue(UPDATE_INFO);
    render(
      <UpdaterContext.Provider value={fake.service}>
        <Settings />
      </UpdaterContext.Provider>,
    );

    expect(fake.checkForUpdate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Check for updates" }));

    await waitFor(() => expect(fake.checkForUpdate).toHaveBeenCalledOnce());
    await waitFor(() => expect(fake.downloadUpdate).toHaveBeenCalledOnce());
    expect(fake.installUpdate).not.toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: /restart to update/i })).toBeEnabled();
  });
});

describe("Settings - speech language warning", () => {
  function openSpeechTab(): void {
    // All settings sections are rendered on one page.
  }

  it("warns when the loaded model does not support the selected language", () => {
    setupQuery(BASE_SETTINGS, false, PHONON_STATUS);
    render(<Settings />);
    openSpeechTab();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Phonon-2 supports English. Choose a matching language or another model.",
    );
  });

  it("shows no warning when the language is supported", () => {
    setupQuery(BASE_SETTINGS, false, { ...PHONON_STATUS, language_supported: true });
    render(<Settings />);
    openSpeechTab();
    expect(screen.getByLabelText("Enable VAD")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows no warning while the speech status is unavailable", () => {
    render(<Settings />);
    openSpeechTab();
    expect(screen.getByLabelText("Enable VAD")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("refreshes the speech status after the language is saved", () => {
    const invalidateQueries = vi.fn();
    mockUseQueryClient.mockReturnValue({ invalidateQueries, setQueryData: vi.fn() });
    render(<Settings />);
    const options = mockUseMutation.mock.calls[0]?.[0] as {
      onSuccess: (updated: SettingsResponse, patch: { speech?: { language?: string } }) => void;
    };
    options.onSuccess(BASE_SETTINGS, { speech: { language: "de" } });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: ["speech-status"] });
  });

  it("does not refresh the speech status for unrelated settings", () => {
    const invalidateQueries = vi.fn();
    mockUseQueryClient.mockReturnValue({ invalidateQueries, setQueryData: vi.fn() });
    render(<Settings />);
    const options = mockUseMutation.mock.calls[0]?.[0] as {
      onSuccess: (updated: SettingsResponse, patch: { speech?: { vad_enabled?: boolean } }) => void;
    };
    options.onSuccess(BASE_SETTINGS, { speech: { vad_enabled: false } });
    expect(invalidateQueries).not.toHaveBeenCalled();
  });
});
