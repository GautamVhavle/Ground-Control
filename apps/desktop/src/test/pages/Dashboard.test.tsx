/**
 * Unit tests for the Dashboard page component.
 */

import { afterEach, describe, expect, it, beforeEach, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { Dashboard } from "@/pages/Dashboard";
import { useRecordingStore } from "@/stores/recording";
import { INITIAL_AGENT_STATE, useVoiceAgentStore } from "@/stores/voiceAgent";
import type {
  CorrectionStatusResponse,
  HealthResponse,
  SpeechEngineStatus,
  SettingsResponse,
  WebSocketMessage,
} from "@/types/api";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";

// ---------------------------------------------------------------------------
// Mocks - framer-motion
// ---------------------------------------------------------------------------

vi.mock("framer-motion", () => {
  const Div = ({ children, className }: { children?: import("react").ReactNode; className?: string; [k: string]: unknown }) =>
    <div className={className}>{children}</div>;
  const Span = ({ children, className }: { children?: import("react").ReactNode; className?: string; [k: string]: unknown }) =>
    <span className={className}>{children}</span>;
  const Btn = ({ children, className, onClick }: { children?: import("react").ReactNode; className?: string; onClick?: () => void; [k: string]: unknown }) =>
    <button className={className} onClick={onClick}>{children}</button>;
  return {
    m: { div: Div, span: Span, button: Btn },
    AnimatePresence: ({ children }: { children?: import("react").ReactNode }) => <>{children}</>,
    useReducedMotion: () => false,
  };
});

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

type ConnectionStatus = "connected" | "disconnected" | "connecting" | "error";

const fakeConnection = {
  status: "connected" as ConnectionStatus,
  backendState: "running" as string,
  hasConnected: true,
  backendUrl: "http://127.0.0.1:8741",
};

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector?: (s: typeof fakeConnection) => unknown) =>
    selector ? selector(fakeConnection) : fakeConnection,
  ),
}));

// ---------------------------------------------------------------------------
// Mocks - WebSocket messages (handlers captured so tests can emit events)
// ---------------------------------------------------------------------------

const wsHandlers = new Map<string, (msg: WebSocketMessage) => void>();

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: (type: string, handler: (msg: WebSocketMessage) => void) => {
    wsHandlers.set(type, handler);
  },
}));

function emitResult(payload: Record<string, unknown>): void {
  const handler = wsHandlers.get("transcription_result");
  if (!handler) throw new Error("transcription_result handler not registered");
  act(() => {
    handler({ type: "transcription_result", payload });
  });
}

// ---------------------------------------------------------------------------
// Mocks - HTTP services (prevent actual fetch calls)
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchHealth: vi.fn(),
  fetchHistory: vi.fn().mockResolvedValue({ items: [] }),
  fetchSpeechStatus: vi.fn(),
  fetchSettings: vi.fn(),
  fetchLLMModes: vi.fn(),
  fetchLLMStatus: vi.fn(),
  fetchCorrectionStatus: vi.fn(),
  setActiveLLMMode: vi.fn(),
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_HEALTH: HealthResponse = {
  status: "ok",
  version: "1.2.3",
  uptime_seconds: 3600,
  modules: ["speech", "database", "hotkeys"],
};

const BASE_SPEECH: SpeechEngineStatus = {
  is_loaded: true,
  is_loading: false,
  model_id: "whisper-base",
  engine: "whisper",
  display_name: "Whisper base",
  languages: null,
  model_size: "base",
  device: "cpu",
  compute_type: "int8",
  fallback_from: null,
  language_supported: true,
};

const BASE_CORRECTION: CorrectionStatusResponse = {
  enabled: true,
  model_id: "correction-qwen2.5-1.5b",
  model_name: "Qwen2.5 1.5B Instruct",
  installed: true,
  ready: true,
  size_bytes: 1_117_320_736,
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
    translation_language: "de",
  },
  corrections: {
    enabled: true,
    model_id: null,
    temperature: 0.0,
    max_tokens: 1024,
  },
  audio: {
    device_id: "mic-1",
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

function setupQueries({
  health = BASE_HEALTH,
  speech = BASE_SPEECH,
  settings = BASE_SETTINGS,
  correction = BASE_CORRECTION,
  isLoading = false,
}: {
  health?: HealthResponse | null;
  speech?: SpeechEngineStatus | null;
  settings?: SettingsResponse | null;
  correction?: CorrectionStatusResponse | null;
  isLoading?: boolean;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "health") return { data: health, isLoading };
    if (queryKey[0] === "speech-status") return { data: speech, isLoading };
    if (queryKey[0] === "settings") return { data: settings, isLoading };
    if (queryKey[0] === "correction-status") return { data: correction, isLoading: false };
    if (queryKey[0] === "llm-status") {
      return {
        data: {
          provider_id: "opencode_go",
          display_name: "OpenCode Go",
          is_local: false,
          model_id: "gpt-5",
          model_name: "GPT-5",
          is_available: true,
          llm_enabled: true,
        },
        isLoading: false,
      };
    }
    return { data: undefined, isLoading: false };
  });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  fakeConnection.status = "connected";
  fakeConnection.backendState = "running";
  fakeConnection.hasConnected = true;
  useRecordingStore.setState({
    isRecording: false,
    isProcessing: false,
    processingStage: null,
    pending: false,
    error: null,
  });
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false });
  mockUseQueryClient.mockReturnValue({ invalidateQueries: vi.fn() });
});

