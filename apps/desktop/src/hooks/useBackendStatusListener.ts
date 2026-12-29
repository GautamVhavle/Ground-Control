/**
 * Feeds the Tauri shell's `backend-status-changed` event into the connection store.
 */

import { useEffect } from "react";
import { listen } from "@tauri-apps/api/event";

import { useConnectionStore, type BackendProcessState } from "@/stores/connection";

const BACKEND_STATUS_EVENT = "backend-status-changed";

const KNOWN_STATES: readonly BackendProcessState[] = [
  "starting",
  "running",
  "restarting",
  "failed",
];

function toBackendState(value: string): BackendProcessState | null {
  return KNOWN_STATES.find((s) => s === value) ?? null;
}

/** Callbacks for {@link useBackendStatusListener}. Both must be referentially stable. */
export interface BackendStatusListenerOptions {
  /** Called whenever the shell reports the sidecar as `running`. */
  onRunning?: () => void;
  /** Called when the Tauri event API is unavailable (plain browser / tests). */
  onUnavailable?: () => void;
}

/**
 * Subscribe to the shell's backend status event and mirror it into the connection store.
 * Outside Tauri the subscription fails and `onUnavailable` is invoked instead.
 *
 * @param options - Optional lifecycle callbacks.
 */
export function useBackendStatusListener({
  onRunning,
  onUnavailable,
}: BackendStatusListenerOptions = {}): void {
  useEffect(() => {
    let cancelled = false;
    let unlisten: (() => void) | undefined;

    const subscribe = async (): Promise<void> => {
      const fn = await listen<{ state: string }>(BACKEND_STATUS_EVENT, (event) => {
        const state = toBackendState(event.payload.state);
        if (!state) return;
        useConnectionStore.getState()._setBackendState(state);
        if (state === "running") onRunning?.();
      });
      if (cancelled) {
        fn();
      } else {
        unlisten = fn;
      }
    };

    subscribe().catch(() => {
      if (!cancelled) onUnavailable?.();
    });

    return () => {
      cancelled = true;
      unlisten?.();
    };
  }, [onRunning, onUnavailable]);
}
