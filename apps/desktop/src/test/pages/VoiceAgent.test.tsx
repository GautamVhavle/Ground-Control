/** Tests for the dedicated Voice Agent page. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { BUILTIN_MODES } from "@/constants/builtin-modes";
import { VoiceAgent } from "@/pages/VoiceAgent";
import * as http from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { VOICES_FIXTURE, makeSettings, renderWithProviders, resetAgentStore } from "@/test/fixtures/voiceAgentUi";
import type { AgentStatus, LLMModesListResponse, LLMProviderStatusResponse } from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchLLMModes: vi.fn(),
    fetchLLMStatus: vi.fn(),
    fetchSettings: vi.fn(),
    fetchAgentStatus: vi.fn(),
    fetchVoices: vi.fn(),
    fetchAudioOutputDevices: vi.fn(),
    setActiveLLMMode: vi.fn(),
    resetConversation: vi.fn(),
    previewVoice: vi.fn(),
    startVoiceEngine: vi.fn(),
  };
});

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

const fetchLLMModes = vi.mocked(http.fetchLLMModes);
const fetchLLMStatus = vi.mocked(http.fetchLLMStatus);
const fetchSettings = vi.mocked(http.fetchSettings);
const fetchAgentStatus = vi.mocked(http.fetchAgentStatus);
const fetchVoices = vi.mocked(http.fetchVoices);
const fetchAudioOutputDevices = vi.mocked(http.fetchAudioOutputDevices);
const setActiveLLMMode = vi.mocked(http.setActiveLLMMode);

function modesResponse(active: string): LLMModesListResponse {
  return {
    modes: BUILTIN_MODES.map((mode) => ({ ...mode, is_active: mode.id === active })),
    active_mode_id: active,
  };
}

function llmStatus(enabled: boolean): LLMProviderStatusResponse {
  return {
    provider_id: "ollama",
    display_name: "Ollama",
    is_local: true,
    model_id: null,
    model_name: null,
    is_available: enabled,
    llm_enabled: enabled,
  };
}

const AGENT_STATUS: AgentStatus = {
  engine_state: "ready",
  engine_error: null,
  thinking: false,
  speaking: false,
  conversation_id: "conv-1",
  turns: 0,
  max_turns: 5,
  last_question: null,
  last_answer: null,
  default_system_prompt: "You are helpful.",
};

beforeEach(() => {
  vi.clearAllMocks();
  resetAgentStore();
  useConnectionStore.setState({ backendUrl: "http://backend.test" });
  useNavigationStore.setState({ currentPage: "voice" });
  fetchLLMModes.mockResolvedValue(modesResponse("default"));
  fetchLLMStatus.mockResolvedValue(llmStatus(true));
  fetchSettings.mockResolvedValue(makeSettings());
  fetchAgentStatus.mockResolvedValue(AGENT_STATUS);
  fetchVoices.mockResolvedValue(VOICES_FIXTURE);
  fetchAudioOutputDevices.mockResolvedValue({ devices: [], default_device_id: null });
  setActiveLLMMode.mockResolvedValue(modesResponse("voice_agent"));
});

describe("Voice Agent page", () => {
  it("renders the dedicated page and hero card", async () => {
    renderWithProviders(<VoiceAgent />);
    expect(screen.getByRole("heading", { name: "Voice Agent" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Ground Control Voice Agent" })).toBeInTheDocument();
  });

  it("activates the voice agent", async () => {
    renderWithProviders(<VoiceAgent />);
    fireEvent.click(await screen.findByRole("button", { name: "Activate" }));
    await waitFor(() =>
      expect(setActiveLLMMode).toHaveBeenCalledWith("voice_agent", "http://backend.test"),
    );
  });

  it("shows active state and a button back to default dictation", async () => {
    fetchLLMModes.mockResolvedValue(modesResponse("voice_agent"));
    setActiveLLMMode.mockResolvedValue(modesResponse("default"));
    renderWithProviders(<VoiceAgent />);
    expect(await screen.findByText("Active")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Default dictation" }));
    await waitFor(() =>
      expect(setActiveLLMMode).toHaveBeenCalledWith("default", "http://backend.test"),
    );
  });
});
