/** Tests for selecting cloud and on-device polishing engines. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { LocalPolishSelector } from "@/components/llm/LocalPolishSelector";
import * as http from "@/services/http";
import { renderWithProviders } from "@/test/fixtures/voiceAgentUi";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchModels: vi.fn(),
    fetchCorrectionStatus: vi.fn(),
    fetchAppleFoundationStatus: vi.fn(),
    fetchDownloads: vi.fn(),
    fetchLLMStatus: vi.fn(),
    patchSettings: vi.fn(),
    downloadModel: vi.fn(),
    deleteModel: vi.fn(),
  };
});

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

const fetchModels = vi.mocked(http.fetchModels);
const fetchCorrectionStatus = vi.mocked(http.fetchCorrectionStatus);
const fetchAppleFoundationStatus = vi.mocked(http.fetchAppleFoundationStatus);
const fetchDownloads = vi.mocked(http.fetchDownloads);
const fetchLLMStatus = vi.mocked(http.fetchLLMStatus);
const patchSettings = vi.mocked(http.patchSettings);

describe("LocalPolishSelector", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    fetchModels.mockResolvedValue([]);
    fetchCorrectionStatus.mockResolvedValue({
      enabled: true,
      provider: "auto",
      model_id: null,
      model_name: null,
      installed: false,
      ready: false,
      state: "unavailable",
      size_bytes: 0,
    });
    fetchAppleFoundationStatus.mockResolvedValue({
      platform_supported: true,
      os_supported: true,
      framework_available: true,
      model_available: true,
      reason: "",
      recommended_fallback: "",
    });
    fetchDownloads.mockResolvedValue([]);
    fetchLLMStatus.mockResolvedValue({
      provider_id: "opencode_go",
      display_name: "OpenCode Go",
      is_local: false,
      model_id: "gpt-5",
      model_name: "GPT-5",
      is_available: true,
      llm_enabled: true,
    });
    patchSettings.mockResolvedValue({} as never);
  });

  it("offers cloud polishing when the configured AI Provider is ready", async () => {
    renderWithProviders(<LocalPolishSelector backendUrl="http://backend.test" />);
    const button = await screen.findByRole("button", { name: "Use cloud LLM" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() =>
      expect(patchSettings).toHaveBeenCalledWith(
        { corrections: { provider: "cloud" } },
        "http://backend.test",
      ),
    );
  });

  it("marks cloud polishing as in use", async () => {
    fetchCorrectionStatus.mockResolvedValue({
      enabled: true,
      provider: "cloud",
      model_id: "cloud-opencode_go",
      model_name: "GPT-5",
      installed: true,
      ready: true,
      state: "ready",
      size_bytes: 0,
    });
    renderWithProviders(<LocalPolishSelector backendUrl="http://backend.test" />);
    const inUse = await screen.findAllByText("In use");
    expect(inUse.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("button", { name: "In use" })).toBeDisabled();
  });

  it("blocks cloud polishing until an AI Provider is ready", async () => {
    fetchLLMStatus.mockResolvedValue({
      provider_id: "opencode_go",
      display_name: "OpenCode Go",
      is_local: false,
      model_id: null,
      model_name: null,
      is_available: false,
      llm_enabled: false,
    });
    renderWithProviders(<LocalPolishSelector backendUrl="http://backend.test" />);
    expect(await screen.findByText("Provider off")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Use cloud LLM" })).toBeDisabled();
  });

  it("keeps cloud polishing off when the configured provider is local", async () => {
    fetchLLMStatus.mockResolvedValue({
      provider_id: "ollama",
      display_name: "Ollama",
      is_local: true,
      model_id: "llama3",
      model_name: "LLaMA 3",
      is_available: true,
      llm_enabled: true,
    });
    renderWithProviders(<LocalPolishSelector backendUrl="http://backend.test" />);
    expect(await screen.findByText("Local provider")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Use cloud LLM" })).toBeDisabled();
  });
});