describe("Dashboard - connected state", () => {
  it("renders the Dashboard heading", () => {
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByRole("heading", { name: /dashboard/i })).toBeInTheDocument();
  });

  it("shows an honest cloud-polish stage and its raw-transcript safety net", () => {
    setupQueries({
      correction: { ...BASE_CORRECTION, provider: "cloud", model_name: "GPT-5" },
    });
    useRecordingStore.setState({
      isRecording: false,
      isProcessing: true,
      processingStage: "polishing",
    });
    render(<Dashboard />);
    expect(screen.getByRole("heading", { name: "Polishing your text…" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "Long dictation can take a few extra seconds. Your raw transcript stays safe.",
      ),
    ).toBeInTheDocument();
  });

  it("shows the loaded speech model display name", () => {
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByText("Whisper base")).toBeInTheDocument();
  });

  it("shows the display name of a non-Whisper model", () => {
    setupQueries({
      speech: {
        ...BASE_SPEECH,
        model_id: "phonon-2",
        engine: "phonon",
        display_name: "Phonon-2",
        model_size: null,
      },
    });
    render(<Dashboard />);
    expect(screen.getByText("Phonon-2")).toBeInTheDocument();
  });

  it("falls back to the model id when there is no display name", () => {
    setupQueries({ speech: { ...BASE_SPEECH, display_name: null, model_size: null } });
    render(<Dashboard />);
    expect(screen.getByText("whisper-base")).toBeInTheDocument();
  });

  it("shows Polish as on when Smart Corrections is enabled and installed", () => {
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByRole("button", { name: /polish on/i })).toBeInTheDocument();
  });

  it("confirms when the selected Apple polish engine is loaded", () => {
    setupQueries({
      correction: {
        ...BASE_CORRECTION,
        provider: "apple",
        model_id: "apple-foundation-models",
        model_name: "Apple Foundation Models",
        ready: true,
        state: "ready",
      },
    });
    render(<Dashboard />);
    expect(screen.getByRole("button", { name: /polish on.*apple ready/i })).toBeInTheDocument();
  });

  it("shows Qwen fallback readiness when Apple is slow", () => {
    setupQueries({
      correction: {
        ...BASE_CORRECTION,
        provider: "apple",
        model_id: "apple-foundation-models",
        model_name: "Apple Foundation Models",
        ready: false,
        fallback_ready: true,
        state: "fallback",
      },
    });
    render(<Dashboard />);
    expect(screen.getByRole("button", { name: /qwen fallback ready/i })).toBeInTheDocument();
  });

  it("shows Polish as off when Smart Corrections is disabled", () => {
    setupQueries({
      settings: { ...BASE_SETTINGS, corrections: { ...BASE_SETTINGS.corrections, enabled: false } },
    });
    render(<Dashboard />);
    expect(screen.getByRole("button", { name: /polish off/i })).toBeInTheDocument();
  });

  it("prompts to get a Polish model when none is installed", () => {
    setupQueries({
      correction: { ...BASE_CORRECTION, installed: false, model_id: null, model_name: null },
    });
    render(<Dashboard />);
    expect(screen.getByRole("button", { name: /get polish model/i })).toBeInTheDocument();
  });

  it("shows 'No model' when speech engine is not loaded", () => {
    setupQueries({
      speech: { ...BASE_SPEECH, is_loaded: false, is_loading: false, model_id: null, engine: null, display_name: null, model_size: null, device: null, compute_type: null },
    });
    render(<Dashboard />);
    expect(screen.getByText(/no model/i)).toBeInTheDocument();
  });

  it("shows a loading state instead of 'No model' while the engine loads", () => {
    setupQueries({
      speech: { ...BASE_SPEECH, is_loaded: false, is_loading: true, model_id: null, engine: null, display_name: null, model_size: null, device: null, compute_type: null },
    });
    render(<Dashboard />);
    expect(screen.getByText(/loading model/i)).toBeInTheDocument();
    expect(screen.queryByText(/no model/i)).not.toBeInTheDocument();
  });
});

