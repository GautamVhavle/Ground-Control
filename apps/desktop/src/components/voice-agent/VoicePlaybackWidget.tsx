/**
 * VoicePlaybackWidget - the Voice Agent's presence in the Dashboard header.
 *
 * Always a compact, fixed-height pill (orb and state) so its in-flow footprint
 * never changes. The conversation - question, live captions, context, playback controls -
 * lives in a popover panel anchored under the pill that overlays the page instead of
 * pushing it around.
 *
 * The panel opens by itself when a turn starts (or fails), stays open while the agent is
 * busy, and folds away a few seconds after the turn finished unless the pointer is over it
 * or focus is inside. The pill toggles it; Escape or a click outside closes it. Closing
 * never stops the agent.
 */

import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, m, useReducedMotion, type Transition } from "framer-motion";
import {
  AlertTriangle,
  ChevronDown,
  Copy,
  MessageSquarePlus,
  RefreshCw,
  RotateCcw,
  Square,
  X,
} from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type * as React from "react";

import { ActionTip } from "@/components/voice-agent/ActionTip";
import { formatHotkeyLabel } from "@/lib/platform";
import {
  describeError,
  engineStateLabel,
  toPlainSpeechText,
} from "@/components/voice-agent/agentFormat";
import { VoiceOrb } from "@/components/voice-agent/VoiceOrb";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  askAgent,
  fetchSettings,
  replayAgent,
  resetConversation,
  stopAgent,
} from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import { useVoiceAgentStore, type AgentPhase } from "@/stores/voiceAgent";

/** Props of {@link VoicePlaybackWidget}. */
export interface VoicePlaybackWidgetProps {
  /** Whether the Voice Agent is the active transformation. */
  modeActive: boolean;
}

/** How long the panel stays open after a finished turn when nobody is interacting with it. */
const AUTO_COLLAPSE_MS = 8000;

const FOCUS_RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent";

/** Short state shown inside the pill while a turn is in progress. */
const PILL_LABEL: Record<Exclude<AgentPhase, "idle">, string> = {
  listening: "Listening…",
  thinking: "Thinking…",
  speaking: "Speaking…",
  error: "Needs attention",
};

/** Eyebrow shown in the panel header (deliberately different wording from the pill). */
const EYEBROW: Record<AgentPhase, string> = {
  idle: "Last answer",
  listening: "I’m listening",
  thinking: "Working on it",
  speaking: "Answering out loud",
  error: "Something went wrong",
};

const EYEBROW_TEXT_CLASS: Record<AgentPhase, string> = {
  idle: "text-muted-foreground",
  listening: "text-destructive",
  thinking: "text-agent-violet",
  speaking: "text-agent-cyan",
  error: "text-destructive",
};

const PILL_BORDER_CLASS: Record<AgentPhase, string> = {
  idle: "border-border hover:border-agent-violet/40",
  listening: "border-destructive/50",
  thinking: "border-agent-violet/50",
  speaking: "border-agent-cyan/50",
  error: "border-destructive/50",
};

/** Whether moving from `prev` to `next` starts an interaction that should open the panel. */
function startsInteraction(prev: AgentPhase, next: AgentPhase): boolean {
  if (next === "listening" || next === "error") return true;
  return (next === "thinking" || next === "speaking") && (prev === "idle" || prev === "error");
}

interface PulseProps {
  reduced: boolean;
  className: string;
  delay?: number;
}

/** Ambient pulsing block used for the streaming caret and the loading skeleton. */
function Pulse({ reduced, className, delay = 0 }: PulseProps): React.JSX.Element {
  return (
    <m.span
      aria-hidden="true"
      className={className}
      animate={reduced ? { opacity: 0.6 } : { opacity: [0.9, 0.25, 0.9] }}
      transition={
        reduced ? { duration: 0 } : { duration: 1.3, repeat: Infinity, ease: "easeInOut", delay }
      }
    />
  );
}

const ENTER: Transition = { duration: 0.2, ease: "easeOut" };
const LEAVE: Transition = { duration: 0.15, ease: "easeIn" };
const INSTANT: Transition = { duration: 0 };

