/**
 * Unit tests for the Voice Agent store: the pure `reduceAgentEvent` reducer and the
 * store actions.
 */

import { beforeEach, describe, expect, it } from "vitest";

import {
  INITIAL_AGENT_STATE,
  VOICE_AGENT_MODE_ID,
  reduceAgentEvent,
  useVoiceAgentStore,
  type VoiceAgentState,
} from "@/stores/voiceAgent";
import type {
  AgentMemory,
  AgentStatus,
  AgentTurnMetrics,
  WebSocketMessage,
  WebSocketMessageType,
} from "@/types/api";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const TURN = "turn-1";
const MEMORY: AgentMemory = { turns: 2, max: 5 };
const METRICS: AgentTurnMetrics = {
  stt_ms: 120,
  llm_ttft_ms: 300,
  first_audio_ms: 450,
  total_ms: 2100,
  chunks: 3,
};

/** Build a WebSocket message with an arbitrary payload. */
function msg(type: WebSocketMessageType, payload: object = {}): WebSocketMessage {
  return { type, payload: { ...payload } };
}

/** State derived from the initial state with overrides. */
function state(overrides: Partial<VoiceAgentState> = {}): VoiceAgentState {
  return { ...INITIAL_AGENT_STATE, ...overrides };
}

function completed(overrides: object = {}): WebSocketMessage {
  return msg("agent_turn_completed", {
    turn_id: TURN,
    answer: "Final answer",
    interrupted: false,
    error: null,
    text_only: false,
    metrics: METRICS,
    memory: MEMORY,
    ...overrides,
  });
}

// ---------------------------------------------------------------------------
// reduceAgentEvent
// ---------------------------------------------------------------------------

describe("reduceAgentEvent - status_update", () => {
  it("recording_started moves to listening when the mode is active and resets error/level", () => {
    const prev = state({ phase: "error", lastError: "boom", level: 0.7 });
    const next = reduceAgentEvent(prev, msg("status_update", { status: "recording_started" }), true);
    expect(next.phase).toBe("listening");
    expect(next.lastError).toBeNull();
    expect(next.level).toBe(0);
  });

  it("recording_started is ignored when the mode is not active", () => {
    const prev = state({ lastError: "boom" });
    const next = reduceAgentEvent(
      prev,
      msg("status_update", { status: "recording_started" }),
      false,
    );
    expect(next).toBe(prev);
  });

  it("recording_cancelled returns from listening to idle", () => {
    const next = reduceAgentEvent(
      state({ phase: "listening" }),
      msg("status_update", { status: "recording_cancelled" }),
      true,
    );
    expect(next.phase).toBe("idle");
  });

  it("recording_cancelled is a no-op outside listening", () => {
    const prev = state({ phase: "speaking" });
    const next = reduceAgentEvent(
      prev,
      msg("status_update", { status: "recording_cancelled" }),
      true,
    );
    expect(next).toBe(prev);
  });

  it("other statuses return the same state", () => {
    const prev = state({ phase: "listening" });
    expect(reduceAgentEvent(prev, msg("status_update", { status: "recording_stopped" }), true)).toBe(
      prev,
    );
    expect(reduceAgentEvent(prev, msg("status_update"), true)).toBe(prev);
  });
});

describe("reduceAgentEvent - pipeline_skipped", () => {
  it("returns from listening to idle", () => {
    const next = reduceAgentEvent(state({ phase: "listening" }), msg("pipeline_skipped"), true);
    expect(next.phase).toBe("idle");
  });

  it.each(["idle", "thinking", "speaking", "error"] as const)("is a no-op in %s", (phase) => {
    const prev = state({ phase });
    expect(reduceAgentEvent(prev, msg("pipeline_skipped"), true)).toBe(prev);
  });
});

