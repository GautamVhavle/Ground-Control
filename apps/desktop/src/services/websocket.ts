/**
 * WebSocket client for the Ground Control backend with automatic reconnection.
 *
 * Reconnect strategy: exponential backoff starting at 1 s, doubling each
 * attempt up to a 30 s ceiling.  The client keeps retrying indefinitely
 * until manually stopped - matching the expectation that the backend is a
 * long-lived sidecar process.
 */

import type { WebSocketMessage, WebSocketMessageType } from "@/types/api";

export type MessageHandler = (message: WebSocketMessage) => void;
export type StatusHandler = (status: WebSocketClientStatus) => void;

export type WebSocketClientStatus = "connecting" | "connected" | "disconnected" | "error";

const BACKOFF_BASE_MS = 1_000;
const BACKOFF_MAX_MS = 30_000;
const BACKOFF_MULTIPLIER = 2;

/**
 * Derive the WebSocket endpoint from the backend HTTP base URL.
 *
 * @param backendUrl - HTTP base URL of the backend (e.g. `DEFAULT_BACKEND_URL`).
 * @returns The matching `ws://`/`wss://` URL of the `/ws` endpoint.
 */
export function toWebSocketUrl(backendUrl: string): string {
  return backendUrl.replace(/^http/, "ws") + "/ws";
}

export class WebSocketClient {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private attempt = 0;
  private stopped = false;

  private readonly messageHandlers = new Set<MessageHandler>();
  private readonly statusHandlers = new Set<StatusHandler>();

  constructor(private readonly url: string) {}

  // ---------------------------------------------------------------------------
  // Public API
  // ---------------------------------------------------------------------------

  start(): void {
    this.stopped = false;
    this.attempt = 0;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    this.clearReconnectTimer();
    this.discardSocket();
    this.emitStatus("disconnected");
  }

  send(type: WebSocketMessageType, payload: Record<string, unknown> = {}): void {
    if (this.ws?.readyState !== WebSocket.OPEN) {
      return;
    }
    this.ws.send(JSON.stringify({ type, payload }));
  }

  onMessage(handler: MessageHandler): () => void {
    this.messageHandlers.add(handler);
    return () => this.messageHandlers.delete(handler);
  }

  onStatus(handler: StatusHandler): () => void {
    this.statusHandlers.add(handler);
    return () => this.statusHandlers.delete(handler);
  }

  // ---------------------------------------------------------------------------
  // Internal
  // ---------------------------------------------------------------------------

  private connect(): void {
    this.clearReconnectTimer();
    this.discardSocket();
    this.emitStatus("connecting");

    try {
      this.ws = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.attempt = 0;
      this.emitStatus("connected");
    };

    this.ws.onmessage = (event: MessageEvent<string>) => {
      try {
        const message = JSON.parse(event.data) as WebSocketMessage;
        this.messageHandlers.forEach((h) => h(message));
      } catch {
        // Malformed JSON from server - ignore
      }
    };

    this.ws.onerror = () => {
      this.emitStatus("error");
    };

    this.ws.onclose = () => {
      if (!this.stopped) {
        this.scheduleReconnect();
      } else {
        this.emitStatus("disconnected");
      }
    };
  }

  private scheduleReconnect(): void {
    if (this.stopped) return;
    const delay = Math.min(
      BACKOFF_BASE_MS * Math.pow(BACKOFF_MULTIPLIER, this.attempt),
      BACKOFF_MAX_MS,
    );
    this.attempt++;
    this.emitStatus("disconnected");
    this.reconnectTimer = setTimeout(() => {
      if (!this.stopped) this.connect();
    }, delay);
  }

  /** Detach handlers before closing so a late `onclose` cannot schedule a stray reconnect. */
  private discardSocket(): void {
    const ws = this.ws;
    if (ws === null) return;
    ws.onopen = null;
    ws.onmessage = null;
    ws.onerror = null;
    ws.onclose = null;
    ws.close();
    this.ws = null;
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private emitStatus(status: WebSocketClientStatus): void {
    this.statusHandlers.forEach((h) => h(status));
  }
}

