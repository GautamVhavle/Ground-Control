/**
 * Unit tests for the VoiceAgentSettingsDialog.
 */

import { describe, expect, it, beforeEach, afterEach, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { VoiceAgentSettingsDialog } from "@/components/voice-agent/VoiceAgentSettingsDialog";
import * as http from "@/services/http";
import { VOICE_AGENT_SETTINGS_FIXTURE } from "@/test/fixtures/voiceAgent";
import {
  deferred,
  makeSettings,
  renderWithProviders,
  VOICES_FIXTURE,
} from "@/test/fixtures/voiceAgentUi";
import {
  HttpError,
  type AgentStatus,
  type AudioOutputDeviceListResponse,
  type SettingsResponse,
  type VoiceInfo,
} from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchSettings: vi.fn(),
    patchSettings: vi.fn(),
    fetchVoices: vi.fn(),
    fetchAgentStatus: vi.fn(),
    fetchAudioOutputDevices: vi.fn(),
    resetConversation: vi.fn(),
    previewVoice: vi.fn(),
    startVoiceEngine: vi.fn(),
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
const patchSettings = vi.mocked(http.patchSettings);
const fetchVoices = vi.mocked(http.fetchVoices);
const fetchAgentStatus = vi.mocked(http.fetchAgentStatus);
const fetchAudioOutputDevices = vi.mocked(http.fetchAudioOutputDevices);
const resetConversation = vi.mocked(http.resetConversation);

const DEFAULT_PROMPT = "You are a calm, concise assistant.";

const STATUS: AgentStatus = {
  engine_state: "ready",
  engine_error: null,
  thinking: false,
  speaking: false,
  conversation_id: "c1",
  turns: 0,
  max_turns: 5,
  last_question: null,
  last_answer: null,
  default_system_prompt: DEFAULT_PROMPT,
};

const DEVICES: AudioOutputDeviceListResponse = {
  devices: [
    {
      id: "spk-1",
      name: "Desk Speakers",
      host_api: "WASAPI",
      is_default: true,
      max_output_channels: 2,
      default_sample_rate: 48000,
    },
    {
      id: "hp-1",
      name: "Headphones",
      host_api: "WASAPI",
      is_default: false,
      max_output_channels: 2,
      default_sample_rate: 48000,
    },
  ],
  default_device_id: "spk-1",
};

interface Rendered {
  onOpenChange: ReturnType<typeof vi.fn>;
}

function renderDialog(open = true): Rendered {
  const onOpenChange = vi.fn();
  renderWithProviders(<VoiceAgentSettingsDialog open={open} onOpenChange={onOpenChange} />);
  return { onOpenChange };
}

async function waitForForm(): Promise<HTMLElement> {
  return screen.findByRole("textbox", { name: "System prompt" });
}

function saveButton(): HTMLElement {
  return screen.getByRole("button", { name: "Save" });
}

describe("VoiceAgentSettingsDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Radix Select relies on pointer-capture APIs that jsdom lacks.
    Element.prototype.hasPointerCapture = () => false;
    Element.prototype.releasePointerCapture = () => undefined;
    fetchSettings.mockResolvedValue(makeSettings());
    fetchVoices.mockResolvedValue(VOICES_FIXTURE);
    fetchAgentStatus.mockResolvedValue(STATUS);
    fetchAudioOutputDevices.mockResolvedValue(DEVICES);
    patchSettings.mockImplementation((patch) =>
      Promise.resolve(makeSettings(patch.voice_agent ?? {})),
    );
    resetConversation.mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders nothing and fetches nothing while closed", () => {
    renderDialog(false);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetchSettings).not.toHaveBeenCalled();
  });

  it("renders the dialog with all sections", async () => {
    renderDialog();
    expect(screen.getByRole("dialog", { name: "Voice Agent settings" })).toBeInTheDocument();
    await waitForForm();
    for (const name of ["Personality", "Voice", "Memory & context", "Playback"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
  });

  it("shows a skeleton while settings load", () => {
    fetchSettings.mockReturnValue(new Promise<SettingsResponse>(() => undefined));
    renderDialog();
    expect(screen.getByRole("status", { name: "Loading Voice Agent settings" })).toBeInTheDocument();
    expect(saveButton()).toBeDisabled();
  });

  it("shows an error state with Retry when settings fail to load", async () => {
    fetchSettings.mockRejectedValueOnce(new Error("backend offline"));
    renderDialog();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Couldn't load the Voice Agent settings.");
    expect(alert).toHaveTextContent("backend offline");
    fireEvent.click(within(alert).getByRole("button", { name: "Retry" }));
    await waitForForm();
    expect(fetchSettings).toHaveBeenCalledTimes(2);
  });

  it("initialises the form from the saved settings", async () => {
    renderDialog();
    const prompt = await waitForForm();
    expect(prompt).toHaveValue(VOICE_AGENT_SETTINGS_FIXTURE.system_prompt);
    expect(
      screen.getByText(`${VOICE_AGENT_SETTINGS_FIXTURE.system_prompt.length}/8000`),
    ).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Speaking speed" })).toHaveValue("1");
    expect(screen.getByText("1.00×")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /^Balanced/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText("Remembers the last 5 exchanges (default 5)")).toBeInTheDocument();
    expect(screen.getByText("90%")).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Show live captions" })).toBeChecked();
    expect(screen.getByRole("combobox", { name: "Output device" })).toHaveTextContent(
      "Same as audio output",
    );
    expect(
      screen.getByRole("combobox", { name: "Start a new conversation after" }),
    ).toHaveTextContent("30 minutes");
    expect(await screen.findByRole("radio", { name: /^Heart/ })).toHaveAttribute(
      "aria-checked",
      "true",
    );
  });

  it("keeps Save disabled until something changes", async () => {
    renderDialog();
    await waitForForm();
    expect(saveButton()).toBeDisabled();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    expect(saveButton()).toBeEnabled();
    expect(screen.getByText("You have unsaved changes.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    expect(saveButton()).toBeDisabled();
  });

  it("saves the full edited form and closes", async () => {
    const { onOpenChange } = renderDialog();
    const prompt = await waitForForm();

    fireEvent.change(prompt, { target: { value: "Be brief." } });
    expect(screen.getByText("9/8000")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("slider", { name: "Speaking speed" }), {
      target: { value: "1.5" },
    });
    expect(screen.getByText("1.50×")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /^Detailed/ }));
    fireEvent.change(screen.getByRole("slider", { name: "Memory" }), { target: { value: "1" } });
    expect(screen.getByText("Remembers the last 1 exchange (default 5)")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("slider", { name: "Volume" }), { target: { value: "40" } });
    fireEvent.click(
      screen.getByRole("switch", { name: "Use copied text, screenshots and documents" }),
    );
    fireEvent.click(
      screen.getByRole("switch", { name: "Remember the last screenshot for follow-ups" }),
    );
    fireEvent.click(screen.getByRole("switch", { name: "Stop speaking when I press the hotkey" }));
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.click(await screen.findByRole("radio", { name: /^Emma/ }));

    fireEvent.click(saveButton());

    await waitFor(() => expect(notifyMock.success).toHaveBeenCalledWith("Voice Agent settings saved"));
    expect(patchSettings).toHaveBeenCalledWith(
      {
        voice_agent: {
          ...VOICE_AGENT_SETTINGS_FIXTURE,
          system_prompt: "Be brief.",
          speed: 1.5,
          answer_length: "detailed",
          memory_turns: 1,
          volume: 0.4,
          include_clipboard_context: false,
          remember_last_image: true,
          interrupt_on_hotkey: false,
          show_captions: false,
          voice: "bf_emma",
        },
      },
      "http://127.0.0.1:8741",
    );
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("invalidates the settings query after saving", async () => {
    renderDialog();
    await waitForForm();
    expect(fetchSettings).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.click(saveButton());
    await waitFor(() => expect(fetchSettings).toHaveBeenCalledTimes(2));
  });

  it("shows a spinner and disables Save while saving", async () => {
    const pending = deferred<SettingsResponse>();
    patchSettings.mockReturnValue(pending.promise);
    renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.click(saveButton());
    await waitFor(() => expect(saveButton()).toHaveAttribute("aria-busy", "true"));
    expect(saveButton()).toBeDisabled();
    pending.resolve(makeSettings());
    await waitFor(() => expect(notifyMock.success).toHaveBeenCalled());
  });

  it("shows a 422 validation message inline and stays open", async () => {
    patchSettings.mockRejectedValue(
      new HttpError(422, "Unprocessable Entity", "speed must be between 0.5 and 2.0"),
    );
    const { onOpenChange } = renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.click(saveButton());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("speed must be between 0.5 and 2.0");
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(notifyMock.success).not.toHaveBeenCalled();

    // Editing again clears the inline error.
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows other save failures inline", async () => {
    patchSettings.mockRejectedValue(new HttpError(0, "NetworkError", "Failed to connect"));
    renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.click(saveButton());
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Couldn't save settings: Failed to connect",
    );
  });

  it("resets the system prompt to the default", async () => {
    renderDialog();
    const prompt = await waitForForm();
    const reset = screen.getByRole("button", { name: "Reset to default" });
    await waitFor(() => expect(reset).toBeEnabled());
    fireEvent.click(reset);
    expect(prompt).toHaveValue(DEFAULT_PROMPT);
    expect(screen.getByText(`${DEFAULT_PROMPT.length}/8000`)).toBeInTheDocument();
  });

  it("disables Reset to default until the agent status is known", async () => {
    fetchAgentStatus.mockReturnValue(new Promise<AgentStatus>(() => undefined));
    renderDialog();
    await waitForForm();
    expect(screen.getByRole("button", { name: "Reset to default" })).toBeDisabled();
  });

  it("limits the system prompt to 8000 characters", async () => {
    renderDialog();
    const prompt = await waitForForm();
    expect(prompt).toHaveAttribute("maxLength", "8000");
  });

  it("changes answer length with arrow keys", async () => {
    renderDialog();
    await waitForForm();
    const balanced = screen.getByRole("radio", { name: /^Balanced/ });
    fireEvent.keyDown(balanced, { key: "ArrowRight" });
    expect(screen.getByRole("radio", { name: /^Detailed/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: /^Detailed/ })).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("radio", { name: /^Detailed/ }), { key: "ArrowDown" });
    expect(screen.getByRole("radio", { name: /^Short/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(screen.getByRole("radio", { name: /^Short/ }), { key: "ArrowLeft" });
    expect(screen.getByRole("radio", { name: /^Detailed/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(screen.getByRole("radio", { name: /^Detailed/ }), { key: "ArrowUp" });
    expect(screen.getByRole("radio", { name: /^Balanced/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(screen.getByRole("radio", { name: /^Balanced/ }), { key: "Tab" });
    expect(screen.getByRole("radio", { name: /^Balanced/ })).toHaveAttribute("aria-checked", "true");
  });

  it("picks an idle-reset period from the select", async () => {
    renderDialog();
    await waitForForm();
    const trigger = screen.getByRole("combobox", { name: "Start a new conversation after" });
    fireEvent.keyDown(trigger, { key: "Enter" });
    fireEvent.keyDown(await screen.findByRole("option", { name: "Never" }), { key: "Enter" });
    await waitFor(() => expect(trigger).toHaveTextContent("Never"));
    fireEvent.click(saveButton());
    await waitFor(() => expect(patchSettings).toHaveBeenCalled());
    expect(patchSettings.mock.calls[0]?.[0].voice_agent?.idle_reset_minutes).toBe(0);
  });

  it("shows a non-standard idle-reset period as its own option", async () => {
    fetchSettings.mockResolvedValue(makeSettings({ idle_reset_minutes: 10 }));
    renderDialog();
    await waitForForm();
    expect(
      screen.getByRole("combobox", { name: "Start a new conversation after" }),
    ).toHaveTextContent("10 minutes");
  });

  it("picks an output device and back to the default", async () => {
    renderDialog();
    await waitForForm();
    const trigger = screen.getByRole("combobox", { name: "Output device" });
    fireEvent.keyDown(trigger, { key: "Enter" });
    expect(await screen.findByRole("option", { name: "Desk Speakers (system default)" })).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("option", { name: "Headphones" }), { key: "Enter" });
    await waitFor(() => expect(trigger).toHaveTextContent("Headphones"));

    fireEvent.click(saveButton());
    await waitFor(() => expect(patchSettings).toHaveBeenCalled());
    expect(patchSettings.mock.calls[0]?.[0].voice_agent?.output_device_id).toBe("hp-1");
  });

  it("maps 'Same as audio output' to null", async () => {
    fetchSettings.mockResolvedValue(makeSettings({ output_device_id: "hp-1" }));
    renderDialog();
    await waitForForm();
    const trigger = screen.getByRole("combobox", { name: "Output device" });
    await waitFor(() => expect(trigger).toHaveTextContent("Headphones"));
    fireEvent.keyDown(trigger, { key: "Enter" });
    fireEvent.keyDown(await screen.findByRole("option", { name: "Same as audio output" }), {
      key: "Enter",
    });
    fireEvent.click(saveButton());
    await waitFor(() => expect(patchSettings).toHaveBeenCalled());
    expect(patchSettings.mock.calls[0]?.[0].voice_agent?.output_device_id).toBeNull();
  });

  it("shows a saved device that is no longer connected", async () => {
    fetchSettings.mockResolvedValue(makeSettings({ output_device_id: "usb-gone" }));
    renderDialog();
    await waitForForm();
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "Output device" })).toHaveTextContent(
        "Unavailable device",
      ),
    );
  });

  it("explains when output devices cannot be listed", async () => {
    fetchAudioOutputDevices.mockRejectedValue(new Error("no audio"));
    renderDialog();
    await waitForForm();
    expect(await screen.findByText(/Couldn't list output devices/)).toBeInTheDocument();
  });

  it("shows a voice skeleton while voices load", async () => {
    fetchVoices.mockReturnValue(new Promise<VoiceInfo[]>(() => undefined));
    renderDialog();
    await waitForForm();
    expect(screen.getByRole("status", { name: "Loading voices" })).toBeInTheDocument();
  });

  it("offers a retry when voices fail to load", async () => {
    fetchVoices.mockRejectedValueOnce(new Error("nope"));
    renderDialog();
    await waitForForm();
    fireEvent.click(await screen.findByRole("button", { name: "Retry voices" }));
    expect(await screen.findByRole("radiogroup", { name: "Voice" })).toBeInTheDocument();
  });

  it("clears the conversation", async () => {
    renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("button", { name: "Clear conversation now" }));
    await waitFor(() =>
      expect(notifyMock.success).toHaveBeenCalledWith("Conversation cleared", expect.any(String)),
    );
    expect(resetConversation).toHaveBeenCalledWith("http://127.0.0.1:8741");
  });

  it("reports a failed conversation clear", async () => {
    resetConversation.mockRejectedValue(new Error("busy"));
    renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("button", { name: "Clear conversation now" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't clear the conversation", "busy"),
    );
  });

  it("closes without confirmation when nothing changed", async () => {
    const confirm = vi.spyOn(window, "confirm");
    const { onOpenChange } = renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(confirm).not.toHaveBeenCalled();
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("asks before discarding unsaved changes and stays open when declined", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { onOpenChange } = renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("switch", { name: "Show live captions" })).not.toBeChecked();
  });

  it("discards unsaved changes when confirmed (Escape key)", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const { onOpenChange } = renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("switch", { name: "Show live captions" }));
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("closes from the X button", async () => {
    const { onOpenChange } = renderDialog();
    await waitForForm();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
