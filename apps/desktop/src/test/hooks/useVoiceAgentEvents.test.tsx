/**
 * Unit tests for the useVoiceAgentEvents hook.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import type { ReactElement, ReactNode } from "react";

import { useVoiceAgentEvents } from "@/hooks/useVoiceAgentEvents";
import * as http from "@/services/http";
import { WebSocketClient } from "@/services/websocket";
import { useConnectionStore } from "@/stores/connection";
import { useVoiceAgentStore } from "@/stores/voiceAgent";
import { makeQueryClient, resetAgentStore } from "@/test/fixtures/voiceAgentUi";
import type { AgentStatus, LLMModesListResponse, WebSocketMessage } from "@/types/api";

vi.mock("@/services/http", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/http")>();
  return { ...actual, fetchLLMModes: vi.fn(), fetchAgentStatus: vi.fn() };
});

const fetchLLMModes = vi.mocked(http.fetchLLMModes);
const fetchAgentStatus = vi.mocked(http.fetchAgentStatus);

const STATUS: AgentStatus = {
  engine_state: "ready",
  engine_error: null,
  thinking: false,
  speaking: false,
  conversation_id: "conv-1",
  turns: 2,
  max_turns: 5,
  last_question: null,
  last_answer: null,
  default_system_prompt: "You are helpful.",
};

function modes(activeModeId: string): LLMModesListResponse {
  return { modes: [], active_mode_id: activeModeId };
}

let handlers: ((msg: WebSocketMessage) => void)[] = [];

function emit(msg: WebSocketMessage): void {
  act(() => handlers.forEach((h) => h(msg)));
}

let client = makeQueryClient();

/** Wait until both backend queries have resolved and their effects ran. */
async function settle(): Promise<void> {
  await waitFor(() => {
    expect(client.getQueryData(["llm-modes", "http://backend.test"])).toBeDefined();
    expect(useVoiceAgentStore.getState().engineState).toBe("ready");
  });
}

function wrapper({ children }: { children: ReactNode }): ReactElement {
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  vi.clearAllMocks();
  handlers = [];
  client = makeQueryClient();
  resetAgentStore();
  const ws = new WebSocketClient("ws://test/ws");
  vi.spyOn(ws, "onMessage").mockImplementation((handler) => {
    handlers.push(handler);
    return () => {
      handlers = handlers.filter((h) => h !== handler);
    };
  });
  useConnectionStore.setState({
    status: "connected",
    backendUrl: "http://backend.test",
    client: ws,
  });
  fetchAgentStatus.mockResolvedValue(STATUS);
});

afterEach(() => {
  client.clear();
});

describe("useVoiceAgentEvents", () => {
  it("returns true when the voice agent is the active mode", async () => {
    fetchLLMModes.mockResolvedValue(modes("voice_agent"));
    const { result } = renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();
    expect(result.current).toBe(true);
    expect(fetchLLMModes).toHaveBeenCalledWith("http://backend.test");
  });

  it("returns false for another active mode", async () => {
    fetchLLMModes.mockResolvedValue(modes("ask_ai"));
    const { result } = renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();
    expect(result.current).toBe(false);
  });

  it("seeds the store from the agent status", async () => {
    fetchLLMModes.mockResolvedValue(modes("default"));
    renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();
    expect(useVoiceAgentStore.getState().memory).toEqual({ turns: 2, max: 5 });
    expect(fetchAgentStatus).toHaveBeenCalledWith("http://backend.test");
  });

  it("does not fetch while disconnected", () => {
    useConnectionStore.setState({ status: "disconnected" });
    fetchLLMModes.mockResolvedValue(modes("voice_agent"));
    const { result } = renderHook(() => useVoiceAgentEvents(), { wrapper });
    expect(result.current).toBe(false);
    expect(fetchLLMModes).not.toHaveBeenCalled();
    expect(fetchAgentStatus).not.toHaveBeenCalled();
  });

  it("dispatches recording_started into the store when the mode is active", async () => {
    fetchLLMModes.mockResolvedValue(modes("voice_agent"));
    const { result } = renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();
    expect(result.current).toBe(true);

    emit({ type: "status_update", payload: { status: "recording_started" } });
    expect(useVoiceAgentStore.getState().phase).toBe("listening");
  });

  it("ignores recording_started when the mode is not active", async () => {
    fetchLLMModes.mockResolvedValue(modes("default"));
    renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();

    emit({ type: "status_update", payload: { status: "recording_started" } });
    expect(useVoiceAgentStore.getState().phase).toBe("idle");
  });

  it("dispatches agent events regardless of the active mode", async () => {
    fetchLLMModes.mockResolvedValue(modes("default"));
    renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();
    expect(handlers.length).toBeGreaterThan(0);

    emit({
      type: "agent_turn_started",
      payload: {
        turn_id: "t1",
        question: "Hi?",
        context_summary: null,
        memory: { turns: 1, max: 5 },
      },
    });
    expect(useVoiceAgentStore.getState().phase).toBe("thinking");
    expect(useVoiceAgentStore.getState().question).toBe("Hi?");
  });

  it("unsubscribes from the client on unmount", async () => {
    fetchLLMModes.mockResolvedValue(modes("voice_agent"));
    const { unmount } = renderHook(() => useVoiceAgentEvents(), { wrapper });
    await settle();
    expect(handlers.length).toBeGreaterThan(0);
    unmount();
    expect(handlers).toHaveLength(0);
  });
});
