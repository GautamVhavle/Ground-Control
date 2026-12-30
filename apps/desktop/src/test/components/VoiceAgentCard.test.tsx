/**
 * Unit tests for the VoiceAgentCard hero.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { VoiceAgentCard, type VoiceAgentCardProps } from "@/components/voice-agent/VoiceAgentCard";
import * as http from "@/services/http";
import { useVoiceAgentStore } from "@/stores/voiceAgent";
import {
  deferred,
  makeSettings,
  renderWithProviders,
  resetAgentStore,
} from "@/test/fixtures/voiceAgentUi";
import { HttpError, type SettingsResponse, type VoiceEngineState } from "@/types/api";

const motion = vi.hoisted(() => ({ reduced: false }));

vi.mock("framer-motion", async (importOriginal) => {
  const actual = await importOriginal<typeof import("framer-motion")>();
  return { ...actual, useReducedMotion: () => motion.reduced };
});

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchSettings: vi.fn(),
    previewVoice: vi.fn(),
    startVoiceEngine: vi.fn(),
    resetConversation: vi.fn(),
  };
});

const notifyMock = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  info: vi.fn(),
  warning: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({ notify: notifyMock }));

const fetchSettings = vi.mocked(http.fetchSettings);
const previewVoice = vi.mocked(http.previewVoice);
const startVoiceEngine = vi.mocked(http.startVoiceEngine);
const resetConversation = vi.mocked(http.resetConversation);

function renderCard(overrides: Partial<VoiceAgentCardProps> = {}): VoiceAgentCardProps {
  const props: VoiceAgentCardProps = {
    isActive: false,
    llmEnabled: true,
    activating: false,
    deactivating: false,
    hotkeyLabel: "Ctrl+Space",
    onActivate: vi.fn(),
    onDeactivate: vi.fn(),
    onOpenSettings: vi.fn(),
    onEnableLlm: vi.fn(),
    onManageVoiceModel: vi.fn(),
    ...overrides,
  };
  renderWithProviders(<VoiceAgentCard {...props} />);
  return props;
}

function statusList(): HTMLElement {
  return screen.getByRole("list", { name: "Voice Agent status" });
}

describe("VoiceAgentCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    motion.reduced = false;
    resetAgentStore();
    fetchSettings.mockResolvedValue(makeSettings({ voice: "af_heart", speed: 1.25 }));
    previewVoice.mockResolvedValue({ ok: true });
    startVoiceEngine.mockResolvedValue({ ok: true });
    resetConversation.mockResolvedValue(undefined);
  });

  it("renders the title, tagline and clipboard helper without legacy badges", () => {
    renderCard();
    expect(
      screen.getByRole("heading", { name: "Ground Control Voice Agent" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("NEW")).not.toBeInTheDocument();
    expect(screen.getByText("Ask out loud. Get answers out loud.")).toBeInTheDocument();
    expect(
      screen.getByText("Your clipboard is the context."),
    ).toBeInTheDocument();
  });

  it("does not mention screenshots, Win+Shift+S or documents anywhere", () => {
    const { container } = renderWithProviders(
      <VoiceAgentCard
        isActive={false}
        llmEnabled={false}
        activating={false}
        deactivating={false}
        hotkeyLabel="Ctrl+Space"
        onActivate={vi.fn()}
        onDeactivate={vi.fn()}
        onOpenSettings={vi.fn()}
        onEnableLlm={vi.fn()}
        onManageVoiceModel={vi.fn()}
      />,
    );
    const text = container.textContent;
    expect(text).not.toMatch(/screenshot|win\s*\+\s*shift|document/i);
    expect(text).not.toMatch(/Remembers your conversation/);
  });

  it("renders the three short how-to steps", () => {
    renderCard({ hotkeyLabel: "Ctrl+Alt+V" });
    const list = screen.getByRole("list", { name: "How to use the Voice Agent" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("Copy context first (optional)");
    expect(items[1]).toHaveTextContent("Hold Ctrl+Alt+V and ask");
    expect(items[2]).toHaveTextContent("Press again to interrupt");
  });

  it("renders the hotkey as one keycap per key", () => {
    renderCard({ hotkeyLabel: "Ctrl+Alt+V" });
    const list = screen.getByRole("list", { name: "How to use the Voice Agent" });
    const keycaps = Array.from(list.querySelectorAll("kbd")).map((kbd) => kbd.textContent);
    expect(keycaps).toEqual(["Ctrl", "Alt", "V"]);
  });

  it("capitalises lower-case hotkey labels from the settings", () => {
    renderCard({ hotkeyLabel: "ctrl+space" });
    const list = screen.getByRole("list", { name: "How to use the Voice Agent" });
    expect(Array.from(list.querySelectorAll("kbd")).map((kbd) => kbd.textContent)).toEqual([
      "Ctrl",
      "Space",
    ]);
  });

  it("renders a single-key hotkey as one keycap", () => {
    renderCard({ hotkeyLabel: "F9" });
    const list = screen.getByRole("list", { name: "How to use the Voice Agent" });
    expect(Array.from(list.querySelectorAll("kbd")).map((kbd) => kbd.textContent)).toEqual(["F9"]);
  });

  it("falls back to plain text while the hotkey is unknown", () => {
    renderCard({ hotkeyLabel: "your hotkey" });
    const list = screen.getByRole("list", { name: "How to use the Voice Agent" });
    expect(list.querySelectorAll("kbd")).toHaveLength(0);
    expect(within(list).getAllByRole("listitem")[1]).toHaveTextContent("Hold your hotkey and ask");
  });

  it.each<[VoiceEngineState | null, string]>([
    ["ready", "Voice ready"],
    ["loading", "Loading voice…"],
    ["stopped", "Voice idle"],
    [null, "Voice idle"],
    ["unavailable", "Voice not installed"],
    ["error", "Voice unavailable"],
  ])("shows the engine chip for %s", (engineState, label) => {
    useVoiceAgentStore.setState({ engineState });
    renderCard();
    expect(within(statusList()).getByText(label)).toBeInTheDocument();
  });

  it("shows LLM on / off chips", () => {
    renderCard({ llmEnabled: true });
    expect(within(statusList()).getByText("LLM on")).toBeInTheDocument();
  });

  it("never shows how many exchanges are remembered (memory works internally)", () => {
    useVoiceAgentStore.setState({ memory: { turns: 2, max: 5 } });
    renderCard();
    expect(screen.queryByText(/remembered/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/2\/5/)).not.toBeInTheDocument();
  });

  it("blocks activation and preview when Kokoro is unavailable", async () => {
    useVoiceAgentStore.setState({ engineState: "unavailable" });
    const props = renderCard();
    expect(screen.getByRole("button", { name: "Activate" })).toBeDisabled();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Preview voice" })).toBeDisabled(),
    );
    expect(
      screen.getByText("Download Kokoro-82M in Models to enable spoken answers."),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open Models" }));
    expect(props.onManageVoiceModel).toHaveBeenCalledTimes(1);
  });

  it("blocks activation when the LLM is disabled", () => {
    renderCard({ llmEnabled: false });
    expect(screen.getByRole("button", { name: "Activate" })).toBeDisabled();
  });

  it("calls onActivate when Activate is clicked", () => {
    const props = renderCard();
    fireEvent.click(screen.getByRole("button", { name: "Activate" }));
    expect(props.onActivate).toHaveBeenCalledTimes(1);
  });

  it("shows a disabled spinner button while activating", () => {
    const props = renderCard({ activating: true });
    const button = screen.getByRole("button", { name: /Activating/ });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    fireEvent.click(button);
    expect(props.onActivate).not.toHaveBeenCalled();
  });

  it("shows the active status and an explicit turn off button", () => {
    const props = renderCard({ isActive: true });
    expect(screen.getByRole("status")).toHaveTextContent("Active");
    expect(screen.queryByRole("button", { name: "Activate" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Turn off" }));
    expect(props.onDeactivate).toHaveBeenCalledTimes(1);
  });

  it("shows a spinner while Voice Agent is turning off", () => {
    renderCard({ isActive: true, deactivating: true });
    expect(screen.getByRole("button", { name: "Turn off" })).toBeDisabled();
  });

  it("keeps every control the same compact height (h-10)", () => {
    renderCard();
    for (const name of ["Activate", "Settings", "Preview voice"]) {
      expect(screen.getByRole("button", { name })).toHaveClass("h-10");
    }
  });

  it("opens settings", () => {
    const props = renderCard();
    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(props.onOpenSettings).toHaveBeenCalledTimes(1);
  });

  it("previews the configured voice at the configured speed", async () => {
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() =>
      expect(previewVoice).toHaveBeenCalledWith("af_heart", 1.25, "http://127.0.0.1:8741"),
    );
    expect(notifyMock.error).not.toHaveBeenCalled();
  });

  it("disables preview while a preview request is in flight", async () => {
    const pending = deferred<{ ok: boolean }>();
    previewVoice.mockReturnValue(pending.promise);
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() => expect(button).toBeDisabled());
    pending.resolve({ ok: true });
    await waitFor(() => expect(button).toBeEnabled());
  });

  it("explains a 409 and starts the voice engine", async () => {
    previewVoice.mockRejectedValue(new HttpError(409, "Conflict", "Voice engine is loading"));
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Voice is still loading", expect.any(String)),
    );
    expect(startVoiceEngine).toHaveBeenCalledWith("http://127.0.0.1:8741");
  });

  it("reports a missing Kokoro model without retrying startup", async () => {
    previewVoice.mockRejectedValue(
      new HttpError(412, "Precondition Failed", "Kokoro-82M is not installed"),
    );
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith(
        "Voice model not installed",
        "Kokoro-82M is not installed",
      ),
    );
    expect(startVoiceEngine).not.toHaveBeenCalled();
  });

  it("reports when the voice engine cannot be started after a 409", async () => {
    previewVoice.mockRejectedValue(new HttpError(409, "Conflict", "loading"));
    startVoiceEngine.mockRejectedValue(new Error("engine broke"));
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't start the voice engine", "engine broke"),
    );
  });

  it("reports other preview failures", async () => {
    previewVoice.mockRejectedValue(new HttpError(500, "Server Error", "boom"));
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() => expect(notifyMock.error).toHaveBeenCalledWith("Couldn't preview voice", "boom"));
    expect(startVoiceEngine).not.toHaveBeenCalled();
  });

  it("keeps preview disabled while settings are loading", () => {
    fetchSettings.mockReturnValue(new Promise<SettingsResponse>(() => undefined));
    renderCard();
    const button = screen.getByRole("button", { name: "Preview voice" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
  });

  it("shows an error chip and disables preview when settings fail to load", async () => {
    fetchSettings.mockRejectedValue(new Error("offline"));
    renderCard();
    expect(await screen.findByText("Voice settings unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Preview voice" })).toBeDisabled();
  });

  it("keeps conversation reset inside the conversation workspace", () => {
    renderCard();
    expect(screen.queryByRole("button", { name: "New conversation" })).not.toBeInTheDocument();
  });

  it("shows the LLM callout and chip when the LLM is off", () => {
    const props = renderCard({ llmEnabled: false });
    expect(within(statusList()).getByText("LLM off")).toBeInTheDocument();
    const callout = screen.getByRole("note");
    expect(callout).toHaveTextContent("Enable the LLM to use the Voice Agent");
    fireEvent.click(within(callout).getByRole("button", { name: "Enable LLM" }));
    expect(props.onEnableLlm).toHaveBeenCalledTimes(1);
  });

  it("hides the LLM callout when the LLM is on", () => {
    renderCard({ llmEnabled: true });
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });

  it("drives the orb from the store phase", () => {
    useVoiceAgentStore.setState({ phase: "speaking", level: 0.7 });
    const { container } = renderWithProviders(
      <VoiceAgentCard
        isActive
        llmEnabled
        activating={false}
        deactivating={false}
        hotkeyLabel="F9"
        onActivate={vi.fn()}
        onDeactivate={vi.fn()}
        onOpenSettings={vi.fn()}
        onEnableLlm={vi.fn()}
        onManageVoiceModel={vi.fn()}
      />,
    );
    expect(container.querySelector("[data-phase]")).toHaveAttribute("data-phase", "speaking");
  });

  it("uses the static five-bar meter for the idle phase", () => {
    motion.reduced = true;
    const { container } = renderWithProviders(
      <VoiceAgentCard
        isActive={false}
        llmEnabled
        activating={false}
        deactivating={false}
        hotkeyLabel="F9"
        onActivate={vi.fn()}
        onDeactivate={vi.fn()}
        onOpenSettings={vi.fn()}
        onEnableLlm={vi.fn()}
        onManageVoiceModel={vi.fn()}
      />,
    );
    expect(screen.getByRole("heading", { name: "Ground Control Voice Agent" })).toBeInTheDocument();
    expect(container.querySelector("[data-phase]")).toHaveAttribute("data-phase", "idle");
    expect(container.querySelector("[data-voice-bars]")).toHaveAttribute("data-voice-bars", "idle");
  });
});