describe("Dashboard - last result model and latency", () => {
  const basePayload = {
    text: "Hello there",
    model_id: "phonon-2",
    model_name: "Phonon-2",
    total_latency_seconds: 0.118,
  };

  it("shows the model name and total latency of the last result", () => {
    setupQueries();
    render(<Dashboard />);
    emitResult(basePayload);
    expect(screen.getByText("Hello there")).toBeInTheDocument();
    expect(screen.getByText("Phonon-2 · 118 ms")).toBeInTheDocument();
  });

  it("falls back to the model id when the name is missing", () => {
    setupQueries();
    render(<Dashboard />);
    emitResult({ ...basePayload, model_name: null });
    expect(screen.getByText("phonon-2 · 118 ms")).toBeInTheDocument();
  });

  it("shows only the latency when the payload has no model", () => {
    setupQueries();
    render(<Dashboard />);
    emitResult({ ...basePayload, model_name: null, model_id: null, total_latency_seconds: 1.234 });
    expect(screen.getByText("1.2 s")).toBeInTheDocument();
  });

  it("shows no caption for an old payload without model or latency", () => {
    setupQueries();
    render(<Dashboard />);
    emitResult({ text: "Hello there" });
    expect(screen.getByText("Hello there")).toBeInTheDocument();
    expect(screen.queryByText(/\d (ms|s)$/)).not.toBeInTheDocument();
    expect(screen.queryByText(/phonon/i)).not.toBeInTheDocument();
  });
});

describe("Dashboard - health from the connection store", () => {
  it("does not issue a health query or set any fixed polling interval", () => {
    setupQueries();
    render(<Dashboard />);
    const calls = mockUseQuery.mock.calls as [{ queryKey: string[]; refetchInterval?: unknown }][];
    expect(calls.some(([opts]) => opts.queryKey[0] === "health")).toBe(false);
    expect(
      calls.some(
        ([opts]) => typeof opts.refetchInterval === "number" && opts.refetchInterval > 0,
      ),
    ).toBe(false);
  });

  it("shows no degraded notice while the backend is up", () => {
    setupQueries();
    render(<Dashboard />);
    expect(screen.queryByText(/system degraded/i)).not.toBeInTheDocument();
  });

  it("shows a degraded notice when the shell reports the backend failed", () => {
    fakeConnection.backendState = "failed";
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByText(/system degraded/i)).toBeInTheDocument();
  });

  it("shows a degraded notice when the shell reports the backend restarting", () => {
    fakeConnection.backendState = "restarting";
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByText(/system degraded/i)).toBeInTheDocument();
  });
});

describe("Dashboard - loading state", () => {
  it("renders skeleton cards while data is loading", () => {
    setupQueries({ isLoading: true, health: null, speech: null, settings: null });
    render(<Dashboard />);
    // Heading still shown
    expect(screen.getByRole("heading", { name: /dashboard/i })).toBeInTheDocument();
    // Skeleton elements via animate-pulse class
    const skeletons = document.querySelectorAll(".animate-pulse");
    expect(skeletons.length).toBeGreaterThan(0);
  });
});

describe("Dashboard - disconnected state", () => {
  it("shows connecting indicator when not connected", () => {
    fakeConnection.status = "disconnected";
    fakeConnection.hasConnected = false;
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByText(/connecting to backend/i)).toBeInTheDocument();
  });

  it("shows no degraded notice during the initial connection", () => {
    fakeConnection.status = "connecting";
    fakeConnection.hasConnected = false;
    setupQueries();
    render(<Dashboard />);
    expect(screen.queryByText(/system degraded/i)).not.toBeInTheDocument();
  });

  it.each(["disconnected", "error"] as const)(
    "shows a degraded notice after a previous connection is lost (%s)",
    (status) => {
      fakeConnection.status = status;
      fakeConnection.hasConnected = true;
      setupQueries();
      render(<Dashboard />);
      expect(screen.getByText(/system degraded/i)).toBeInTheDocument();
      expect(screen.getByText(/reconnecting/i)).toBeInTheDocument();
    },
  );

  it("shows a degraded notice when the backend failed before any connection", () => {
    fakeConnection.status = "disconnected";
    fakeConnection.hasConnected = false;
    fakeConnection.backendState = "failed";
    setupQueries();
    render(<Dashboard />);
    expect(screen.getByText(/system degraded/i)).toBeInTheDocument();
  });
});




