/**
 * Pushes a warning notification when the speech engine loaded a fallback model
 * because the requested one could not start. Mount once at the app root.
 */

import { useCallback } from "react";

import { useModelNames } from "@/hooks/useModelNames";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { notify } from "@/stores/notifications";
import type { SpeechModelLoadedPayload, WebSocketMessage } from "@/types/api";

/** Notify the user once per `speech_model_loaded` event that carries `fallback_from`. */
export function useSpeechFallbackNotification(): void {
  const modelNames = useModelNames();

  const handler = useCallback(
    (msg: WebSocketMessage) => {
      if (msg.type !== "speech_model_loaded") return;
      const payload = msg.payload as Partial<SpeechModelLoadedPayload>;
      const failedId = payload.fallback_from;
      if (!failedId) return;

      const failed = modelNames.get(failedId) ?? failedId;
      const loaded = payload.display_name ?? payload.model_id ?? "Another model";
      notify.warning("Speech model fallback", `${failed} couldn't start, so ${loaded} is in use. See logs.`);
    },
    [modelNames],
  );

  useWebSocketMessages("speech_model_loaded", handler);
}
