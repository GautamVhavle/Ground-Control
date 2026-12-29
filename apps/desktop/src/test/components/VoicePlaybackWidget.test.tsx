/**
 * Unit tests for the VoicePlaybackWidget (Dashboard header pill + conversation popover).
 */

import { describe, expect, it, beforeEach, afterEach, vi } from "vitest";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";

import { VoicePlaybackWidget } from "@/components/voice-agent/VoicePlaybackWidget";
import * as http from "@/services/http";
import { useVoiceAgentStore, type VoiceAgentState } from "@/stores/voiceAgent";
import {
  makeSettings,
  renderWithProviders,
  resetAgentStore,
} from "@/test/fixtures/voiceAgentUi";
import type { SettingsResponse } from "@/types/api";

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
    askAgent: vi.fn(),
    stopAgent: vi.fn(),
    replayAgent: vi.fn(),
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
const askAgent = vi.mocked(http.askAgent);
const stopAgent = vi.mocked(http.stopAgent);
const replayAgent = vi.mocked(http.replayAgent);
const resetConversation = vi.mocked(http.resetConversation);

const URL = "http://127.0.0.1:8741";
const PANEL = { name: "Voice Agent conversation" };
const REGION = { name: "Voice Agent" };
const writeText = vi.fn<(text: string) => Promise<void>>();

function setAgent(state: Partial<VoiceAgentState>): void {
  useVoiceAgentStore.setState(state);
}

function renderWidget(modeActive = true): ReturnType<typeof renderWithProviders> {
  return renderWithProviders(<VoicePlaybackWidget modeActive={modeActive} />);
}

/** The pill is the first button in the widget (the panel's buttons come after it). */
function pill(): HTMLElement {
  const first = screen.getAllByRole("button")[0];
  if (!first) throw new Error("Pill not rendered");
  return first;
}

function isOpen(): boolean {
  return pill().getAttribute("aria-expanded") === "true";
}

function panel(): HTMLElement {
  return screen.getByRole("group", PANEL);
}

const ANSWERED: Partial<VoiceAgentState> = {
  phase: "idle",
  turnId: "t1",
  question: "What is the capital of France?",
  answer: "Paris is the capital of France.",
};

const MARKDOWN_ANSWER =
  "1. **Use a Naming Convention**: Be `consistent`.\n2. See [the guide](https://example.com/guide).";

