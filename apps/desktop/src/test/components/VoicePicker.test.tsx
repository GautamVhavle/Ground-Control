/**
 * Unit tests for the VoicePicker radio list.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { VoicePicker, type VoicePickerProps } from "@/components/voice-agent/VoicePicker";
import * as http from "@/services/http";
import { deferred, renderWithProviders, VOICES_FIXTURE } from "@/test/fixtures/voiceAgentUi";
import { HttpError } from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return { ...actual, previewVoice: vi.fn(), startVoiceEngine: vi.fn() };
});

const notifyMock = vi.hoisted(() => ({
  error: vi.fn(),
  success: vi.fn(),
  info: vi.fn(),
  warning: vi.fn(),
}));

vi.mock("@/stores/notifications", () => ({ notify: notifyMock }));

const previewVoice = vi.mocked(http.previewVoice);
const startVoiceEngine = vi.mocked(http.startVoiceEngine);

function renderPicker(overrides: Partial<VoicePickerProps> = {}): VoicePickerProps {
  const props: VoicePickerProps = {
    voices: VOICES_FIXTURE,
    value: "af_heart",
    speed: 1.1,
    onChange: vi.fn(),
    ...overrides,
  };
  renderWithProviders(<VoicePicker {...props} />);
  return props;
}

function radio(name: RegExp): HTMLElement {
  return screen.getByRole("radio", { name });
}

describe("VoicePicker", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    previewVoice.mockResolvedValue({ ok: true });
    startVoiceEngine.mockResolvedValue({ ok: true });
  });

  it("renders a radiogroup with every voice", () => {
    renderPicker();
    const group = screen.getByRole("radiogroup", { name: "Voice" });
    expect(within(group).getAllByRole("radio")).toHaveLength(VOICES_FIXTURE.length);
  });

  it("groups by language with English groups first and marks beta groups", () => {
    renderPicker();
    const groups = screen.getAllByRole("group");
    const names = groups.map((g) => g.getAttribute("aria-labelledby"));
    expect(names).toHaveLength(4);
    const labels = groups.map((g) => {
      const id = g.getAttribute("aria-labelledby") ?? "";
      return document.getElementById(id)?.textContent;
    });
    expect(labels).toEqual(["American English", "British English", "French", "JapaneseBeta"]);
    expect(within(groups[3] ?? document.body).getByText("Beta")).toBeInTheDocument();
  });

  it("describes gender and grade in each radio's name", () => {
    renderPicker();
    expect(radio(/^Heart, female, grade A$/)).toBeInTheDocument();
    expect(radio(/^Adam, male$/)).toBeInTheDocument();
  });

  it("marks the selected voice as checked and makes it the tab stop", () => {
    renderPicker({ value: "bf_emma" });
    const emma = radio(/Emma/);
    expect(emma).toHaveAttribute("aria-checked", "true");
    expect(emma).toHaveAttribute("tabindex", "0");
    expect(radio(/Heart/)).toHaveAttribute("aria-checked", "false");
    expect(radio(/Heart/)).toHaveAttribute("tabindex", "-1");
  });

  it("clips the preview hover state inside the selected voice row", () => {
    renderPicker();
    const row = radio(/Heart/).parentElement;
    expect(row).toHaveClass("overflow-hidden", "rounded-lg", "pr-1");
    expect(screen.getByRole("button", { name: "Preview Heart" })).toHaveClass(
      "h-10",
      "w-10",
      "rounded-lg",
      "hover:bg-white/[0.07]",
    );
  });

  it("uses the first visible voice as tab stop when the value is not listed", () => {
    renderPicker({ value: "zz_unknown" });
    expect(radio(/Heart/)).toHaveAttribute("tabindex", "0");
  });

  it("selects a voice on click", () => {
    const props = renderPicker();
    fireEvent.click(radio(/Siwis/));
    expect(props.onChange).toHaveBeenCalledWith("ff_siwis");
  });

  it("moves selection with arrow keys, wrapping at the ends", () => {
    const props = renderPicker();
    // Order: Heart, Adam, Emma, Siwis, Alpha
    fireEvent.keyDown(radio(/Heart/), { key: "ArrowDown" });
    expect(props.onChange).toHaveBeenLastCalledWith("am_adam");
    expect(radio(/Adam/)).toHaveFocus();
    fireEvent.keyDown(radio(/Heart/), { key: "ArrowUp" });
    expect(props.onChange).toHaveBeenLastCalledWith("jf_alpha");
    fireEvent.keyDown(radio(/Alpha/), { key: "ArrowRight" });
    expect(props.onChange).toHaveBeenLastCalledWith("af_heart");
    fireEvent.keyDown(radio(/Adam/), { key: "ArrowLeft" });
    expect(props.onChange).toHaveBeenLastCalledWith("af_heart");
  });

  it("supports Home, End, Space and Enter and ignores other keys", () => {
    const props = renderPicker();
    fireEvent.keyDown(radio(/Emma/), { key: "End" });
    expect(props.onChange).toHaveBeenLastCalledWith("jf_alpha");
    fireEvent.keyDown(radio(/Emma/), { key: "Home" });
    expect(props.onChange).toHaveBeenLastCalledWith("af_heart");
    fireEvent.keyDown(radio(/Siwis/), { key: " " });
    expect(props.onChange).toHaveBeenLastCalledWith("ff_siwis");
    fireEvent.keyDown(radio(/Adam/), { key: "Enter" });
    expect(props.onChange).toHaveBeenLastCalledWith("am_adam");
    const calls = vi.mocked(props.onChange).mock.calls.length;
    fireEvent.keyDown(radio(/Adam/), { key: "a" });
    expect(props.onChange).toHaveBeenCalledTimes(calls);
  });

  it("filters by name, language and multiple terms", () => {
    renderPicker();
    const search = screen.getByRole("searchbox", { name: "Search voices" });
    fireEvent.change(search, { target: { value: "emma" } });
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    fireEvent.change(search, { target: { value: "french" } });
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    expect(radio(/Siwis/)).toBeInTheDocument();
    fireEvent.change(search, { target: { value: "american male" } });
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    expect(radio(/Adam/)).toBeInTheDocument();
    fireEvent.change(search, { target: { value: "fem brit" } });
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    expect(radio(/Emma/)).toBeInTheDocument();
  });

  it("shows an empty state with a clear action when nothing matches", () => {
    renderPicker();
    const search = screen.getByRole("searchbox", { name: "Search voices" });
    fireEvent.change(search, { target: { value: "klingon" } });
    expect(screen.getByText("No voices match “klingon”.")).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(screen.getAllByRole("radio")).toHaveLength(VOICES_FIXTURE.length);
  });

  it("shows a helpful message when no voices exist", () => {
    renderPicker({ voices: [] });
    expect(screen.getByText(/No voices are available yet/)).toBeInTheDocument();
  });

  it("previews a voice at the given speed without selecting it", async () => {
    const props = renderPicker({ speed: 1.4 });
    fireEvent.click(screen.getByRole("button", { name: "Preview Emma" }));
    await waitFor(() =>
      expect(previewVoice).toHaveBeenCalledWith("bf_emma", 1.4, "http://127.0.0.1:8741"),
    );
    expect(props.onChange).not.toHaveBeenCalled();
  });

  it("disables all preview buttons while one preview is pending", async () => {
    const pending = deferred<{ ok: boolean }>();
    previewVoice.mockReturnValue(pending.promise);
    renderPicker();
    fireEvent.click(screen.getByRole("button", { name: "Preview Heart" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Preview Adam" })).toBeDisabled());
    pending.resolve({ ok: true });
    await waitFor(() => expect(screen.getByRole("button", { name: "Preview Adam" })).toBeEnabled());
  });

  it("tells the user the voice is still loading on 409", async () => {
    previewVoice.mockRejectedValue(new HttpError(409, "Conflict", "loading"));
    renderPicker();
    fireEvent.click(screen.getByRole("button", { name: "Preview Heart" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Voice is still loading", expect.any(String)),
    );
    expect(startVoiceEngine).toHaveBeenCalled();
  });

  it("reports generic preview errors", async () => {
    previewVoice.mockRejectedValue(new Error("speaker on fire"));
    renderPicker();
    fireEvent.click(screen.getByRole("button", { name: "Preview Heart" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't preview voice", "speaker on fire"),
    );
  });
});
