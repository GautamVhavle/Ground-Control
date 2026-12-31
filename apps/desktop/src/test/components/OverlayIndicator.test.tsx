/**
 * Unit tests for the OverlayIndicator component.
 *
 * Renders inside `<LazyMotion strict>` (as the overlay entry does) so any
 * leftover `motion.*` usage would throw.
 */

import { describe, expect, it, beforeEach, afterEach, vi } from "vitest";
import { StrictMode } from "react";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { LazyMotion, domAnimation } from "framer-motion";
import { OverlayIndicator } from "@/components/overlay/OverlayIndicator";
import { DEFAULT_BACKEND_URL } from "@/services/http";
import { WebSocketClient } from "@/services/websocket";

const mockOuterPosition = vi.fn();
const mockScaleFactor = vi.fn();
const mockSetPosition = vi.fn();
const mockCursorPosition = vi.fn();
const mockInvoke = vi.fn();

vi.mock("@tauri-apps/api/window", () => ({
  cursorPosition: (...args: unknown[]) => mockCursorPosition(...args) as unknown,
  getCurrentWindow: () => ({
    outerPosition: mockOuterPosition,
    scaleFactor: mockScaleFactor,
    setPosition: mockSetPosition,
  }),
}));

vi.mock("@tauri-apps/api/core", () => ({
  invoke: (...args: unknown[]) => mockInvoke(...args) as unknown,
}));

const listenHandlers = vi.hoisted(() => new Map<string, (event: { payload: unknown }) => void>());

vi.mock("@tauri-apps/api/event", () => ({
  listen: vi.fn((event: string, handler: (event: { payload: unknown }) => void) => {
    listenHandlers.set(event, handler);
    return Promise.resolve(() => listenHandlers.delete(event));
  }),
}));

/** Minimal WebSocket double that lets tests push server messages. */
class FakeWebSocket {
  static readonly OPEN = 1;
  static instances: FakeWebSocket[] = [];
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }

  close(): void {
    this.readyState = 3;
  }

  emit(type: string, payload?: Record<string, unknown>): void {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify({ type, payload }) }));
  }
}

function renderIndicator(
  client: WebSocketClient = new WebSocketClient("ws://test/ws"),
): ReturnType<typeof render> {
  return render(
    <LazyMotion features={domAnimation} strict>
      <OverlayIndicator client={client} />
    </LazyMotion>,
  );
}

function currentSocket(): FakeWebSocket {
  const socket = FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
  if (!socket) throw new Error("No WebSocket was opened");
  return socket;
}

/** jsdom lacks PointerEvent; dispatch a MouseEvent carrying the pointer fields we use. */
function firePointer(
  element: Element,
  type: "pointerdown" | "pointermove" | "pointerup",
  init: {
    button?: number;
    pointerId?: number;
    screenX?: number;
    screenY?: number;
    clientX?: number;
    clientY?: number;
  },
): void {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    button: init.button ?? 0,
    screenX: init.screenX ?? 0,
    screenY: init.screenY ?? 0,
    clientX: init.clientX ?? init.screenX ?? 0,
    clientY: init.clientY ?? init.screenY ?? 0,
  });
  Object.defineProperty(event, "pointerId", { value: init.pointerId ?? 1 });
  fireEvent(element, event);
}