describe("VoicePlaybackWidget", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    motion.reduced = false;
    resetAgentStore();
    fetchSettings.mockResolvedValue(makeSettings());
    askAgent.mockResolvedValue({ turn_id: "t2" });
    stopAgent.mockResolvedValue({ ok: true });
    replayAgent.mockResolvedValue({ ok: true });
    resetConversation.mockResolvedValue(undefined);
    writeText.mockReset().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  // ── Visibility ────────────────────────────────────────────────────────────

  it("renders nothing when the mode is inactive and the agent is idle without an answer", () => {
    renderWidget(false);
    expect(screen.queryByRole("region", REGION)).not.toBeInTheDocument();
  });

  it("appears when the agent becomes busy even if the mode is inactive", () => {
    renderWidget(false);
    act(() => setAgent({ phase: "listening" }));
    expect(screen.getByRole("region", REGION)).toBeInTheDocument();
  });

  it("hides again when the agent returns to idle with no answer", async () => {
    renderWidget(false);
    act(() => setAgent({ phase: "listening" }));
    act(() => setAgent({ phase: "idle" }));
    await waitFor(() => expect(screen.queryByRole("region", REGION)).not.toBeInTheDocument());
  });

  // ── Pill ──────────────────────────────────────────────────────────────────

  it("shows a compact ready pill and no panel when idle", () => {
    setAgent({ engineState: "ready", memory: { turns: 2, max: 5 } });
    renderWidget();
    expect(screen.getByText("Voice Agent ready")).toBeInTheDocument();
    expect(screen.queryByText("2/5")).not.toBeInTheDocument();
    expect(screen.queryByText(/exchanges remembered/i)).not.toBeInTheDocument();
    expect(pill()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("group", PANEL)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop" })).not.toBeInTheDocument();
  });

  it("shows the engine state in the pill when the voice is not ready", () => {
    setAgent({ engineState: "loading" });
    renderWidget();
    expect(screen.getByText("Loading voice…")).toBeInTheDocument();
  });

  it("keeps a fixed-height pill whether or not the panel is open", () => {
    setAgent(ANSWERED);
    renderWidget();
    expect(pill()).toHaveClass("h-11");
    fireEvent.click(pill());
    expect(pill()).toHaveClass("h-11");
  });

  it("toggles the panel from the pill", async () => {
    setAgent({ ...ANSWERED, engineState: "ready" });
    renderWidget();
    expect(isOpen()).toBe(false);
    fireEvent.click(pill());
    expect(isOpen()).toBe(true);
    expect(pill()).toHaveAttribute("aria-controls", panel().id);
    expect(screen.getByRole("log", { name: "Live captions" })).toBeInTheDocument();
    fireEvent.click(pill());
    expect(isOpen()).toBe(false);
    await waitFor(() => expect(screen.queryByRole("group", PANEL)).not.toBeInTheDocument());
  });

  it("shows a hint with the hotkey when opened without any answer", async () => {
    renderWidget();
    fireEvent.click(pill());
    expect(await screen.findByText("Hold Ctrl + Space and ask. The answer shows up here.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Ready");
    expect(screen.queryByRole("button", { name: "Replay answer" })).not.toBeInTheDocument();
  });

  // ── Layout: the panel must never take part in the page flow ───────────────

  it("anchors the panel absolutely under the pill, inside a relative wrapper", () => {
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    const region = screen.getByRole("region", REGION);
    expect(region).toHaveClass("relative");
    expect(region).not.toHaveClass("absolute");
    expect(region).not.toHaveClass("fixed");
    expect(region.contains(panel())).toBe(true);
    for (const cls of ["absolute", "right-0", "top-full", "z-30", "mt-2"]) {
      expect(panel()).toHaveClass(cls);
    }
    expect(panel().className).toMatch(/w-\[380px\]/);
    expect(panel().className).toMatch(/max-w-\[calc\(100vw-2rem\)\]/);
    // The panel is the only thing that may grow; the pill stays the sole in-flow child.
    expect(pill().parentElement).toBe(region);
    expect(pill().className).not.toMatch(/\b(absolute|fixed)\b/);
  });

  it("caps the panel height and scrolls the captions instead of growing", () => {
    setAgent({ ...ANSWERED, answer: "word ".repeat(2000) });
    renderWidget();
    fireEvent.click(pill());
    expect(panel().firstElementChild?.className).toMatch(/max-h-\[22rem\]/);
    expect(screen.getByRole("log", { name: "Live captions" })).toHaveClass("overflow-y-auto");
  });

  // ── Auto-open ─────────────────────────────────────────────────────────────

  it("does not pop open for a stale answer on mount", () => {
    setAgent(ANSWERED);
    renderWidget();
    expect(isOpen()).toBe(false);
  });

  it.each([
    ["listening", "Listening…", "I’m listening"],
    ["thinking", "Thinking…", "Working on it"],
    ["speaking", "Speaking…", "Answering out loud"],
    ["error", "Needs attention", "Something went wrong"],
  ] as const)("is open with the %s state on mount", (phase, pillLabel, eyebrow) => {
    setAgent({ phase, question: "Hello?" });
    renderWidget();
    expect(isOpen()).toBe(true);
    expect(pill()).toHaveTextContent(pillLabel);
    expect(screen.getByRole("status")).toHaveTextContent(eyebrow);
    expect(screen.getByText("“Hello?”")).toBeInTheDocument();
  });

  it.each(["listening", "thinking", "speaking", "error"] as const)(
    "opens by itself when the agent starts %s",
    (phase) => {
      renderWidget();
      expect(isOpen()).toBe(false);
      act(() => setAgent({ phase }));
      expect(isOpen()).toBe(true);
      expect(screen.getByRole("group", PANEL)).toBeInTheDocument();
    },
  );

  it("stays open through thinking and speaking", () => {
    renderWidget();
    act(() => setAgent({ phase: "listening" }));
    act(() => setAgent({ phase: "thinking" }));
    act(() => setAgent({ phase: "speaking", answer: "Hi" }));
    expect(isOpen()).toBe(true);
  });

  // ── Auto-collapse ─────────────────────────────────────────────────────────

  describe("auto-collapse", () => {
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    });

    function finishTurn(): void {
      setAgent({ phase: "speaking", turnId: "t1", answer: "Paris." });
      renderWidget();
      expect(isOpen()).toBe(true);
      act(() => setAgent({ phase: "idle" }));
    }

    it("collapses about 8 seconds after the turn finished", () => {
      finishTurn();
      act(() => void vi.advanceTimersByTime(7900));
      expect(isOpen()).toBe(true);
      act(() => void vi.advanceTimersByTime(200));
      expect(isOpen()).toBe(false);
    });

    it("never collapses while the agent is busy", () => {
      setAgent({ phase: "speaking", answer: "Paris." });
      renderWidget();
      act(() => void vi.advanceTimersByTime(60_000));
      expect(isOpen()).toBe(true);
    });

    it("never collapses while an error is shown", () => {
      setAgent({ phase: "error", question: "Q?", lastError: "Down." });
      renderWidget();
      act(() => void vi.advanceTimersByTime(60_000));
      expect(isOpen()).toBe(true);
    });

    it("restarts the countdown when a new turn begins", () => {
      finishTurn();
      act(() => void vi.advanceTimersByTime(6000));
      act(() => setAgent({ phase: "listening" }));
      act(() => void vi.advanceTimersByTime(60_000));
      expect(isOpen()).toBe(true);
      act(() => setAgent({ phase: "idle" }));
      act(() => void vi.advanceTimersByTime(8100));
      expect(isOpen()).toBe(false);
    });

    it("stays open while the pointer is over the widget, then collapses after it leaves", () => {
      finishTurn();
      const region = screen.getByRole("region", REGION);
      fireEvent.pointerEnter(region);
      act(() => void vi.advanceTimersByTime(60_000));
      expect(isOpen()).toBe(true);
      fireEvent.pointerLeave(region);
      act(() => void vi.advanceTimersByTime(7900));
      expect(isOpen()).toBe(true);
      act(() => void vi.advanceTimersByTime(200));
      expect(isOpen()).toBe(false);
    });

    it("stays open while focus is inside the panel, then collapses after it leaves", () => {
      finishTurn();
      const copy = screen.getByRole("button", { name: "Copy answer" });
      fireEvent.focus(copy);
      act(() => void vi.advanceTimersByTime(60_000));
      expect(isOpen()).toBe(true);
      fireEvent.blur(copy);
      act(() => void vi.advanceTimersByTime(8100));
      expect(isOpen()).toBe(false);
    });

    it("also folds away a panel the user opened by hand", () => {
      setAgent(ANSWERED);
      renderWidget();
      fireEvent.click(pill());
      expect(isOpen()).toBe(true);
      act(() => void vi.advanceTimersByTime(8100));
      expect(isOpen()).toBe(false);
    });
  });

  // ── Closing ───────────────────────────────────────────────────────────────

  it("closes on Escape without stopping the agent", async () => {
    setAgent({ phase: "speaking", answer: "Paris." });
    renderWidget();
    expect(isOpen()).toBe(true);
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(isOpen()).toBe(false);
    await waitFor(() => expect(screen.queryByRole("group", PANEL)).not.toBeInTheDocument());
    expect(stopAgent).not.toHaveBeenCalled();
    expect(useVoiceAgentStore.getState().phase).toBe("speaking");
  });

  it("ignores other keys", () => {
    setAgent({ phase: "speaking", answer: "Paris." });
    renderWidget();
    fireEvent.keyDown(document.body, { key: "a" });
    expect(isOpen()).toBe(true);
  });

  it("returns focus to the pill when Escape is pressed inside the panel", () => {
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    act(() => screen.getByRole("button", { name: "Copy answer" }).focus());
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(pill()).toHaveFocus();
  });

  it("closes on a click outside, but not on a click inside", () => {
    setAgent({ phase: "speaking", answer: "Paris." });
    renderWidget();
    fireEvent.pointerDown(panel());
    expect(isOpen()).toBe(true);
    fireEvent.pointerDown(pill());
    expect(isOpen()).toBe(true);
    fireEvent.pointerDown(document.body);
    expect(isOpen()).toBe(false);
    expect(stopAgent).not.toHaveBeenCalled();
  });

  it("closes from the close button", () => {
    setAgent({ phase: "speaking", answer: "Paris." });
    renderWidget();
    fireEvent.click(screen.getByRole("button", { name: "Close Voice Agent details" }));
    expect(isOpen()).toBe(false);
  });

  it("stays closed between speech chunks of the same answer, and re-opens on a new question", () => {
    setAgent({ ...ANSWERED, phase: "speaking" });
    renderWidget();
    fireEvent.click(screen.getByRole("button", { name: "Close Voice Agent details" }));
    act(() => setAgent({ phase: "thinking" }));
    act(() => setAgent({ phase: "speaking" }));
    expect(isOpen()).toBe(false);
    act(() => setAgent({ phase: "idle" }));
    act(() => setAgent({ phase: "listening" }));
    expect(isOpen()).toBe(true);
  });

  it("re-opens when an idle agent starts thinking (e.g. a typed retry)", () => {
    setAgent(ANSWERED);
    renderWidget();
    expect(isOpen()).toBe(false);
    act(() => setAgent({ phase: "thinking" }));
    expect(isOpen()).toBe(true);
  });

  // ── Controls ──────────────────────────────────────────────────────────────

  it("shows Stop only while thinking or speaking", async () => {
    setAgent({ phase: "speaking", answer: "Partial" });
    renderWidget();
    expect(screen.queryByRole("button", { name: "Replay answer" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(stopAgent).toHaveBeenCalledWith(URL));
    act(() => setAgent({ phase: "idle" }));
    expect(screen.queryByRole("button", { name: "Stop" })).not.toBeInTheDocument();
  });

  it("reports a failed stop", async () => {
    stopAgent.mockRejectedValue(new Error("nope"));
    setAgent({ phase: "thinking" });
    renderWidget();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(notifyMock.error).toHaveBeenCalledWith("Couldn't stop the agent", "nope"));
  });

  it("replays the last answer", async () => {
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    expect(screen.getByRole("status")).toHaveTextContent("Last answer");
    fireEvent.click(screen.getByRole("button", { name: "Replay answer" }));
    await waitFor(() => expect(replayAgent).toHaveBeenCalledWith(URL));
  });

  it("reports a failed replay", async () => {
    replayAgent.mockRejectedValue(new Error("no audio"));
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    fireEvent.click(screen.getByRole("button", { name: "Replay answer" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't replay the answer", "no audio"),
    );
  });

  it("copies the answer", async () => {
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    fireEvent.click(screen.getByRole("button", { name: "Copy answer" }));
    await waitFor(() => expect(notifyMock.success).toHaveBeenCalledWith("Answer copied"));
    expect(writeText).toHaveBeenCalledWith("Paris is the capital of France.");
  });

  it("copies the ORIGINAL markdown, not the plain-text captions", async () => {
    setAgent({ ...ANSWERED, answer: MARKDOWN_ANSWER });
    renderWidget();
    fireEvent.click(pill());
    fireEvent.click(screen.getByRole("button", { name: "Copy answer" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(MARKDOWN_ANSWER));
  });

  it("reports a failed copy", async () => {
    writeText.mockRejectedValue(new Error("denied"));
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    fireEvent.click(screen.getByRole("button", { name: "Copy answer" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't copy the answer", "denied"),
    );
  });

  it("starts a new conversation from the panel", async () => {
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    fireEvent.click(screen.getByRole("button", { name: "New conversation" }));
    await waitFor(() => expect(notifyMock.success).toHaveBeenCalledWith("New conversation started"));
    expect(resetConversation).toHaveBeenCalledWith(URL);
  });

  it("reports a failed conversation reset", async () => {
    resetConversation.mockRejectedValue(new Error("busy"));
    setAgent(ANSWERED);
    renderWidget();
    fireEvent.click(pill());
    fireEvent.click(screen.getByRole("button", { name: "New conversation" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't start a new conversation", "busy"),
    );
  });

  it("gives every control an accessible name and a 44px target", () => {
    setAgent({ ...ANSWERED, phase: "speaking" });
    renderWidget();
    const group = within(panel());
    for (const name of ["Stop", "Copy answer", "New conversation", "Close Voice Agent details"]) {
      expect(group.getByRole("button", { name })).toHaveClass("h-11");
    }
  });

  // ── Captions, context and notes ───────────────────────────────────────────

  it("shows live captions by default while settings load", () => {
    fetchSettings.mockReturnValue(new Promise<SettingsResponse>(() => undefined));
    setAgent({ ...ANSWERED, phase: "speaking" });
    renderWidget();
    const captions = screen.getByRole("log", { name: "Live captions" });
    expect(captions).toHaveAttribute("aria-live", "polite");
    expect(captions).toHaveTextContent("Paris is the capital of France.");
  });

  it("keeps captions on when settings fail to load", async () => {
    fetchSettings.mockRejectedValue(new Error("offline"));
    setAgent({ ...ANSWERED, phase: "speaking" });
    renderWidget();
    await waitFor(() => expect(fetchSettings).toHaveBeenCalled());
    expect(screen.getByRole("log", { name: "Live captions" })).toBeInTheDocument();
  });

  it("hides captions when show_captions is off", async () => {
    fetchSettings.mockResolvedValue(makeSettings({ show_captions: false }));
    setAgent({ ...ANSWERED, phase: "speaking" });
    renderWidget();
    await waitFor(() =>
      expect(screen.queryByRole("log", { name: "Live captions" })).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: "Copy answer" })).toBeInTheDocument();
  });

  it("renders the markdown answer as plain text", () => {
    setAgent({ ...ANSWERED, phase: "speaking", answer: MARKDOWN_ANSWER });
    renderWidget();
    const text = screen.getByRole("log", { name: "Live captions" }).textContent;
    expect(text).toBe("Use a Naming Convention: Be consistent.\nSee the guide.");
    expect(text).not.toMatch(/[*`[\]]|\(http/);
  });

  it("never leaks markdown from a half-streamed answer", () => {
    setAgent({ phase: "speaking", turnId: "t1", answer: "Here is **Use a Nam" });
    renderWidget();
    const captions = screen.getByRole("log", { name: "Live captions" });
    expect(captions).toHaveTextContent("Here is Use a Nam");
    act(() => setAgent({ answer: "Here is **Use a Naming** Convention, see [the gu" }));
    expect(captions).toHaveTextContent("Here is Use a Naming Convention, see the gu");
    expect(captions.textContent).not.toContain("*");
    expect(captions.textContent).not.toContain("[");
  });

  it("updates captions as the answer streams in", () => {
    setAgent({ phase: "speaking", turnId: "t1", answer: "Paris" });
    renderWidget();
    act(() => setAgent({ answer: "Paris is lovely." }));
    expect(screen.getByRole("log", { name: "Live captions" })).toHaveTextContent("Paris is lovely.");
  });

  it("shows a loading skeleton while thinking before any text arrives", () => {
    setAgent({ phase: "thinking", question: "Q?" });
    renderWidget();
    expect(screen.queryByRole("log", { name: "Live captions" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
  });

  it("shows the context chip and the text-only note", () => {
    setAgent({ ...ANSWERED, phase: "speaking", contextSummary: "Copied text (120 words)", textOnly: true });
    renderWidget();
    expect(screen.getByText("Copied text (120 words)")).toBeInTheDocument();
    expect(screen.getByText("📎")).toBeInTheDocument();
    expect(screen.getByText(/answer shown as text only/)).toBeInTheDocument();
  });

  // ── Errors ────────────────────────────────────────────────────────────────

  it("shows the last error and retries the question", async () => {
    setAgent({ phase: "error", question: "What time is it?", lastError: "The LLM timed out." });
    renderWidget();
    expect(screen.getByRole("alert")).toHaveTextContent("The LLM timed out.");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(askAgent).toHaveBeenCalledWith("What time is it?", URL));
    await waitFor(() => expect(useVoiceAgentStore.getState().lastError).toBeNull());
  });

  it("disables Retry when there is no question to ask again", () => {
    setAgent({ phase: "error", question: "", lastError: "Mic failed." });
    renderWidget();
    expect(screen.getByRole("button", { name: "Retry" })).toBeDisabled();
  });

  it("reports a failed retry and keeps the error", async () => {
    askAgent.mockRejectedValue(new Error("still down"));
    setAgent({ phase: "error", question: "Q?", lastError: "Down." });
    renderWidget();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() =>
      expect(notifyMock.error).toHaveBeenCalledWith("Couldn't ask again", "still down"),
    );
    expect(useVoiceAgentStore.getState().lastError).toBe("Down.");
  });

  // ── Reduced motion ────────────────────────────────────────────────────────

  it("opens and closes without animation transforms with reduced motion", async () => {
    motion.reduced = true;
    setAgent({ engineState: "ready" });
    const { container } = renderWidget();
    expect(screen.getByText("Voice Agent ready")).toBeInTheDocument();
    act(() => setAgent({ phase: "speaking", answer: "Hi", level: 0.6 }));
    expect(isOpen()).toBe(true);
    expect(screen.getByText("Speaking…")).toBeInTheDocument();
    expect(container.querySelector("[data-reduced-motion]")).toHaveAttribute(
      "data-reduced-motion",
      "true",
    );
    expect(panel().style.transform).toBe("");
    fireEvent.keyDown(document.body, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("group", PANEL)).not.toBeInTheDocument());
  });
});
