/** Tests for the dedicated Ask AI page. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { BUILTIN_MODES } from "@/constants/builtin-modes";
import { AskAI } from "@/pages/AskAI";
import * as http from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { makeSettings, renderWithProviders } from "@/test/fixtures/voiceAgentUi";
import type { LLMModesListResponse, LLMProviderStatusResponse } from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchLLMModes: vi.fn(),
    fetchLLMStatus: vi.fn(),
    fetchSettings: vi.fn(),
    setActiveLLMMode: vi.fn(),
  };
});

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

const fetchLLMModes = vi.mocked(http.fetchLLMModes);
const fetchLLMStatus = vi.mocked(http.fetchLLMStatus);
const fetchSettings = vi.mocked(http.fetchSettings);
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
    is_available: true,
    llm_enabled: enabled,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  useConnectionStore.setState({ backendUrl: "http://backend.test" });
  useNavigationStore.setState({ currentPage: "ask-ai" });
  fetchLLMModes.mockResolvedValue(modesResponse("default"));
  fetchLLMStatus.mockResolvedValue(llmStatus(true));
  fetchSettings.mockResolvedValue(makeSettings());
  setActiveLLMMode.mockResolvedValue(modesResponse("ask_ai"));
});

describe("Ask AI page", () => {
  it("renders as a separate feature with context options", () => {
    renderWithProviders(<AskAI />);
    expect(screen.getByRole("heading", { name: "Ask AI" })).toBeInTheDocument();
    expect(screen.getByText("Spoken questions with context")).toBeInTheDocument();
    expect(screen.getByText("Copied text")).toBeInTheDocument();
    expect(screen.getByText("Screenshot")).toBeInTheDocument();
  });

  it("activates Ask AI through the modes API", async () => {
    renderWithProviders(<AskAI />);
    fireEvent.click(await screen.findByRole("button", { name: "Use Ask AI" }));
    expect(await screen.findByText("Continue with a local model?")).toBeInTheDocument();
    expect(screen.getByText(/less capable than cloud models/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Continue anyway" }));
    await waitFor(() =>
      expect(setActiveLLMMode).toHaveBeenCalledWith("ask_ai", "http://backend.test"),
    );
  });

  it("asks the user to connect an LLM when none is enabled", async () => {
    fetchLLMStatus.mockResolvedValue(llmStatus(false));
    renderWithProviders(<AskAI />);
    const connect = await screen.findByRole("button", { name: "Connect an LLM" });
    fireEvent.click(connect);
    expect(useNavigationStore.getState().currentPage).toBe("llms");
  });

  it("shows an active state and can switch back to dictation", async () => {
    fetchLLMModes.mockResolvedValue(modesResponse("ask_ai"));
    setActiveLLMMode.mockResolvedValue(modesResponse("default"));
    renderWithProviders(<AskAI />);
    expect(await screen.findByRole("status")).toHaveTextContent("Ask AI is active");
    fireEvent.click(screen.getByRole("button", { name: "Switch to default dictation" }));
    await waitFor(() =>
      expect(setActiveLLMMode).toHaveBeenCalledWith("default", "http://backend.test"),
    );
  });
});