describe("reduceAgentEvent - transcription_result", () => {
  it("moves to thinking with the question for the voice agent mode", () => {
    const next = reduceAgentEvent(
      state({ phase: "listening" }),
      msg("transcription_result", { mode_id: VOICE_AGENT_MODE_ID, raw_text: "What time is it?" }),
      true,
    );
    expect(next.phase).toBe("thinking");
    expect(next.question).toBe("What time is it?");
  });

  it("keeps the previous question when raw_text is missing", () => {
    const next = reduceAgentEvent(
      state({ question: "Earlier" }),
      msg("transcription_result", { mode_id: VOICE_AGENT_MODE_ID }),
      true,
    );
    expect(next.phase).toBe("thinking");
    expect(next.question).toBe("Earlier");
  });

  it.each([{ mode_id: "ask_ai" }, { mode_id: null }, {}])(
    "is ignored for other modes (%o)",
    (payload) => {
      const prev = state({ phase: "listening" });
      expect(reduceAgentEvent(prev, msg("transcription_result", payload), true)).toBe(prev);
    },
  );
});

describe("reduceAgentEvent - agent_turn_started", () => {
  it("starts a fresh turn and resets per-turn fields", () => {
    const prev = state({
      phase: "error",
      turnId: "old",
      answer: "old answer",
      level: 0.9,
      lastError: "boom",
      textOnly: true,
      engineState: "ready",
    });
    const next = reduceAgentEvent(
      prev,
      msg("agent_turn_started", {
        turn_id: TURN,
        question: "Summarise this",
        context_summary: "screenshot",
        memory: MEMORY,
      }),
      true,
    );
    expect(next).toEqual({
      ...prev,
      phase: "thinking",
      turnId: TURN,
      question: "Summarise this",
      answer: "",
      level: 0,
      contextSummary: "screenshot",
      memory: MEMORY,
      lastError: null,
      textOnly: false,
    });
  });
});

describe("reduceAgentEvent - agent_response_delta", () => {
  it("updates the answer for the current turn", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "thinking" }),
      msg("agent_response_delta", { turn_id: TURN, text: "Hello wor" }),
      true,
    );
    expect(next.answer).toBe("Hello wor");
  });

  it("ignores a stale turn", () => {
    const prev = state({ turnId: TURN, answer: "keep" });
    expect(
      reduceAgentEvent(prev, msg("agent_response_delta", { turn_id: "stale", text: "x" }), true),
    ).toBe(prev);
  });

  it("ignores a delta without a turn id even when no turn is running", () => {
    const prev = state();
    expect(reduceAgentEvent(prev, msg("agent_response_delta", { text: "x" }), true)).toBe(prev);
  });
});

describe("reduceAgentEvent - agent_speech_started", () => {
  it("moves to speaking for the current turn", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "thinking" }),
      msg("agent_speech_started", { turn_id: TURN }),
      true,
    );
    expect(next.phase).toBe("speaking");
  });

  it("ignores a stale turn", () => {
    const prev = state({ turnId: TURN, phase: "thinking" });
    expect(reduceAgentEvent(prev, msg("agent_speech_started", { turn_id: "stale" }), true)).toBe(
      prev,
    );
  });
});

describe("reduceAgentEvent - agent_speech_level", () => {
  const speaking = (level: number): VoiceAgentState =>
    state({ turnId: TURN, phase: "speaking", level });

  it("blends the new level 50/50 with the previous one", () => {
    const next = reduceAgentEvent(
      speaking(0.2),
      msg("agent_speech_level", { turn_id: TURN, level: 0.6 }),
      true,
    );
    expect(next.level).toBeCloseTo(0.4);
  });

  it("clamps levels above 1", () => {
    const next = reduceAgentEvent(
      speaking(1),
      msg("agent_speech_level", { turn_id: TURN, level: 5 }),
      true,
    );
    expect(next.level).toBe(1);
  });

  it("clamps negative levels to 0", () => {
    const next = reduceAgentEvent(
      speaking(0),
      msg("agent_speech_level", { turn_id: TURN, level: -3 }),
      true,
    );
    expect(next.level).toBe(0);
  });

  it("treats a null level as 0", () => {
    const next = reduceAgentEvent(
      speaking(0.8),
      msg("agent_speech_level", { turn_id: TURN, level: null }),
      true,
    );
    expect(next.level).toBeCloseTo(0.4);
  });

  it("is ignored when not speaking", () => {
    const prev = state({ turnId: TURN, phase: "thinking", level: 0 });
    expect(
      reduceAgentEvent(prev, msg("agent_speech_level", { turn_id: TURN, level: 1 }), true),
    ).toBe(prev);
  });

  it("is ignored for a stale turn", () => {
    const prev = speaking(0.1);
    expect(
      reduceAgentEvent(prev, msg("agent_speech_level", { turn_id: "stale", level: 1 }), true),
    ).toBe(prev);
  });
});

