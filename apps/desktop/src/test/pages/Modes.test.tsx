/** Tests for the Transformations page after Ask AI and Voice Agent moved to their own pages. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { BUILTIN_MODES } from "@/constants/builtin-modes";
import { Modes } from "@/pages/Modes";
import * as http from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { makeSettings, renderWithProviders } from "@/test/fixtures/voiceAgentUi";
import type { CorrectionStatusResponse, LLMMode, LLMModesListResponse } from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchCorrectionStatus: vi.fn(),
    fetchLLMModes: vi.fn(),
    fetchSettings: vi.fn(),
    patchSettings: vi.fn(),
    setActiveLLMMode: vi.fn(),
    toggleLLMModeFavourite: vi.fn(),
    toggleLLMModePin: vi.fn(),
    createLLMMode: vi.fn(),
    updateLLMMode: vi.fn(),
    deleteLLMMode: vi.fn(),
  };
});

const notifyMock = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  info: vi.fn(),
  warning: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({ notify: notifyMock }));

const fetchCorrectionStatus = vi.mocked(http.fetchCorrectionStatus);
const fetchLLMModes = vi.mocked(http.fetchLLMModes);
const fetchSettings = vi.mocked(http.fetchSettings);
const patchSettings = vi.mocked(http.patchSettings);
const setActiveLLMMode = vi.mocked(http.setActiveLLMMode);

const MODES: LLMMode[] = BUILTIN_MODES.map((mode) => ({ ...mode, is_active: mode.id === "default" }));

function modesResponse(activeModeId: string): LLMModesListResponse {
  return {
    modes: MODES.map((mode) => ({ ...mode, is_active: mode.id === activeModeId })),
    active_mode_id: activeModeId,
  };
}

const CORRECTION_STATUS: CorrectionStatusResponse = {
  enabled: true,
  model_id: "correction-qwen2.5-1.5b",
  model_name: "Qwen2.5 1.5B Instruct",
  installed: true,
  ready: true,
  size_bytes: 878_497_944,
};

beforeEach(() => {
  vi.clearAllMocks();
  useConnectionStore.setState({ backendUrl: "http://backend.test" });
  useNavigationStore.setState({ currentPage: "modes" });
  fetchCorrectionStatus.mockResolvedValue(CORRECTION_STATUS);
  fetchLLMModes.mockResolvedValue(modesResponse("default"));
  fetchSettings.mockResolvedValue(makeSettings());
  setActiveLLMMode.mockResolvedValue(modesResponse("professional"));
  patchSettings.mockResolvedValue(makeSettings());
});

describe("Modes page - text transformations", () => {
  it("renders the text modes and Smart Corrections card", async () => {
    renderWithProviders(<Modes />);
    expect(await screen.findByRole("button", { name: "Activate Default mode" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Smart Corrections" })).toBeInTheDocument();
    expect(screen.getByText(/On · Qwen2\.5 1\.5B Instruct/)).toBeInTheDocument();
  });

  it("does not list Ask AI or Voice Agent as transformations", async () => {
    renderWithProviders(<Modes />);
    await screen.findByRole("button", { name: "Activate Default mode" });
    expect(screen.queryByRole("heading", { name: "Ground Control Voice Agent" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Activate Ask AI mode" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Activate Ground Control Voice Agent mode" })).toBeNull();
  });

  it("activates a text transformation", async () => {
    renderWithProviders(<Modes />);
    fireEvent.click(await screen.findByRole("button", { name: "Activate Professional mode" }));
    await waitFor(() =>
      expect(setActiveLLMMode).toHaveBeenCalledWith("professional", "http://backend.test"),
    );
  });

  it("toggles Smart Corrections", async () => {
    renderWithProviders(<Modes />);
    const toggle = await screen.findByRole("switch", { name: "Enable Smart Corrections" });
    await waitFor(() => expect(toggle).toBeEnabled());
    fireEvent.click(toggle);
    await waitFor(
      () => expect(patchSettings).toHaveBeenCalledWith({ corrections: { enabled: false } }, "http://backend.test"),
    );
  });

  it("directs missing polish models to the Models page", async () => {
    fetchCorrectionStatus.mockResolvedValue({ ...CORRECTION_STATUS, installed: false, model_name: null });
    renderWithProviders(<Modes />);
    fireEvent.click(await screen.findByRole("button", { name: "Get model" }));
    expect(useNavigationStore.getState().currentPage).toBe("speech-models");
  });
});
