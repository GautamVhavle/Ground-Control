/**
 * Unit tests for the WebSocket client - reconnect logic and status transitions.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WebSocketClient, toWebSocketUrl, type WebSocketClientStatus } from "@/services/websocket";

// ---------------------------------------------------------------------------
// Mock WebSocket
// ---------------------------------------------------------------------------

type WsEventHandler = (event?: Event | MessageEvent | CloseEvent) => void;

interface MockWs {
  readyState: number;
  send: ReturnType<typeof vi.fn>;
  close: ReturnType<typeof vi.fn>;
  onopen: WsEventHandler | null;
  onmessage: WsEventHandler | null;
  onerror: WsEventHandler | null;
  onclose: WsEventHandler | null;
}

let wsInstances: MockWs[] = [];

function createMockWs(this: MockWs): void {
  this.readyState = WebSocket.CONNECTING;
  this.send = vi.fn();
  this.close = vi.fn(() => {
    this.readyState = WebSocket.CLOSED;
  });
  this.onopen = null;
  this.onmessage = null;
  this.onerror = null;
  this.onclose = null;
  wsInstances.push(this);
}

// ---------------------------------------------------------------------------
// Setup / teardown
// ---------------------------------------------------------------------------

beforeEach(() => {
  wsInstances = [];
  vi.useFakeTimers();
  const MockWS = Object.assign(vi.fn(createMockWs), {
    CONNECTING: 0,
    OPEN: 1,
    CLOSING: 2,
    CLOSED: 3,
  });
  // @ts-expect-error - replacing global WebSocket with a compatible mock
  globalThis.WebSocket = MockWS;
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function latestWs(): MockWs {
  const ws = wsInstances[wsInstances.length - 1];
  if (!ws) throw new Error("No WebSocket instance created");
  return ws;
}

function collectStatuses(client: WebSocketClient): WebSocketClientStatus[] {
  const statuses: WebSocketClientStatus[] = [];
  client.onStatus((s) => statuses.push(s));
  return statuses;
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("WebSocketClient", () => {
  it("emits 'connecting' immediately on start", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    const statuses = collectStatuses(client);
    client.start();
    expect(statuses).toContain("connecting");
  });

  it("emits 'connected' when WebSocket opens", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    const statuses = collectStatuses(client);
    client.start();

    const ws = latestWs();
    ws.readyState = WebSocket.OPEN;
    ws.onopen?.();

    expect(statuses).toContain("connected");
  });

  it("resets attempt counter on successful connection", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    const ws = latestWs();
    ws.readyState = WebSocket.OPEN;
    ws.onopen?.();

    // Simulate a brief disconnect and reconnect
    ws.onclose?.();
    vi.advanceTimersByTime(1_000); // base backoff
    const ws2 = latestWs();
    ws2.readyState = WebSocket.OPEN;
    ws2.onopen?.();

    // A third disconnect should use base delay again (attempt reset)
    const wsCountBefore = wsInstances.length;
    ws2.onclose?.();
    vi.advanceTimersByTime(1_000);
    expect(wsInstances.length).toBe(wsCountBefore + 1);
  });

  it("schedules reconnect with exponential backoff after disconnect", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    const ws1 = latestWs();
    ws1.onclose?.();

    const countAfterFirstDisconnect = wsInstances.length;
    vi.advanceTimersByTime(999);
    expect(wsInstances.length).toBe(countAfterFirstDisconnect); // not yet

    vi.advanceTimersByTime(1); // 1000ms total → reconnect fires
    expect(wsInstances.length).toBe(countAfterFirstDisconnect + 1);
  });

  it("doubles backoff delay on repeated failures", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    // First failure → 1 s delay
    latestWs().onclose?.();
    vi.advanceTimersByTime(1_000);

    // Second failure → 2 s delay
    latestWs().onclose?.();
    const countBefore = wsInstances.length;
    vi.advanceTimersByTime(1_999);
    expect(wsInstances.length).toBe(countBefore); // not fired at 1999ms

    vi.advanceTimersByTime(1);
    expect(wsInstances.length).toBe(countBefore + 1);
  });

  it("caps backoff delay at 30 seconds", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    // Drive through enough failures to exceed the cap
    for (let i = 0; i < 10; i++) {
      latestWs().onclose?.();
      vi.advanceTimersByTime(30_001);
    }

    // All reconnects should have fired - we should have many ws instances
    expect(wsInstances.length).toBeGreaterThan(1);
  });

  it("stops reconnecting after stop() is called", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    latestWs().onclose?.();
    client.stop();

    const countAfterStop = wsInstances.length;
    vi.advanceTimersByTime(5_000);
    expect(wsInstances.length).toBe(countAfterStop); // no new connection
  });

  it("detaches handlers from a socket discarded by stop() so a late close is ignored", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();
    const stale = latestWs();

    client.stop();
    client.start();
    stale.onclose?.();

    const count = wsInstances.length;
    vi.advanceTimersByTime(60_000);
    expect(stale.close).toHaveBeenCalled();
    expect(stale.onclose).toBeNull();
    expect(wsInstances.length).toBe(count);
  });

  it("start() cancels a pending reconnect instead of doubling connections", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();
    latestWs().onclose?.();

    client.start();
    const count = wsInstances.length;
    vi.advanceTimersByTime(60_000);
    expect(wsInstances.length).toBe(count);
  });

  it("toWebSocketUrl maps the HTTP base URL to the ws endpoint", () => {
    expect(toWebSocketUrl("http://127.0.0.1:8741")).toBe("ws://127.0.0.1:8741/ws");
    expect(toWebSocketUrl("https://example.test")).toBe("wss://example.test/ws");
  });

  it("emits 'disconnected' after stop()", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    const statuses = collectStatuses(client);
    client.start();
    client.stop();
    expect(statuses.at(-1)).toBe("disconnected");
  });

  it("forwards incoming messages to registered handlers", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    const messages: unknown[] = [];
    client.onMessage((msg) => messages.push(msg));

    const ws = latestWs();
    ws.onmessage?.({ data: JSON.stringify({ type: "pong", payload: {} }) } as MessageEvent<string>);

    expect(messages).toHaveLength(1);
    expect((messages[0] as { type: string }).type).toBe("pong");
  });

  it("ignores malformed JSON from the server", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    client.start();

    const messages: unknown[] = [];
    client.onMessage((msg) => messages.push(msg));

    const ws = latestWs();
    expect(() => ws.onmessage?.({ data: "{{bad json}}" } as MessageEvent<string>)).not.toThrow();
    expect(messages).toHaveLength(0);
  });

  it("onStatus unsubscribe removes the handler", () => {
    const client = new WebSocketClient("ws://localhost:8741/ws");
    const statuses: WebSocketClientStatus[] = [];
    const unsub = client.onStatus((s) => statuses.push(s));

    client.start();
    const lengthAfterStart = statuses.length;

    unsub();
    latestWs().onopen?.();

    expect(statuses.length).toBe(lengthAfterStart); // no new events after unsub
  });
});