describe("reduceAgentEvent - agent_speech_finished", () => {
  it("returns to thinking with a zero level", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "speaking", level: 0.6 }),
      msg("agent_speech_finished", { turn_id: TURN, interrupted: false }),
      true,
    );
    expect(next.phase).toBe("thinking");
    expect(next.level).toBe(0);
  });

  it("is ignored when not speaking or for a stale turn", () => {
    const thinking = state({ turnId: TURN, phase: "thinking" });
    expect(
      reduceAgentEvent(thinking, msg("agent_speech_finished", { turn_id: TURN }), true),
    ).toBe(thinking);
    const speaking = state({ turnId: TURN, phase: "speaking" });
    expect(
      reduceAgentEvent(speaking, msg("agent_speech_finished", { turn_id: "stale" }), true),
    ).toBe(speaking);
  });
});

describe("reduceAgentEvent - agent_turn_completed", () => {
  it("moves to idle and records memory, textOnly and metrics", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "speaking", answer: "Partial", level: 0.5 }),
      completed({ text_only: true }),
      true,
    );
    expect(next.phase).toBe("idle");
    expect(next.answer).toBe("Final answer");
    expect(next.level).toBe(0);
    expect(next.memory).toEqual(MEMORY);
    expect(next.textOnly).toBe(true);
    expect(next.lastMetrics).toEqual(METRICS);
  });

  it("falls back to the streamed answer when the final answer is empty", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "thinking", answer: "Streamed" }),
      completed({ answer: "" }),
      true,
    );
    expect(next.answer).toBe("Streamed");
  });

  it("moves to error when the turn reported an error", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "thinking", lastError: "LLM unreachable" }),
      completed({ answer: "", error: "llm_failed" }),
      true,
    );
    expect(next.phase).toBe("error");
    expect(next.lastError).toBe("LLM unreachable");
  });

  it("ignores a stale turn", () => {
    const prev = state({ turnId: TURN, phase: "thinking" });
    expect(reduceAgentEvent(prev, completed({ turn_id: "stale" }), true)).toBe(prev);
  });
});

describe("reduceAgentEvent - agent_error", () => {
  it("sets lastError for the current turn", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN, phase: "thinking" }),
      msg("agent_error", { turn_id: TURN, code: "llm", message: "LLM unreachable" }),
      true,
    );
    expect(next.lastError).toBe("LLM unreachable");
    expect(next.phase).toBe("thinking");
  });

  it("ignores a stale turn", () => {
    const prev = state({ turnId: TURN });
    expect(
      reduceAgentEvent(prev, msg("agent_error", { turn_id: "stale", code: "x", message: "y" }), true),
    ).toBe(prev);
  });
});

