/**
 * Feeds backend WebSocket events into the Voice Agent store. Mount once at app level.
 *
 * @module hooks/useVoiceAgentEvents
 */

import { useCallback, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";

import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { fetchAgentStatus, fetchLLMModes } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { VOICE_AGENT_MODE_ID, useVoiceAgentStore } from "@/stores/voiceAgent";
import type { WebSocketMessage } from "@/types/api";

/**
 * Subscribe the Voice Agent store to every backend event and seed it from the status API.
 *
 * @returns Whether the Voice Agent transformation is currently active.
 */
export function useVoiceAgentEvents(): boolean {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const status = useConnectionStore((s) => s.status);
  const handleEvent = useVoiceAgentStore((s) => s.handleEvent);
  const applyStatus = useVoiceAgentStore((s) => s.applyStatus);

  const { data: modes } = useQuery({
    queryKey: ["llm-modes", backendUrl],
    queryFn: () => fetchLLMModes(backendUrl),
    enabled: status === "connected",
  });
  const modeActive = modes?.active_mode_id === VOICE_AGENT_MODE_ID;

  const { data: agentStatus } = useQuery({
    queryKey: ["agent-status", backendUrl],
    queryFn: () => fetchAgentStatus(backendUrl),
    enabled: status === "connected",
  });

  useEffect(() => {
    if (agentStatus) applyStatus(agentStatus);
  }, [agentStatus, applyStatus]);

  const onMessage = useCallback(
    (msg: WebSocketMessage) => handleEvent(msg, modeActive),
    [handleEvent, modeActive],
  );
  useWebSocketMessages("*", onMessage);

  return modeActive;
}
