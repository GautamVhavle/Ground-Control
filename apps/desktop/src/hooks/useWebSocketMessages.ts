/**
 * Hook for subscribing to typed WebSocket messages from the backend.
 *
 * @module hooks/useWebSocketMessages
 */

import { useEffect } from "react";

import { useConnectionStore } from "@/stores/connection";
import type { WebSocketMessage, WebSocketMessageType } from "@/types/api";

/**
 * Subscribe to WebSocket messages of a specific type.
 * The callback is called for every matching message while the component is mounted.
 *
 * @param type - The message type to filter for, or `"*"` to receive all messages
 * @param handler - Callback invoked with the full message payload
 */
export function useWebSocketMessages(
  type: WebSocketMessageType | "*",
  handler: (msg: WebSocketMessage) => void,
): void {
  const client = useConnectionStore((s) => s.client);

  useEffect(() => {
    if (!client) return;

    const unsubscribe = client.onMessage((msg: WebSocketMessage) => {
      if (type === "*" || msg.type === type) {
        handler(msg);
      }
    });

    return () => {
      unsubscribe();
    };
  }, [client, type, handler]);
}
