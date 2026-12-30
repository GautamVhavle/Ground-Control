/** Floating five-bar voice indicator with drag, click and transform-menu actions. */

import { useCallback, useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { PhysicalPosition } from "@tauri-apps/api/dpi";
import { listen } from "@tauri-apps/api/event";
import { cursorPosition, getCurrentWindow } from "@tauri-apps/api/window";

import { VoiceBars, type VoiceBarsMode } from "@/components/voice/VoiceBars";
import { DEFAULT_BACKEND_URL } from "@/services/http";
import type { WebSocketClient } from "@/services/websocket";
import type { WebSocketMessage } from "@/types/api";

type OverlayState = VoiceBarsMode;

/** The subset of {@link WebSocketClient} the overlay depends on. */
export type OverlayConnection = Pick<WebSocketClient, "start" | "stop" | "onMessage" | "onStatus">;

const DONE_DISPLAY_MS = 900;
const SKIPPED_DISPLAY_MS = 800;
const AGENT_GUARD_MS = 45_000;
const VOICE_AGENT_MODE_ID = "voice_agent";
const DRAG_THRESHOLD = 4;
const HOVER_POLL_MS = 80;

interface OverlayIndicatorProps {
  /** Backend connection; the component starts it on mount and stops it on unmount. */
  client: OverlayConnection;
}

/** Small transparent pill that becomes a live five-bar voice equalizer while dictating. */
export function OverlayIndicator({ client }: OverlayIndicatorProps): React.JSX.Element {
  const [state, setState] = useState<OverlayState>("idle");
  const [hovered, setHovered] = useState(false);
  const [connected, setConnected] = useState(false);
  const [userActive, setUserActive] = useState(true);
  const [level, setLevel] = useState(0);
  const doneTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const skippedTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inactivityTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const processingTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dragRef = useRef<{
    pointerId: number;
    startClientX: number;
    startClientY: number;
    windowX: number;
    windowY: number;
    cursorX: number;
    cursorY: number;
    moving: boolean;
    moved: boolean;
    ready: boolean;
  } | null>(null);

  const resetInactivityTimer = useCallback(() => {
    setUserActive(true);
    if (inactivityTimerRef.current) clearTimeout(inactivityTimerRef.current);
    inactivityTimerRef.current = setTimeout(() => setUserActive(false), 10_000);
  }, []);

  const armAgentGuard = useCallback(() => {
    if (doneTimerRef.current) clearTimeout(doneTimerRef.current);
    if (skippedTimerRef.current) clearTimeout(skippedTimerRef.current);
    if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
    processingTimeoutRef.current = setTimeout(() => {
      setState("idle");
      setLevel(0);
      resetInactivityTimer();
    }, AGENT_GUARD_MS);
  }, [resetInactivityTimer]);

  const handleMessage = useCallback(
    (msg: WebSocketMessage) => {
      if (msg.type === "vad_result") {
        const probability = msg.payload.probability;
        if (typeof probability === "number") {
          const next = Math.min(1, Math.max(0, probability));
          setLevel((previous) => previous * 0.18 + next * 0.82);
        }
        return;
      }

      if (msg.type === "status_update") {
        const status = msg.payload.status;
        if (status === "recording_started") {
          if (doneTimerRef.current) clearTimeout(doneTimerRef.current);
          if (skippedTimerRef.current) clearTimeout(skippedTimerRef.current);
          if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
          setLevel(0);
          setState("recording");
        } else if (status === "recording_stopped") {
          setLevel(0);
          setState("processing");
          if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
          processingTimeoutRef.current = setTimeout(() => {
            setState("idle");
            resetInactivityTimer();
          }, 15_000);
        } else if (status === "recording_cancelled") {
          if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
          setLevel(0);
          setState("idle");
          resetInactivityTimer();
        }
      } else if (msg.type === "pipeline_started") {
        setLevel(0);
        setState("processing");
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        processingTimeoutRef.current = setTimeout(() => {
          setState("idle");
          resetInactivityTimer();
        }, 15_000);
      } else if (
        msg.type === "agent_turn_started" ||
        (msg.type === "transcription_result" && msg.payload.mode_id === VOICE_AGENT_MODE_ID)
      ) {
        armAgentGuard();
        setState("thinking");
      } else if (msg.type === "agent_speech_started") {
        armAgentGuard();
        setState("speaking");
      } else if (msg.type === "agent_speech_level") {
        const value = msg.payload.level;
        setLevel(typeof value === "number" ? Math.min(Math.max(value, 0), 1) : 0);
      } else if (msg.type === "agent_turn_completed") {
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        setLevel(0);
        const failed = typeof msg.payload.error === "string";
        setState(failed ? "skipped" : "done");
        const timer = setTimeout(
          () => {
            setState("idle");
            resetInactivityTimer();
          },
          failed ? SKIPPED_DISPLAY_MS : DONE_DISPLAY_MS,
        );
        if (failed) skippedTimerRef.current = timer;
        else doneTimerRef.current = timer;
      } else if (msg.type === "transcription_result") {
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        setLevel(0);
        setState("done");
        doneTimerRef.current = setTimeout(() => {
          setState("idle");
          resetInactivityTimer();
        }, DONE_DISPLAY_MS);
      } else if (msg.type === "pipeline_skipped" || msg.type === "error") {
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        setLevel(0);
        setState("skipped");
        skippedTimerRef.current = setTimeout(() => {
          setState("idle");
          resetInactivityTimer();
        }, SKIPPED_DISPLAY_MS);
      }
    },
    [armAgentGuard, resetInactivityTimer],
  );

  useEffect(() => {
    const offMessage = client.onMessage(handleMessage);
    const offStatus = client.onStatus((status) => setConnected(status === "connected"));
    client.start();
    resetInactivityTimer();
    return () => {
      offMessage();
      offStatus();
      client.stop();
      if (doneTimerRef.current) clearTimeout(doneTimerRef.current);
      if (skippedTimerRef.current) clearTimeout(skippedTimerRef.current);
      if (inactivityTimerRef.current) clearTimeout(inactivityTimerRef.current);
      if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
    };
  }, [client, handleMessage, resetInactivityTimer]);

  // WKWebView does not reliably deliver pointer hover while this utility window is
  // inactive. Ask the native window where the cursor is, at a low fixed rate, so hover
  // color works above other applications without adding continuous animation work.
  useEffect(() => {
    let disposed = false;
    let sampling = false;
    let inside = false;

    async function sampleCursor(): Promise<void> {
      if (disposed || sampling) return;
      sampling = true;
      try {
        const next = await invoke<boolean>("overlay_cursor_inside");
        if (disposed || typeof next !== "boolean" || next === inside) return;
        inside = next;
        setHovered(next);
        if (next) resetInactivityTimer();
      } catch {
        // Native hit testing is best-effort; direct pointer handlers still work.
      } finally {
        sampling = false;
      }
    }

    void sampleCursor();
    const timer = window.setInterval(() => void sampleCursor(), HOVER_POLL_MS);
    return () => {
      disposed = true;
      window.clearInterval(timer);
    };
  }, [resetInactivityTimer]);

  // Instant feedback from the native hold-key listener. The WebSocket status event
  // then confirms the real recording state once the microphone has opened.
  useEffect(() => {
    let disposed = false;
    let offIntent: (() => void) | undefined;
    let offError: (() => void) | undefined;

    void listen<string>("recording-intent", (event) => {
      if (disposed) return;
      resetInactivityTimer();
      if (event.payload === "start") {
        if (doneTimerRef.current) clearTimeout(doneTimerRef.current);
        if (skippedTimerRef.current) clearTimeout(skippedTimerRef.current);
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        setLevel(0);
        setState("recording");
      } else if (event.payload === "stop") {
        setLevel(0);
        setState("processing");
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        processingTimeoutRef.current = setTimeout(() => {
          setState("idle");
          resetInactivityTimer();
        }, 15_000);
      } else if (event.payload === "cancel") {
        if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
        setLevel(0);
        setState("idle");
      }
    })
      .then((unlisten) => {
        if (disposed) unlisten();
        else offIntent = unlisten;
      })
      .catch(() => {});

    void listen("shortcut-error", () => {
      if (disposed) return;
      if (processingTimeoutRef.current) clearTimeout(processingTimeoutRef.current);
      setLevel(0);
      setState("skipped");
      if (skippedTimerRef.current) clearTimeout(skippedTimerRef.current);
      skippedTimerRef.current = setTimeout(() => {
        setState("idle");
        resetInactivityTimer();
      }, SKIPPED_DISPLAY_MS);
    })
      .then((unlisten) => {
        if (disposed) unlisten();
        else offError = unlisten;
      })
      .catch(() => {});

    return () => {
      disposed = true;
      offIntent?.();
      offError?.();
    };
  }, [resetInactivityTimer]);

  function handleTap(): void {
    if (state === "thinking" || state === "speaking") {
      void fetch(`${DEFAULT_BACKEND_URL}/api/agent/stop`, { method: "POST" }).catch(
        (error: unknown) => {
          if (import.meta.env.DEV) console.debug("Stopping the Voice Agent failed", error);
        },
      );
      return;
    }
    // A normal click belongs to the floating control. It must never pull the
    // dashboard in front of the app the user is dictating into. The tray menu
    // and Dock icon remain the explicit ways to open the main window.
  }

  function handlePointerDown(event: React.PointerEvent<HTMLDivElement>): void {
    if (event.button !== 0) return;
    resetInactivityTimer();
    const pointerId = event.pointerId;
    dragRef.current = {
      pointerId,
      startClientX: event.clientX,
      startClientY: event.clientY,
      windowX: 0,
      windowY: 0,
      cursorX: 0,
      cursorY: 0,
      moving: false,
      moved: false,
      ready: false,
    };
    try {
      event.currentTarget.setPointerCapture(pointerId);
    } catch {
      // Pointer capture is best-effort; dragging still works inside the window.
    }
    const window = getCurrentWindow();
    void Promise.all([window.outerPosition(), cursorPosition()])
      .then(([position, cursor]) => {
        const drag = dragRef.current;
        if (!drag || drag.pointerId !== pointerId) return;
        drag.windowX = position.x;
        drag.windowY = position.y;
        drag.cursorX = cursor.x;
        drag.cursorY = cursor.y;
        drag.ready = true;
      })
      .catch(() => {});
  }

  function handlePointerMove(event: React.PointerEvent<HTMLDivElement>): void {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId || !drag.ready) return;
    const dx = event.clientX - drag.startClientX;
    const dy = event.clientY - drag.startClientY;
    if (!drag.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
    drag.moved = true;
    if (drag.moving) return;
    drag.moving = true;
    // Cursor and window coordinates are both physical pixels from the OS, avoiding
    // WKWebView's inconsistent DOM screenX/Y values on Retina and mixed-DPI displays.
    void cursorPosition()
      .then((cursor) => {
        if (dragRef.current !== drag) return;
        const nextX = Math.round(drag.windowX + cursor.x - drag.cursorX);
        const nextY = Math.round(drag.windowY + cursor.y - drag.cursorY);
        return getCurrentWindow().setPosition(new PhysicalPosition(nextX, nextY));
      })
      .catch(() => {})
      .finally(() => {
        drag.moving = false;
      });
  }

  function handlePointerUp(event: React.PointerEvent<HTMLDivElement>): void {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    dragRef.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // Capture may already have been released by the OS.
    }
    if (!drag.moved) handleTap();
  }

  async function handleContextMenu(event: React.MouseEvent): Promise<void> {
    event.preventDefault();
    resetInactivityTimer();
    try {
      const [modesResponse, statusResponse, correctionResponse] = await Promise.all([
        fetch(`${DEFAULT_BACKEND_URL}/api/llm/modes`),
        fetch(`${DEFAULT_BACKEND_URL}/api/llm/status`),
        fetch(`${DEFAULT_BACKEND_URL}/api/corrections/status`).catch(() => null),
      ]);
      let modeCount = 0;
      if (modesResponse.ok) {
        const data = (await modesResponse.json()) as {
          modes: Array<{ is_pinned: boolean }>;
        };
        modeCount = data.modes.filter((mode) => mode.is_pinned).length;
      }
      let llmEnabled = false;
      if (statusResponse.ok) {
        const status = (await statusResponse.json()) as { llm_enabled: boolean };
        llmEnabled = status.llm_enabled;
      }
      let polishAvailable = false;
      if (correctionResponse?.ok) {
        const correction = (await correctionResponse.json()) as {
          enabled?: boolean;
          installed?: boolean;
        };
        polishAvailable = correction.enabled === true && correction.installed === true;
      }

      const window = getCurrentWindow();
      const [outerPosition, scaleFactor] = await Promise.all([
        window.outerPosition(),
        window.scaleFactor(),
      ]);
      const x = Math.round(outerPosition.x / scaleFactor) + event.clientX;
      const y = Math.round(outerPosition.y / scaleFactor) + event.clientY;
      // Open even with no pinned modes so right-click always gives a clear explanation.
      await invoke("open_overlay_menu", {
        x,
        y,
        modeCount,
        canUseModes: llmEnabled || polishAvailable,
      });
    } catch (error) {
      if (import.meta.env.DEV) console.debug("Overlay context menu unavailable", error);
    }
  }

  const visualState: VoiceBarsMode = state === "idle" && hovered ? "hover" : state;

  return (
    <div className="overlay-stage">
      <div
        className="overlay-voice-pill"
        data-state={visualState}
        title={stateTooltip(state, connected)}
        style={{ opacity: state !== "idle" || userActive ? 1 : 0.4 }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={() => {
          dragRef.current = null;
        }}
        onMouseEnter={() => {
          setHovered(true);
          resetInactivityTimer();
        }}
        onMouseLeave={() => setHovered(false)}
        onContextMenu={(event) => void handleContextMenu(event)}
      >
        <VoiceBars mode={visualState} level={level} size={40} />
      </div>
    </div>
  );
}

function stateTooltip(state: OverlayState, connected: boolean): string {
  if (!connected) return "Ground Control - Connecting…";
  switch (state) {
    case "idle":
    case "hover":
      return "Ground Control - Ready";
    case "recording":
      return "Ground Control - Listening…";
    case "processing":
      return "Ground Control - Processing…";
    case "thinking":
      return "Voice Agent - Thinking… (click to stop)";
    case "speaking":
      return "Voice Agent - Speaking (click to stop)";
    case "done":
      return "Ground Control - Done!";
    case "skipped":
      return "Ground Control - Nothing detected";
  }
}
