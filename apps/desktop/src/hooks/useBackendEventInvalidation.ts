/**
 * App-wide cache invalidation driven by backend WebSocket events, so cached
 * queries (30 s `staleTime`) never show data older than the last event.
 */

import { useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import type { WebSocketMessage, WebSocketMessageType } from "@/types/api";

const INVALIDATIONS: Partial<Record<WebSocketMessageType, readonly string[]>> = {
  // Prefix match: also covers ["history", "stats", ...] used by the Productivity page.
  transcription_result: ["history"],
  speech_model_loading: ["speech-status"],
  speech_model_loaded: ["speech-status"],
  speech_model_error: ["speech-status"],
  speech_model_unloaded: ["speech-status"],
  download_complete: ["downloads", "models", "disk-usage", "correction-status"],
  download_error: ["downloads", "models"],
};

/** Invalidate the query keys affected by each backend event. Mount once at the app root. */
export function useBackendEventInvalidation(): void {
  const queryClient = useQueryClient();

  const handler = useCallback(
    (msg: WebSocketMessage) => {
      for (const key of INVALIDATIONS[msg.type] ?? []) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
    [queryClient],
  );

  useWebSocketMessages("*", handler);
}