/** Live Voice Agent pill with a conversation popover for the Dashboard header. */
export function VoicePlaybackWidget({ modeActive }: VoicePlaybackWidgetProps): React.JSX.Element {
  const reduced = useReducedMotion() ?? false;
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const panelId = useId();

  const phase = useVoiceAgentStore((s) => s.phase);
  const level = useVoiceAgentStore((s) => s.level);
  const question = useVoiceAgentStore((s) => s.question);
  const answer = useVoiceAgentStore((s) => s.answer);
  const contextSummary = useVoiceAgentStore((s) => s.contextSummary);
  const engineState = useVoiceAgentStore((s) => s.engineState);
  const lastError = useVoiceAgentStore((s) => s.lastError);
  const textOnly = useVoiceAgentStore((s) => s.textOnly);
  const clearError = useVoiceAgentStore((s) => s.clearError);

  const settingsQuery = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });
  const showCaptions = settingsQuery.data?.voice_agent.show_captions ?? true;
  const rawHotkey = settingsQuery.data?.hotkeys.record_combination;
  const hotkey = rawHotkey ? formatHotkeyLabel(rawHotkey) : "your hotkey";

  // ── Open / close ──────────────────────────────────────────────────────────
  const [open, setOpen] = useState(() => phase !== "idle" || lastError !== null);
  const [prevPhase, setPrevPhase] = useState(phase);
  if (phase !== prevPhase) {
    setPrevPhase(phase);
    if (startsInteraction(prevPhase, phase)) setOpen(true);
  }
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);

  const wrapperRef = useRef<HTMLDivElement>(null);
  const pillRef = useRef<HTMLButtonElement>(null);

  const visible = modeActive || phase !== "idle" || answer !== "";
  const showing = visible && open;

  // Fold away a while after the turn finished, unless the user is engaged with the panel.
  useEffect(() => {
    if (!showing || phase !== "idle" || hovered || focused) return;
    const timer = window.setTimeout(() => setOpen(false), AUTO_COLLAPSE_MS);
    return () => window.clearTimeout(timer);
  }, [showing, phase, hovered, focused]);

  // Escape and clicks outside close the panel (the agent keeps running).
  useEffect(() => {
    if (!showing) return;
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key !== "Escape") return;
      if (wrapperRef.current?.contains(document.activeElement)) pillRef.current?.focus();
      setOpen(false);
    };
    const onPointerDown = (event: Event): void => {
      const target = event.target;
      if (target instanceof Node && wrapperRef.current?.contains(target)) return;
      setOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
    };
  }, [showing]);

  // ── Captions ──────────────────────────────────────────────────────────────
  const plainAnswer = useMemo(() => toPlainSpeechText(answer), [answer]);
  const busy = phase === "thinking" || phase === "speaking";

  // Follow the stream while the agent is answering; show the start once it is done.
  const captionsRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = captionsRef.current;
    if (el) el.scrollTop = busy ? el.scrollHeight : 0;
  }, [plainAnswer, busy, showing]);

  // ── Actions ───────────────────────────────────────────────────────────────
  async function run(action: () => Promise<unknown>, failTitle: string): Promise<void> {
    try {
      await action();
    } catch (error) {
      notify.error(failTitle, describeError(error));
    }
  }

  const handleStop = (): void => void run(() => stopAgent(backendUrl), "Couldn't stop the agent");
  const handleReplay = (): void =>
    void run(() => replayAgent(backendUrl), "Couldn't replay the answer");
  const handleReset = (): void =>
    void run(async () => {
      await resetConversation(backendUrl);
      notify.success("New conversation started");
    }, "Couldn't start a new conversation");
  const handleRetry = (): void =>
    void run(async () => {
      await askAgent(question, backendUrl);
      clearError();
    }, "Couldn't ask again");
  const handleCopy = (): void =>
    void run(async () => {
      // The original markdown, not the caption text.
      await navigator.clipboard.writeText(answer);
      notify.success("Answer copied");
    }, "Couldn't copy the answer");

  // ── Presentation ──────────────────────────────────────────────────────────
  const popoverMotion = reduced
    ? {
        initial: { opacity: 0 },
        animate: { opacity: 1, transition: INSTANT },
        exit: { opacity: 0, transition: INSTANT },
      }
    : {
        initial: { opacity: 0, y: -6 },
        animate: { opacity: 1, y: 0, transition: ENTER },
        exit: { opacity: 0, y: -4, transition: LEAVE },
      };

  const pillLabel =
    phase === "idle"
      ? engineState === "ready"
        ? "Voice Agent ready"
        : engineStateLabel(engineState)
      : PILL_LABEL[phase];
  const awaitingText = answer === "" && lastError === null;

  return (
    <AnimatePresence initial={false}>
      {visible && (
        <m.div
          key="voice-agent-widget"
          ref={wrapperRef}
          role="region"
          aria-label="Voice Agent"
          className="relative shrink-0"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1, transition: reduced ? INSTANT : ENTER }}
          exit={{ opacity: 0, transition: reduced ? INSTANT : LEAVE }}
          onPointerEnter={() => setHovered(true)}
          onPointerLeave={() => setHovered(false)}
          onFocus={() => setFocused(true)}
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false);
          }}
        >
          {/* ── Pill: fixed height, the only thing that takes up layout space ─────── */}
          <button
            ref={pillRef}
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={showing}
            aria-controls={panelId}
            title={showing ? "Hide details" : "Show details"}
            className={cn(
              "relative flex h-11 w-[17rem] max-w-full items-center gap-2.5 overflow-hidden rounded-full border bg-surface/90 py-1 pl-1.5 pr-3 shadow-lg backdrop-blur-xl transition-colors duration-150",
              FOCUS_RING,
              showing ? "border-agent-violet/50 shadow-agent-glow" : PILL_BORDER_CLASS[phase],
            )}
          >
            <span
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 bg-agent-aurora opacity-60"
            />
            <VoiceOrb phase={phase} level={level} size={32} className="relative" />
            <span
              className={cn(
                "relative min-w-0 flex-1 truncate text-left text-sm font-medium",
                phase === "error" ? "text-destructive" : "text-foreground",
              )}
            >
              {pillLabel}
            </span>
            <m.span
              aria-hidden="true"
              className="relative flex text-muted-foreground"
              initial={false}
              animate={{ rotate: showing ? 180 : 0 }}
              transition={reduced ? INSTANT : { duration: 0.2, ease: "easeInOut" }}
            >
              <ChevronDown className="h-4 w-4" />
            </m.span>
          </button>

          {/* ── Popover: overlays the page, never pushes layout ───────────────────── */}
          <AnimatePresence>
            {showing && (
              <m.div
                key="panel"
                id={panelId}
                role="group"
                aria-label="Voice Agent conversation"
                className="absolute right-0 top-full z-30 mt-2 w-[380px] max-w-[calc(100vw-2rem)] origin-top-right"
                {...popoverMotion}
              >
                <div
                  className={cn(
                    "relative flex max-h-[22rem] flex-col gap-3 overflow-hidden rounded-2xl border bg-surface/95 p-4 shadow-2xl shadow-agent-ink backdrop-blur-xl",
                    phase === "listening" || phase === "error"
                      ? "border-destructive/30"
                      : "border-agent-violet/30",
                  )}
                >
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 bg-agent-aurora opacity-70"
                  />

                  {/* Header */}
                  <div className="relative flex shrink-0 items-center gap-3">
                    <VoiceOrb phase={phase} level={level} size={40} />
                    <div className="flex min-w-0 flex-1 flex-col">
                      <p
                        role="status"
                        className={cn(
                          "text-xs font-semibold uppercase tracking-wider",
                          EYEBROW_TEXT_CLASS[phase],
                        )}
                      >
                        {phase === "idle" && answer === "" ? "Ready" : EYEBROW[phase]}
                      </p>
                      {question !== "" && (
                        <p className="truncate text-sm text-foreground" title={question}>
                          {`“${question}”`}
                        </p>
                      )}
                    </div>
                    <ActionTip label="Close (Esc)" side="left">
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => setOpen(false)}
                        aria-label="Close Voice Agent details"
                        className={cn(
                          "-mr-1.5 h-11 w-11 shrink-0 rounded-full text-muted-foreground hover:text-foreground",
                          FOCUS_RING,
                        )}
                      >
                        <X className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </ActionTip>
                  </div>

                  {/* Context + notes */}
                  {(contextSummary !== null || textOnly) && (
                    <div className="relative flex shrink-0 flex-wrap gap-1.5">
                      {contextSummary !== null && (
                        <span className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-border bg-background/60 px-2.5 py-1 text-xs text-muted-foreground">
                          <span aria-hidden="true">📎</span>
                          <span className="truncate">{contextSummary}</span>
                        </span>
                      )}
                      {textOnly && (
                        <span className="inline-flex items-center rounded-full border border-agent-amber/30 bg-agent-amber/10 px-2.5 py-1 text-xs text-agent-amber">
                          Voice unavailable, answer shown as text only
                        </span>
                      )}
                    </div>
                  )}

                  {/* Captions (plain text; the stored answer is raw markdown) */}
                  {showCaptions && plainAnswer !== "" && (
                    <div
                      ref={captionsRef}
                      role="log"
                      aria-live="polite"
                      aria-label="Live captions"
                      // Focusable so keyboard users can scroll a long answer.
                      tabIndex={0}
                      className={cn(
                        "relative min-h-0 flex-1 overflow-y-auto whitespace-pre-line rounded-xl border border-border/60 bg-background/50 px-3.5 py-3 text-sm leading-6 text-foreground",
                        FOCUS_RING,
                      )}
                    >
                      {plainAnswer}
                      {busy && (
                        <Pulse
                          reduced={reduced}
                          className="ml-1 inline-block h-4 w-0.5 translate-y-0.5 rounded-full bg-agent-cyan"
                        />
                      )}
                    </div>
                  )}

                  {/* Nothing to show yet */}
                  {awaitingText && (
                    <div className="relative shrink-0 rounded-xl border border-dashed border-border/70 bg-background/30 px-3.5 py-3">
                      {busy ? (
                        <div aria-hidden="true" className="flex flex-col gap-2 py-1">
                          <Pulse
                            reduced={reduced}
                            className="h-2.5 w-11/12 rounded-full bg-muted-foreground/30"
                          />
                          <Pulse
                            reduced={reduced}
                            delay={0.15}
                            className="h-2.5 w-8/12 rounded-full bg-muted-foreground/30"
                          />
                          <Pulse
                            reduced={reduced}
                            delay={0.3}
                            className="h-2.5 w-5/12 rounded-full bg-muted-foreground/30"
                          />
                        </div>
                      ) : (
                        <p className="text-sm text-muted-foreground">
                          {phase === "listening"
                            ? "Go ahead and ask your question."
                            : `Hold ${hotkey} and ask. The answer shows up here.`}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Error */}
                  {lastError !== null && (
                    <div
                      role="alert"
                      className="relative flex shrink-0 items-center gap-2.5 rounded-xl border border-destructive/30 bg-destructive/10 py-1.5 pl-3 pr-1.5"
                    >
                      <AlertTriangle className="h-4 w-4 shrink-0 text-destructive" aria-hidden="true" />
                      <p className="min-w-0 flex-1 break-words text-xs leading-5 text-foreground">
                        {lastError}
                      </p>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={handleRetry}
                        disabled={question === ""}
                        className={cn(
                          "h-11 shrink-0 rounded-lg px-3 text-sm text-destructive hover:text-foreground",
                          FOCUS_RING,
                        )}
                      >
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                        Retry
                      </Button>
                    </div>
                  )}

                  {/* Controls */}
                  <div className="relative flex shrink-0 items-center gap-1 border-t border-border/60 pt-3">
                    {busy && (
                      <ActionTip label="Stop the agent">
                        <Button
                          variant="ghost"
                          onClick={handleStop}
                          aria-label="Stop"
                          className={cn(
                            "h-11 rounded-full px-4 text-destructive hover:text-destructive",
                            FOCUS_RING,
                          )}
                        >
                          <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                          Stop
                        </Button>
                      </ActionTip>
                    )}
                    {answer !== "" && !busy && (
                      <ActionTip label="Hear the answer again">
                        <Button
                          variant="ghost"
                          onClick={handleReplay}
                          aria-label="Replay answer"
                          className={cn("h-11 rounded-full px-4 text-foreground", FOCUS_RING)}
                        >
                          <RotateCcw className="h-4 w-4" aria-hidden="true" />
                          Replay
                        </Button>
                      </ActionTip>
                    )}
                    {answer !== "" && (
                      <ActionTip label="Copy the answer, formatting included">
                        <Button
                          variant="ghost"
                          onClick={handleCopy}
                          aria-label="Copy answer"
                          className={cn("h-11 rounded-full px-4 text-foreground", FOCUS_RING)}
                        >
                          <Copy className="h-4 w-4" aria-hidden="true" />
                          Copy
                        </Button>
                      </ActionTip>
                    )}
                    <span className="flex-1" />
                    <ActionTip label="New conversation">
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={handleReset}
                        aria-label="New conversation"
                        className={cn(
                          "h-11 w-11 shrink-0 rounded-full text-muted-foreground hover:text-foreground",
                          FOCUS_RING,
                        )}
                      >
                        <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </ActionTip>
                  </div>
                </div>
              </m.div>
            )}
          </AnimatePresence>
        </m.div>
      )}
    </AnimatePresence>
  );
}
