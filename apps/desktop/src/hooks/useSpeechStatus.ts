/**
 * Speech engine status query - polls only while a model is loading.
 */

import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import { fetchSpeechStatus } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import type { SpeechEngineStatus } from "@/types/api";

/** Poll interval while the speech model is loading. */
export const SPEECH_LOADING_POLL_MS = 2_000;

/**
 * `refetchInterval` rule: poll only while loading; WS `speech_model_*` events handle the rest.
 *
 * @param query - The speech status query.
 * @returns The poll interval in ms, or `false` to stop polling.
 */
export function speechStatusRefetchInterval(query: {
  state: { data: SpeechEngineStatus | undefined };
}): number | false {
  return query.state.data?.is_loading ? SPEECH_LOADING_POLL_MS : false;
}

/**
 * Query the speech engine status.
 *
 * @param enabled - Set false to defer the fetch (e.g. until the WebSocket is connected).
 * @returns The TanStack Query result.
 */
export function useSpeechStatus(enabled = true): UseQueryResult<SpeechEngineStatus> {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  return useQuery({
    queryKey: ["speech-status", backendUrl],
    queryFn: () => fetchSpeechStatus(backendUrl),
    refetchInterval: speechStatusRefetchInterval,
    enabled,
  });
}
