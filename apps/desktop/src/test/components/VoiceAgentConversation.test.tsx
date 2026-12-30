/** Tests for the persistent Voice Agent conversation workspace. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { VoiceAgentConversation } from "@/components/voice-agent/VoiceAgentConversation";
import * as http from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useVoiceAgentStore } from "@/stores/voiceAgent";
import { renderWithProviders, resetAgentStore } from "@/test/fixtures/voiceAgentUi";
import type { ConversationResponse } from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return {
    ...actual,
    fetchConversation: vi.fn(),
    askAgent: vi.fn(),
    stopAgent: vi.fn(),
    replayAgent: vi.fn(),
    resetConversation: vi.fn(),
  };
});

vi.mock("@/stores/notifications", () => ({
  notify: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

const fetchConversation = vi.mocked(http.fetchConversation);
const askAgent = vi.mocked(http.askAgent);
const stopAgent = vi.mocked(http.stopAgent);
const replayAgent = vi.mocked(http.replayAgent);
const resetConversation = vi.mocked(http.resetConversation);
const clipboardWrite = vi.hoisted(() => vi.fn());

const EMPTY: ConversationResponse = {
  conversation_id: "conversation-1",
  turns: [],
  max_turns: 5,
};

function renderConversation() {
  return renderWithProviders(<VoiceAgentConversation voiceHotkeyLabel="Option + Space" />);
}

describe("VoiceAgentConversation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetAgentStore();
    useConnectionStore.setState({ backendUrl: "http://backend.test" });
    fetchConversation.mockResolvedValue(EMPTY);
    askAgent.mockResolvedValue({ turn_id: "turn-1" });
    stopAgent.mockResolvedValue({ ok: true });
    replayAgent.mockResolvedValue({ ok: true });
    resetConversation.mockResolvedValue(undefined);
    clipboardWrite.mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: clipboardWrite },
    });
  });

  it("shows the saved conversation as readable chat bubbles", async () => {
    fetchConversation.mockResolvedValue({
      ...EMPTY,
      turns: [
        {
          id: 1,
          created_at: "2026-12-31T03:00:00Z",
          question: "Summarize the copied note",
          answer: "**Three** points are ready.",
          interrupted: false,
          context_summary: "note.txt",
        },
      ],
    });
    renderConversation();
    expect(await screen.findByText("Summarize the copied note")).toBeInTheDocument();
    expect(screen.getByText("Three points are ready.")).toBeInTheDocument();
    expect(screen.queryByText("**Three** points are ready.")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await waitFor(() =>
      expect(clipboardWrite).toHaveBeenCalledWith("**Three** points are ready."),
    );
  });

  it("starts an empty conversation with a clear voice hint", async () => {
    renderConversation();
    expect(await screen.findByText("Start a conversation")).toBeInTheDocument();
    expect(screen.getByText("Option + Space")).toBeInTheDocument();
  });

  it("sends a typed follow-up with Enter and clears the draft", async () => {
    renderConversation();
    const input = await screen.findByRole("textbox", { name: "Message Ground Control" });
    fireEvent.change(input, { target: { value: "What should I do next?" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() =>
      expect(askAgent).toHaveBeenCalledWith("What should I do next?", "http://backend.test"),
    );
    expect(input).toHaveValue("");
  });

  it("keeps Shift+Enter for a new line", async () => {
    renderConversation();
    const input = await screen.findByRole("textbox", { name: "Message Ground Control" });
    fireEvent.change(input, { target: { value: "First line" } });
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    expect(askAgent).not.toHaveBeenCalled();
    expect(input).toHaveValue("First line");
  });

  it("shows live listening feedback in the conversation", async () => {
    renderConversation();
    useVoiceAgentStore.setState({ phase: "listening", level: 0.6 });
    expect(await screen.findByText("Listening...")).toBeInTheDocument();
    expect(screen.getAllByText("Listening").length).toBeGreaterThanOrEqual(1);
  });

  it("shows voice loading without presenting the agent as ready", () => {
    useVoiceAgentStore.setState({ engineState: "loading" });
    renderConversation();
    expect(screen.getByText("Loading voice")).toBeInTheDocument();
    expect(screen.queryByText("Ready")).not.toBeInTheDocument();
  });

  it("shows the question, thinking indicator and a working stop control", async () => {
    renderConversation();
    useVoiceAgentStore.setState({ phase: "thinking", question: "Why is the build slow?" });
    expect(await screen.findByText("Why is the build slow?")).toBeInTheDocument();
    expect(screen.getByText("Thinking...")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Stop Voice Agent" }));
    await waitFor(() => expect(stopAgent).toHaveBeenCalledWith("http://backend.test"));
  });

  it("streams plain-text answers while speaking", async () => {
    renderConversation();
    useVoiceAgentStore.setState({
      phase: "speaking",
      question: "How do I reset it?",
      answer: "Press **Option** and say reset.",
    });
    expect(await screen.findByText("Press Option and say reset.")).toBeInTheDocument();
    expect(screen.getByText("Speaking")).toBeInTheDocument();
  });

  it("starts a new chat from the workspace header", async () => {
    renderConversation();
    fireEvent.click(await screen.findByRole("button", { name: "New chat" }));
    await waitFor(() => expect(resetConversation).toHaveBeenCalledWith("http://backend.test"));
  });

  it("replays the last answer", async () => {
    fetchConversation.mockResolvedValue({
      ...EMPTY,
      turns: [
        {
          id: 1,
          created_at: "2026-12-31T03:00:00Z",
          question: "Repeat this",
          answer: "Here it is again.",
          interrupted: false,
          context_summary: null,
        },
      ],
    });
    renderConversation();
    fireEvent.click(await screen.findByRole("button", { name: "Replay last" }));
    await waitFor(() => expect(replayAgent).toHaveBeenCalledWith("http://backend.test"));
  });

  it("shows a retry when conversation history cannot load", async () => {
    fetchConversation.mockRejectedValueOnce(new Error("offline"));
    renderConversation();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Conversation is unavailable");
    expect(alert).toHaveTextContent("offline");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Start a conversation")).toBeInTheDocument();
  });
});