describe("OverlayIndicator", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    mockOuterPosition.mockReset().mockResolvedValue({ x: 100, y: 200 });
    mockScaleFactor.mockReset().mockResolvedValue(2);
    mockSetPosition.mockReset().mockResolvedValue(undefined);
    mockCursorPosition.mockReset().mockResolvedValue({ x: 0, y: 0 });
    mockInvoke.mockReset().mockResolvedValue(undefined);
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("renders five voice bars inside LazyMotion strict without a logo or circle", () => {
    const { container } = renderIndicator();
    expect(container.querySelectorAll(".voice-bars__bar")).toHaveLength(5);
    expect(screen.queryByAltText("Ground Control")).toBeNull();
    expect(container.querySelector("circle")).toBeNull();
  });

  it("connects to the supplied WebSocket URL", () => {
    renderIndicator();
    expect(currentSocket().url).toBe("ws://test/ws");
  });

  it("maps each dictation state onto the live bar mode", () => {
    const { container } = renderIndicator();
    const socket = currentSocket();

    act(() => socket.emit("status_update", { status: "recording_started" }));
    expect(container.querySelector('[data-voice-bars="recording"]')).not.toBeNull();

    act(() => socket.emit("pipeline_started", {}));
    expect(container.querySelector('[data-voice-bars="processing"]')).not.toBeNull();
    act(() => socket.emit("transcription_result", {}));
    expect(container.querySelector('[data-voice-bars="done"]')).not.toBeNull();
    act(() => socket.emit("pipeline_skipped", {}));
    expect(container.querySelector('[data-voice-bars="skipped"]')).not.toBeNull();
  });

  it("reflects connection state in the tooltip", () => {
    const { container } = renderIndicator();
    expect(container.querySelector('[title="Ground Control - Connecting…"]')).not.toBeNull();

    act(() => {
      const socket = currentSocket();
      socket.readyState = FakeWebSocket.OPEN;
      socket.onopen?.();
    });
    expect(container.querySelector('[title="Ground Control - Ready"]')).not.toBeNull();
  });

  it("wakes the idle bars on pointer hover and settles them on leave", () => {
    const { container } = renderIndicator();
    const pill = container.querySelector(".overlay-voice-pill");
    if (!pill) throw new Error("Overlay pill not found");
    expect(pill.getAttribute("data-state")).toBe("idle");

    fireEvent.mouseEnter(pill);
    expect(pill.getAttribute("data-state")).toBe("hover");
    expect(container.querySelector('[data-voice-bars="hover"]')).not.toBeNull();

    fireEvent.mouseLeave(pill);
    expect(pill.getAttribute("data-state")).toBe("idle");
  });

  it("uses native cursor hit testing when another app is active", async () => {
    mockInvoke.mockImplementation((command: unknown) =>
      Promise.resolve(command === "overlay_cursor_inside"),
    );
    const { container } = renderIndicator();
    await vi.waitFor(() => {
      expect(container.querySelector('[data-voice-bars="hover"]')).not.toBeNull();
    });
  });

  it("moves the window when dragged past the threshold", async () => {
    mockCursorPosition
      .mockResolvedValueOnce({ x: 500, y: 500 })
      .mockResolvedValueOnce({ x: 510, y: 505 });
    const { container } = renderIndicator();
    const target = container.querySelector("[title]");
    if (!target) throw new Error("Indicator element not found");
    firePointer(target, "pointerdown", { button: 0, pointerId: 1, screenX: 100, screenY: 100 });
    await vi.waitFor(() => expect(mockOuterPosition).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));
    firePointer(target, "pointermove", { pointerId: 1, screenX: 110, screenY: 105 });
    await vi.waitFor(() => expect(mockSetPosition).toHaveBeenCalled());
    const position = mockSetPosition.mock.calls[0]?.[0] as { x: number; y: number };
    expect(position.x).toBe(110);
    expect(position.y).toBe(205);
    firePointer(target, "pointerup", { button: 0, pointerId: 1, screenX: 110, screenY: 105 });
    expect(mockInvoke).not.toHaveBeenCalledWith("show_main_window");
  });

  it("does not open the main window on a click without movement", () => {
    const { container } = renderIndicator();
    const target = container.querySelector("[title]");
    if (!target) throw new Error("Indicator element not found");
    firePointer(target, "pointerdown", { button: 0, pointerId: 1, screenX: 10, screenY: 10 });
    firePointer(target, "pointerup", { button: 0, pointerId: 1, screenX: 10, screenY: 10 });
    expect(mockInvoke).not.toHaveBeenCalledWith("show_main_window");
  });


  it("ignores malformed WebSocket messages", () => {
    renderIndicator();
    const socket = currentSocket();
    expect(() =>
      act(() => socket.onmessage?.(new MessageEvent("message", { data: "not json" }))),
    ).not.toThrow();
  });

  it("does not reconnect after unmount", () => {
    vi.useFakeTimers();
    const { unmount } = renderIndicator();
    act(() => currentSocket().onclose?.());
    unmount();

    vi.advanceTimersByTime(60_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("does not leave a stray reconnect behind under StrictMode double mount", () => {
    vi.useFakeTimers();
    render(
      <StrictMode>
        <LazyMotion features={domAnimation} strict>
          <OverlayIndicator client={new WebSocketClient("ws://test/ws")} />
        </LazyMotion>
      </StrictMode>,
    );
    const opened = FakeWebSocket.instances.length;

    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(FakeWebSocket.instances).toHaveLength(opened);
    expect(FakeWebSocket.instances.filter((s) => s.onclose !== null)).toHaveLength(1);
  });

  it("reconnects with exponential backoff after the socket closes", () => {
    vi.useFakeTimers();
    renderIndicator();

    act(() => currentSocket().onclose?.());
    vi.advanceTimersByTime(999);
    expect(FakeWebSocket.instances).toHaveLength(1);
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(FakeWebSocket.instances).toHaveLength(2);

    act(() => currentSocket().onclose?.());
    vi.advanceTimersByTime(1_999);
    expect(FakeWebSocket.instances).toHaveLength(2);
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(FakeWebSocket.instances).toHaveLength(3);
  });

  it("drives the bar amplitude from live vad_result probability", () => {
    const { container } = renderIndicator();
    const socket = currentSocket();
    act(() => socket.emit("status_update", { status: "recording_started" }));
    act(() => socket.emit("vad_result", { probability: 0.9 }));

    const bars = container.querySelector('[data-voice-bars="recording"]');
    expect(Number(bars?.getAttribute("data-level"))).toBeGreaterThan(0.4);
  });

  it("reacts immediately to native recording intent before any WebSocket status", () => {
    const { container } = renderIndicator();
    act(() => listenHandlers.get("recording-intent")?.({ payload: "start" }));
    expect(container.querySelector('[data-voice-bars="recording"]')).not.toBeNull();
    act(() => listenHandlers.get("recording-intent")?.({ payload: "stop" }));
    expect(container.querySelector('[data-voice-bars="processing"]')).not.toBeNull();
  });
});

describe("OverlayIndicator - Voice Agent states", () => {
  const THINKING = "Voice Agent - Thinking… (click to stop)";
  const SPEAKING = "Voice Agent - Speaking (click to stop)";
  const mockFetch = vi.fn();

  beforeEach(() => {
    FakeWebSocket.instances = [];
    mockOuterPosition.mockReset().mockResolvedValue({ x: 100, y: 200 });
    mockScaleFactor.mockReset().mockResolvedValue(2);
    mockSetPosition.mockReset().mockResolvedValue(undefined);
    mockInvoke.mockReset().mockResolvedValue(undefined);
    mockFetch.mockReset().mockResolvedValue(new Response(JSON.stringify({ ok: true })));
    vi.stubGlobal("WebSocket", FakeWebSocket);
    vi.stubGlobal("fetch", mockFetch);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  /** Render, open the socket and return helpers to drive it. */
  function renderConnected(): {
    socket: FakeWebSocket;
    tooltip: () => string | null;
    click: () => void;
  } {
    const { container } = renderIndicator();
    const socket = currentSocket();
    act(() => {
      socket.readyState = FakeWebSocket.OPEN;
      socket.onopen?.();
    });
    const target = (): Element => {
      const el = container.querySelector("[title]");
      if (!el) throw new Error("Indicator element not found");
      return el;
    };
    return {
      socket,
      tooltip: () => target().getAttribute("title"),
      click: () => {
        firePointer(target(), "pointerdown", { button: 0, pointerId: 1, screenX: 10, screenY: 10 });
        firePointer(target(), "pointerup", { button: 0, pointerId: 1, screenX: 11, screenY: 10 });
      },
    };
  }

  it("shows the thinking tooltip on agent_turn_started", () => {
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("agent_turn_started", { turn_id: "t1", question: "Hi?" }));
    expect(tooltip()).toBe(THINKING);
  });

  it("treats a voice_agent transcription_result as thinking, not done", () => {
    vi.useFakeTimers();
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("status_update", { status: "recording_started" }));
    act(() => socket.emit("transcription_result", { mode_id: "voice_agent", text: "Hi?" }));
    expect(tooltip()).toBe(THINKING);

    // The done timer must not kick in.
    act(() => {
      vi.advanceTimersByTime(2_000);
    });
    expect(tooltip()).toBe(THINKING);
  });

  it("treats a regular transcription_result as done", () => {
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("transcription_result", { mode_id: null, text: "Hello" }));
    expect(tooltip()).toBe("Ground Control - Done!");
  });

  it("shows the speaking tooltip on agent_speech_started and accepts levels", () => {
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("agent_turn_started", { turn_id: "t1" }));
    act(() => socket.emit("agent_speech_started", { turn_id: "t1" }));
    expect(tooltip()).toBe(SPEAKING);

    expect(() =>
      act(() => {
        socket.emit("agent_speech_level", { turn_id: "t1", level: 0.7 });
        socket.emit("agent_speech_level", { turn_id: "t1", level: 7 });
        socket.emit("agent_speech_level", { turn_id: "t1", level: null });
      }),
    ).not.toThrow();
    expect(tooltip()).toBe(SPEAKING);
  });

  it("shows done then idle when the turn completes", () => {
    vi.useFakeTimers();
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("agent_speech_started", { turn_id: "t1" }));
    act(() => socket.emit("agent_turn_completed", { turn_id: "t1", error: null }));
    expect(tooltip()).toBe("Ground Control - Done!");

    act(() => {
      vi.advanceTimersByTime(900);
    });
    expect(tooltip()).toBe("Ground Control - Ready");
  });

  it("shows skipped then idle when the turn completes with an error", () => {
    vi.useFakeTimers();
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("agent_turn_started", { turn_id: "t1" }));
    act(() => socket.emit("agent_turn_completed", { turn_id: "t1", error: "llm_failed" }));
    expect(tooltip()).toBe("Ground Control - Nothing detected");

    act(() => {
      vi.advanceTimersByTime(800);
    });
    expect(tooltip()).toBe("Ground Control - Ready");
  });

  it("returns to idle after the 45 s agent guard", () => {
    vi.useFakeTimers();
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("agent_turn_started", { turn_id: "t1" }));

    act(() => {
      vi.advanceTimersByTime(44_999);
    });
    expect(tooltip()).toBe(THINKING);
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(tooltip()).toBe("Ground Control - Ready");
  });

  it("re-arms the processing deadline when the pipeline reports a new stage", () => {
    vi.useFakeTimers();
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("pipeline_started", {}));
    act(() => {
      vi.advanceTimersByTime(10_000);
      socket.emit("pipeline_stage", { stage: "polishing" });
      vi.advanceTimersByTime(10_000);
    });
    expect(tooltip()).toBe("Ground Control - Processing. Your transcript stays safe.");
    act(() => {
      vi.advanceTimersByTime(5_000);
    });
    expect(tooltip()).toBe("Ground Control - Ready");
  });

  it("re-arms the agent guard when speech starts", () => {
    vi.useFakeTimers();
    const { socket, tooltip } = renderConnected();
    act(() => socket.emit("agent_turn_started", { turn_id: "t1" }));
    act(() => {
      vi.advanceTimersByTime(30_000);
    });
    act(() => socket.emit("agent_speech_started", { turn_id: "t1" }));
    act(() => {
      vi.advanceTimersByTime(30_000);
    });
    expect(tooltip()).toBe(SPEAKING);
    act(() => {
      vi.advanceTimersByTime(15_000);
    });
    expect(tooltip()).toBe("Ground Control - Ready");
  });

  it.each([
    ["thinking", ["agent_turn_started"]],
    ["speaking", ["agent_turn_started", "agent_speech_started"]],
  ] as const)("a click while %s stops the agent instead of opening the window", (_, events) => {
    const { socket, click } = renderConnected();
    act(() => events.forEach((type) => socket.emit(type, { turn_id: "t1" })));

    click();

    expect(mockFetch).toHaveBeenCalledWith(`${DEFAULT_BACKEND_URL}/api/agent/stop`, {
      method: "POST",
    });
    expect(mockInvoke).not.toHaveBeenCalledWith("show_main_window");
  });

  it("a click while idle leaves the app in front and does not stop the agent", () => {
    const { click } = renderConnected();
    click();
    expect(mockInvoke).not.toHaveBeenCalledWith("show_main_window");
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("swallows a failing stop request", async () => {
    mockFetch.mockRejectedValue(new TypeError("offline"));
    const debug = vi.spyOn(console, "debug").mockImplementation(() => undefined);
    const { socket, click } = renderConnected();
    act(() => socket.emit("agent_turn_started", { turn_id: "t1" }));
    click();
    await act(async () => {
      await Promise.resolve();
    });
    expect(mockFetch).toHaveBeenCalledOnce();
    expect(mockInvoke).not.toHaveBeenCalledWith("show_main_window");
    debug.mockRestore();
  });
});
