/**
 * Backend up/down state derived from the connection store (WebSocket status
 * plus the Tauri shell's `backend-status-changed` events). No network polling.
 */

import { useConnectionStore, type BackendProcessState } from "@/stores/connection";

/** Result of {@link useBackendHealth}. */
export interface BackendHealth {
  /** True when the WebSocket is connected and the shell does not report the sidecar as down. */
  isUp: boolean;
  /** Sidecar lifecycle state reported by the Tauri shell. */
  state: BackendProcessState;
}

/**
 * Read whether the backend is reachable from the connection store.
 *
 * @returns The derived up/down flag and the raw sidecar state.
 */
export function useBackendHealth(): BackendHealth {
  const status = useConnectionStore((s) => s.status);
  const state = useConnectionStore((s) => s.backendState);
  const isUp = status === "connected" && state !== "failed" && state !== "restarting";
  return { isUp, state };
}
