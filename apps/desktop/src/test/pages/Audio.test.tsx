/**
 * Unit tests for the Audio page component.
 */

import { type ReactElement } from "react";
import { describe, expect, it, beforeEach, vi } from "vitest";
import { act, render as renderComponent, screen } from "@testing-library/react";
import { LazyMotion, domMax } from "framer-motion";
import { Audio } from "@/pages/Audio";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import type { AudioDeviceListResponse, SettingsResponse, WebSocketMessage } from "@/types/api";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";

// ---------------------------------------------------------------------------
// Mocks - useWebSocketMessages
// ---------------------------------------------------------------------------

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: vi.fn(),
}));

let onVadMessage: (message: WebSocketMessage) => void;

function render(ui: ReactElement): ReturnType<typeof renderComponent> {
  return renderComponent(<LazyMotion features={domMax} strict>{ui}</LazyMotion>);
}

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

vi.mock("@/stores/recording", () => ({
  useRecordingStore: vi.fn((selector?: (s: { isRecording: boolean }) => unknown) =>
    selector ? selector({ isRecording: false }) : { isRecording: false },
  ),
}));

// ---------------------------------------------------------------------------
// Mocks - HTTP services and notifications
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchAudioDevices: vi.fn(),
  fetchAudioOutputDevices: vi.fn(),
  fetchSettings: vi.fn(),
  patchSettings: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_DEVICES: AudioDeviceListResponse = {
  devices: [
    {
      id: "mic-1",
      name: "Built-in Microphone",
      host_api: "Windows WASAPI",
      is_default: true,
      max_input_channels: 2,
      default_sample_rate: 44100,
    },
    {
      id: "mic-2",
      name: "USB Headset",
      host_api: "Windows WASAPI",
      is_default: false,
      max_input_channels: 1,
      default_sample_rate: 16000,
    },
  ],
  default_device_id: "mic-1",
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
    device_id: "mic-1",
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
  devices = BASE_DEVICES,
  settings = BASE_SETTINGS,
  isLoading = false,
}: {
  devices?: AudioDeviceListResponse | null;
  settings?: SettingsResponse | null;
  isLoading?: boolean;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "audio-devices") return { data: devices, isLoading, refetch: vi.fn() };
    if (queryKey[0] === "audio-output-devices")
      return { data: { devices: [], default_device_id: null }, isLoading, refetch: vi.fn() };
    if (queryKey[0] === "settings") return { data: settings, isLoading };
    return { data: undefined, isLoading: false, refetch: vi.fn() };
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
  vi.mocked(useWebSocketMessages).mockImplementation((_type, handler) => {
    onVadMessage = handler;
  });
});

describe("Audio - heading", () => {
  it("renders the Audio heading", () => {
    render(<Audio />);
    expect(screen.getByRole("heading", { name: /audio & mic/i })).toBeInTheDocument();
  });
});

describe("Audio - loading state", () => {
  it("shows loading spinner while fetching", () => {
    setupQueries({ isLoading: true, devices: null, settings: null });
    render(<Audio />);
    expect(screen.getByText(/loading audio settings/i)).toBeInTheDocument();
  });

  it("hides cards while loading", () => {
    setupQueries({ isLoading: true, devices: null, settings: null });
    render(<Audio />);
    expect(screen.queryByText("Voice Activity")).not.toBeInTheDocument();
  });
});

describe("Audio - device selection", () => {
  it("renders the Audio Devices card", () => {
    render(<Audio />);
    expect(screen.getByText("Audio Devices")).toBeInTheDocument();
  });

  it("renders the microphone select trigger", () => {
    render(<Audio />);
    expect(screen.getByLabelText("Select microphone")).toBeInTheDocument();
  });

  it("renders the refresh device list button", () => {
    render(<Audio />);
    expect(screen.getByRole("button", { name: /refresh device list/i })).toBeInTheDocument();
  });

  it("shows 'No input devices detected' when device list is empty", () => {
    setupQueries({ devices: { devices: [], default_device_id: null } });
    render(<Audio />);
    expect(screen.getByText(/no input devices detected/i)).toBeInTheDocument();
  });
});

describe("Audio - VAD meter", () => {
  it("renders the Voice Activity card", () => {
    render(<Audio />);
    expect(screen.getByText("Voice Activity")).toBeInTheDocument();
  });

  it("renders a meter element for VAD level", () => {
    render(<Audio />);
    expect(screen.getByRole("meter", { name: /voice activity level/i })).toBeInTheDocument();
  });

  it("does not re-render the page for VAD messages", () => {
    render(<Audio />);
    const pageQueryCount = mockUseQuery.mock.calls.length;
    act(() => onVadMessage({ type: "vad_result", payload: { probability: 0.8 } }));
    expect(screen.getByRole("meter", { name: "Voice activity level" })).toHaveAttribute("aria-valuenow", "80");
    expect(mockUseQuery).toHaveBeenCalledTimes(pageQueryCount);
  });
});

describe("Audio - gain control", () => {
  it("renders the Microphone Gain card", () => {
    render(<Audio />);
    expect(screen.getByText("Microphone Gain")).toBeInTheDocument();
  });

  it("renders the gain range input", () => {
    render(<Audio />);
    expect(screen.getByLabelText("Microphone gain")).toBeInTheDocument();
  });
});

describe("Audio - sample rate", () => {
  it("renders the Sample Rate card", () => {
    render(<Audio />);
    expect(screen.getByText("Sample Rate")).toBeInTheDocument();
  });

  it("renders the sample rate select trigger", () => {
    render(<Audio />);
    expect(screen.getByLabelText("Select sample rate")).toBeInTheDocument();
  });
});

describe("Audio - noise suppression", () => {
  it("renders the Noise Suppression toggle", () => {
    render(<Audio />);
    expect(screen.getByLabelText("Enable noise suppression")).toBeInTheDocument();
  });

  it("reflects noise suppression disabled state from settings", () => {
    render(<Audio />);
    const toggle = screen.getByLabelText("Enable noise suppression");
    expect(toggle).toHaveAttribute("data-state", "unchecked");
  });

  it("reflects noise suppression enabled state from settings", () => {
    setupQueries({
      settings: { ...BASE_SETTINGS, audio: { ...BASE_SETTINGS.audio, noise_suppression: true } },
    });
    render(<Audio />);
    const toggle = screen.getByLabelText("Enable noise suppression");
    expect(toggle).toHaveAttribute("data-state", "checked");
  });
});