describe("Dashboard - active transformation hints", () => {
  function setupWithMode(
    activeModeId: string,
    correction: CorrectionStatusResponse = BASE_CORRECTION,
    settings: SettingsResponse = BASE_SETTINGS,
  ): void {
    mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
      if (queryKey[0] === "speech-status") return { data: BASE_SPEECH, isLoading: false };
      if (queryKey[0] === "settings") return { data: settings, isLoading: false };
      if (queryKey[0] === "correction-status") return { data: correction, isLoading: false };
      if (queryKey[0] === "llm-status") {
        return {
          data: {
            provider_id: "opencode_go",
            display_name: "OpenCode Go",
            is_local: false,
            model_id: "gpt-5",
            model_name: "GPT-5",
            is_available: true,
            llm_enabled: true,
          },
          isLoading: false,
        };
      }
      if (queryKey[0] === "llm-modes") {
        return { data: { modes: [], active_mode_id: activeModeId }, isLoading: false };
      }
      return { data: undefined, isLoading: false };
    });
  }

  afterEach(() => {
    useVoiceAgentStore.setState({ ...INITIAL_AGENT_STATE });
  });

  it("shows Voice Agent ready when the voice agent is active", () => {
    useVoiceAgentStore.setState({ engineState: "ready" });
    setupWithMode("voice_agent");
    render(<Dashboard />);
    expect(screen.getByRole("heading", { name: "Voice Agent ready" })).toBeInTheDocument();
  });

  it("shows both macOS shortcuts when Voice Agent uses a separate binding", () => {
    setupWithMode("voice_agent", BASE_CORRECTION, {
      ...BASE_SETTINGS,
      hotkeys: {
        ...BASE_SETTINGS.hotkeys,
        record_combination: "alt",
        voice_agent_combination: "alt+space",
      },
    });
    render(<Dashboard />);
    expect(
      screen.getByRole("heading", { name: "Voice Agent ready" }).parentElement,
    ).toHaveTextContent("Option to dictate. Option + Space for Voice Agent");
  });

  it("shows the active AI provider instead of Local Polish warming during Voice Agent", () => {
    useVoiceAgentStore.setState({ engineState: "ready" });
    setupWithMode("voice_agent", {
      ...BASE_CORRECTION,
      provider: "apple",
      ready: false,
      state: "warming",
    });
    render(<Dashboard />);
    expect(
      screen.getByRole("button", { name: /Voice Agent LLM on.*GPT-5 ready/i }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Qwen warming/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Apple warming/i)).not.toBeInTheDocument();
  });

  it("shows Cloud as the selected polish engine", () => {
    setupQueries({
      correction: {
        ...BASE_CORRECTION,
        provider: "cloud",
        model_name: "GPT-5",
        size_bytes: 0,
      },
    });
    render(<Dashboard />);
    expect(screen.getByRole("button", { name: /Polish On.*Cloud ready/i })).toBeInTheDocument();
  });

  it("does not render the old floating playback widget in the dashboard header", () => {
    useVoiceAgentStore.setState({ phase: "speaking", answer: "A floating answer" });
    setupWithMode("voice_agent");
    render(<Dashboard />);
    expect(screen.queryByText("A floating answer")).not.toBeInTheDocument();
  });

  it("shows the last Voice Agent answer as plain text instead of raw markdown", () => {
    setupWithMode("voice_agent");
    render(<Dashboard />);
    emitResult({ text: "Try **sorting by type** and\n- delete old files" });
    expect(screen.getByText(/Try sorting by type/)).toBeInTheDocument();
    expect(screen.queryByText(/\*\*/)).not.toBeInTheDocument();
  });

  it("keeps the last result untouched outside Voice Agent mode", () => {
    setupWithMode("default");
    render(<Dashboard />);
    emitResult({ text: "snake_case_name and a*b*c" });
    expect(screen.getByText("snake_case_name and a*b*c")).toBeInTheDocument();
  });

  it("shows Ask AI ready and no Voice Agent state for Ask AI", () => {
    useVoiceAgentStore.setState({ engineState: "ready" });
    setupWithMode("ask_ai");
    render(<Dashboard />);
    expect(screen.getByRole("heading", { name: "Ask AI ready" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Voice Agent ready" })).not.toBeInTheDocument();
  });
});
