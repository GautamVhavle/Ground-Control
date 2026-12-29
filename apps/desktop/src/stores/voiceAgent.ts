/**
 * Zustand store for the live Ground Control Voice Agent state (listening, thinking, speaking).
 *
 * Driven by WebSocket events through the pure {@link reduceAgentEvent} reducer, so the
 * state survives page navigation and can be unit-tested without React.
 */

import { create } from "zustand";

import type {
  AgentErrorPayload,
  AgentMemory,
  AgentNoticePayload,
  AgentResponseDeltaPayload,
  AgentSpeechFinishedPayload,
  AgentSpeechLevelPayload,
  AgentSpeechStartedPayload,
  AgentStatus,
  AgentTurnCompletedPayload,
  AgentTurnMetrics,
  AgentTurnStartedPayload,
  PipelineResultPayload,
  VoiceEngineState,
  VoiceEngineStatusPayload,
  WebSocketMessage,
} from "@/types/api";

/** Id of the Voice Agent transformation. */
export const VOICE_AGENT_MODE_ID = "voice_agent";

/** What the agent is doing right now. */
export type AgentPhase = "idle" | "listening" | "thinking" | "speaking" | "error";

/** Live Voice Agent state. */
export interface VoiceAgentState {
  phase: AgentPhase;
  /** Turn currently shown; events of other turns are ignored. */
  turnId: string | null;
  question: string;
  /** The answer so far (streams in while thinking/speaking). */
  answer: string;
  /** Smoothed output level 0-1 while speaking. */
  level: number;
  contextSummary: string | null;
  engineState: VoiceEngineState | null;
  engineError: string | null;
  memory: AgentMemory | null;
  /** User-facing error of the last turn, if it failed. */
  lastError: string | null;
  /** True when the last answer could only be shown as text. */
  textOnly: boolean;
  lastMetrics: AgentTurnMetrics | null;
}

/** State before any event arrived. */
export const INITIAL_AGENT_STATE: VoiceAgentState = {
  phase: "idle",
  turnId: null,
  question: "",
  answer: "",
  level: 0,
  contextSummary: null,
  engineState: null,
  engineError: null,
  memory: null,
  lastError: null,
  textOnly: false,
  lastMetrics: null,
};

const LEVEL_SMOOTHING = 0.5;

function isCurrent(state: VoiceAgentState, turnId: string | undefined): boolean {
  return turnId !== undefined && turnId === state.turnId;
}

/**
 * Apply one WebSocket event to the agent state.
 *
 * @param state - Current state.
 * @param msg - Any backend WebSocket message; unrelated messages return `state` unchanged.
 * @param modeActive - Whether the Voice Agent transformation is the active mode.
 * @returns The next state.
 */
export function reduceAgentEvent(
  state: VoiceAgentState,
  msg: WebSocketMessage,
  modeActive: boolean,
): VoiceAgentState {
  switch (msg.type) {
    case "status_update": {
      const status = (msg.payload as { status?: string }).status;
      if (status === "recording_started" && modeActive) {
        return { ...state, phase: "listening", lastError: null, level: 0 };
      }
      if (status === "recording_cancelled" && state.phase === "listening") {
        return { ...state, phase: "idle" };
      }
      return state;
    }
    case "pipeline_skipped":
      return state.phase === "listening" ? { ...state, phase: "idle" } : state;
    case "transcription_result": {
      const payload = msg.payload as Partial<PipelineResultPayload>;
      if (payload.mode_id !== VOICE_AGENT_MODE_ID) return state;
      return { ...state, phase: "thinking", question: payload.raw_text ?? state.question };
    }
    case "agent_turn_started": {
      const p = msg.payload as unknown as AgentTurnStartedPayload;
      return {
        ...state,
        phase: "thinking",
        turnId: p.turn_id,
        question: p.question,
        answer: "",
        level: 0,
        contextSummary: p.context_summary,
        memory: p.memory,
        lastError: null,
        textOnly: false,
      };
    }
    case "agent_response_delta": {
      const p = msg.payload as unknown as AgentResponseDeltaPayload;
      return isCurrent(state, p.turn_id) ? { ...state, answer: p.text } : state;
    }
    case "agent_speech_started": {
      const p = msg.payload as unknown as AgentSpeechStartedPayload;
      return isCurrent(state, p.turn_id) ? { ...state, phase: "speaking" } : state;
    }
    case "agent_speech_level": {
      const p = msg.payload as unknown as AgentSpeechLevelPayload;
      if (!isCurrent(state, p.turn_id) || state.phase !== "speaking") return state;
      const target = Math.min(Math.max(p.level ?? 0, 0), 1);
      return { ...state, level: state.level * LEVEL_SMOOTHING + target * (1 - LEVEL_SMOOTHING) };
    }
    case "agent_speech_finished": {
      const p = msg.payload as unknown as AgentSpeechFinishedPayload;
      if (!isCurrent(state, p.turn_id) || state.phase !== "speaking") return state;
      return { ...state, phase: "thinking", level: 0 };
    }
    case "agent_turn_completed": {
      const p = msg.payload as unknown as AgentTurnCompletedPayload;
      if (!isCurrent(state, p.turn_id)) return state;
      return {
        ...state,
        phase: state.lastError !== null ? "error" : "idle",
        answer: p.answer || state.answer,
        level: 0,
        memory: p.memory,
        textOnly: p.text_only,
        lastMetrics: p.metrics,
      };
    }
    case "agent_error": {
      const p = msg.payload as unknown as AgentErrorPayload;
      return isCurrent(state, p.turn_id) ? { ...state, lastError: p.message } : state;
    }
    case "agent_notice": {
      const p = msg.payload as unknown as AgentNoticePayload;
      if (p.code === "conversation_reset") {
        return { ...INITIAL_AGENT_STATE, engineState: state.engineState, memory: p.memory ?? null };
      }
      if (p.code === "voice_unavailable" && isCurrent(state, p.turn_id)) {
        return { ...state, textOnly: true };
      }
      return state;
    }
    case "voice_engine_status": {
      const p = msg.payload as unknown as VoiceEngineStatusPayload;
      return { ...state, engineState: p.state, engineError: p.error };
    }
    default:
      return state;
  }
}

interface VoiceAgentActions {
  /** Apply a backend WebSocket event. */
  handleEvent: (msg: WebSocketMessage, modeActive: boolean) => void;
  /** Seed engine state and memory from `GET /api/agent/status`. */
  applyStatus: (status: AgentStatus) => void;
  /** Hide the last error (e.g. after the user dismissed it). */
  clearError: () => void;
}

/** Store hook type. */
export type VoiceAgentStore = VoiceAgentState & VoiceAgentActions;

/** Live Voice Agent state. */
export const useVoiceAgentStore = create<VoiceAgentStore>((set) => ({
  ...INITIAL_AGENT_STATE,
  handleEvent: (msg, modeActive) => set((state) => reduceAgentEvent(state, msg, modeActive)),
  applyStatus: (status) =>
    set({
      engineState: status.engine_state,
      engineError: status.engine_error,
      memory: { turns: status.turns, max: status.max_turns },
    }),
  clearError: () =>
    set((state) => ({ lastError: null, phase: state.phase === "error" ? "idle" : state.phase })),
}));
