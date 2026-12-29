/**
 * Zustand store tracking the WebSocket connection state between the GUI
 * and the Python backend sidecar.
 */

import { create } from "zustand";

import { DEFAULT_BACKEND_URL } from "@/services/http";
import {
  WebSocketClient,
  toWebSocketUrl,
  type WebSocketClientStatus,
} from "@/services/websocket";

export type ConnectionStatus = WebSocketClientStatus;

/** Backend sidecar lifecycle state, as reported by the Tauri shell (`unknown` outside Tauri). */
export type BackendProcessState = "unknown" | "starting" | "running" | "restarting" | "failed";

interface ConnectionState {
  status: ConnectionStatus;
  backendState: BackendProcessState;
  /** True once the WebSocket has connected at least once since the last explicit disconnect. */
  hasConnected: boolean;
  backendUrl: string;
  error: string | null;
  client: WebSocketClient | null;
}

interface ConnectionActions {
  connect: (backendUrl?: string) => void;
  disconnect: () => void;
  _setStatus: (status: ConnectionStatus, error?: string) => void;
  _setBackendState: (state: BackendProcessState) => void;
}

export type ConnectionStore = ConnectionState & ConnectionActions;

export const useConnectionStore = create<ConnectionStore>((set, get) => ({
  // State
  status: "disconnected",
  backendState: "unknown",
  hasConnected: false,
  backendUrl: DEFAULT_BACKEND_URL,
  error: null,
  client: null,

  // Actions
  connect: (backendUrl = DEFAULT_BACKEND_URL) => {
    const existing = get().client;
    if (existing) {
      existing.stop();
    }

    const client = new WebSocketClient(toWebSocketUrl(backendUrl));

    const removeStatus = client.onStatus((status) => {
      get()._setStatus(status);
    });

    client.start();

    set({ client, backendUrl, error: null });

    // Return cleanup for the status listener when the client is replaced
    return removeStatus;
  },

  disconnect: () => {
    get().client?.stop();
    set({ client: null, status: "disconnected", error: null, hasConnected: false });
  },

  _setStatus: (status: ConnectionStatus, error?: string) => {
    set((state) => ({
      status,
      error: error ?? null,
      hasConnected: state.hasConnected || status === "connected",
    }));
  },

  _setBackendState: (backendState: BackendProcessState) => {
    set({ backendState });
  },
}));