describe("reduceAgentEvent - agent_notice", () => {
  it("conversation_reset restores the initial state but keeps the engine state", () => {
    const prev = state({
      phase: "speaking",
      turnId: TURN,
      question: "q",
      answer: "a",
      engineState: "ready",
      engineError: "old",
      memory: MEMORY,
      lastError: "boom",
    });
    const reset: AgentMemory = { turns: 0, max: 5 };
    const next = reduceAgentEvent(
      prev,
      msg("agent_notice", { code: "conversation_reset", memory: reset }),
      true,
    );
    expect(next).toEqual({ ...INITIAL_AGENT_STATE, engineState: "ready", memory: reset });
  });

  it("conversation_reset without memory clears it", () => {
    const next = reduceAgentEvent(
      state({ memory: MEMORY }),
      msg("agent_notice", { code: "conversation_reset" }),
      true,
    );
    expect(next.memory).toBeNull();
  });

  it("voice_unavailable marks the current turn as text-only", () => {
    const next = reduceAgentEvent(
      state({ turnId: TURN }),
      msg("agent_notice", { code: "voice_unavailable", turn_id: TURN }),
      true,
    );
    expect(next.textOnly).toBe(true);
  });

  it("voice_unavailable is ignored for a stale turn", () => {
    const prev = state({ turnId: TURN });
    expect(
      reduceAgentEvent(prev, msg("agent_notice", { code: "voice_unavailable", turn_id: "x" }), true),
    ).toBe(prev);
  });

  it("unknown notice codes return the same state", () => {
    const prev = state({ turnId: TURN });
    expect(reduceAgentEvent(prev, msg("agent_notice", { code: "other", turn_id: TURN }), true)).toBe(
      prev,
    );
  });
});

describe("reduceAgentEvent - voice_engine_status", () => {
  it("sets engine state and error", () => {
    const next = reduceAgentEvent(
      state(),
      msg("voice_engine_status", { state: "error", error: "Model missing" }),
      false,
    );
    expect(next.engineState).toBe("error");
    expect(next.engineError).toBe("Model missing");
  });
});

describe("reduceAgentEvent - unrelated messages", () => {
  it.each(["ping", "pong", "vad_result", "download_progress", "pipeline_started"] as const)(
    "returns the same state object for %s",
    (type) => {
      const prev = state({ phase: "thinking", turnId: TURN });
      expect(reduceAgentEvent(prev, msg(type), true)).toBe(prev);
    },
  );
});

// ---------------------------------------------------------------------------
// Store actions
// ---------------------------------------------------------------------------

const STATUS: AgentStatus = {
  engine_state: "ready",
  engine_error: null,
  thinking: false,
  speaking: false,
  conversation_id: "conv-1",
  turns: 3,
  max_turns: 5,
  last_question: null,
  last_answer: null,
  default_system_prompt: "You are helpful.",
};

describe("useVoiceAgentStore", () => {
  beforeEach(() => {
    useVoiceAgentStore.setState({ ...INITIAL_AGENT_STATE });
  });

  it("handleEvent applies the reducer with the mode flag", () => {
    const { handleEvent } = useVoiceAgentStore.getState();
    handleEvent(msg("status_update", { status: "recording_started" }), false);
    expect(useVoiceAgentStore.getState().phase).toBe("idle");
    handleEvent(msg("status_update", { status: "recording_started" }), true);
    expect(useVoiceAgentStore.getState().phase).toBe("listening");
  });

  it("applyStatus seeds engine state and memory", () => {
    useVoiceAgentStore.getState().applyStatus({ ...STATUS, engine_state: "error", engine_error: "x" });
    const s = useVoiceAgentStore.getState();
    expect(s.engineState).toBe("error");
    expect(s.engineError).toBe("x");
    expect(s.memory).toEqual({ turns: 3, max: 5 });
    expect(s.phase).toBe("idle");
  });

  it("clearError resets an error phase to idle", () => {
    useVoiceAgentStore.setState({ phase: "error", lastError: "boom" });
    useVoiceAgentStore.getState().clearError();
    expect(useVoiceAgentStore.getState().phase).toBe("idle");
    expect(useVoiceAgentStore.getState().lastError).toBeNull();
  });

  it("clearError keeps a non-error phase", () => {
    useVoiceAgentStore.setState({ phase: "speaking", lastError: "boom" });
    useVoiceAgentStore.getState().clearError();
    expect(useVoiceAgentStore.getState().phase).toBe("speaking");
    expect(useVoiceAgentStore.getState().lastError).toBeNull();
  });
});
