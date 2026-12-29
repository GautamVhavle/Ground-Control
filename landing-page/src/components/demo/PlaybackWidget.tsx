/**
 * PlaybackWidget: a lightweight replica of the desktop Voice Agent panel
 * (question, live captions and Stop / Replay / Copy / New conversation).
 * The buttons are decorative in the demo, so they are rendered as non-focusable.
 */
import { Copy, MessageSquarePlus, RotateCcw, Square } from "lucide-react";
import type { ReactNode } from "react";

import { VoiceOrb, type OrbPhase } from "./VoiceOrb";

/** Surface the widget sits on. */
export type PlaybackTone = "dark" | "light";

/** Props for {@link PlaybackWidget}. */
export interface PlaybackWidgetProps {
  /** Orb and label state. */
  phase: OrbPhase;
  /** What the user asked. */
  question?: string;
  /** Answer captions (already typed or a TypingBox). */
  answer?: ReactNode;
  /** Optional context row (e.g. ContextChip). */
  context?: ReactNode;
  /** Surface tone. Defaults to dark. */
  tone?: PlaybackTone;
  /** Extra classes. */
  className?: string;
}

const EYEBROW: Record<PlaybackTone, Record<OrbPhase, { text: string; tone: string }>> = {
  dark: {
    idle: { text: "Last answer", tone: "text-white/40" },
    listening: { text: "I'm listening", tone: "text-[#fb7185]" },
    thinking: { text: "Working on it", tone: "text-[#a78bfa]" },
    speaking: { text: "Answering out loud", tone: "text-[#00d4ff]" },
  },
  light: {
    idle: { text: "Last answer", tone: "text-zinc-400" },
    listening: { text: "I'm listening", tone: "text-rose-600" },
    thinking: { text: "Working on it", tone: "text-violet-600" },
    speaking: { text: "Answering out loud", tone: "text-blue-600" },
  },
};

const ACTIONS = [
  { icon: Square, label: "Stop" },
  { icon: RotateCcw, label: "Replay" },
  { icon: Copy, label: "Copy" },
  { icon: MessageSquarePlus, label: "New conversation" },
] as const;

/** Voice conversation card with captions and playback controls. */
export function PlaybackWidget({
  phase,
  question,
  answer,
  context,
  tone = "dark",
  className = "",
}: PlaybackWidgetProps) {
  const eyebrow = EYEBROW[tone][phase];
  const surface =
    tone === "dark"
      ? "border-white/[0.08] bg-[#0b0b14]/95 shadow-[0_24px_60px_-20px_rgba(0,0,0,0.9)] backdrop-blur"
      : "border-line bg-white shadow-[0_1px_2px_rgba(17,17,19,0.04),0_16px_40px_-24px_rgba(17,17,19,0.22)]";
  const questionClass = tone === "dark" ? "text-white/80" : "text-ink";
  const answerClass =
    tone === "dark"
      ? "bg-white/[0.03] text-white/75"
      : "border border-line bg-zinc-50 text-zinc-700";
  const actionClass = tone === "dark" ? "text-white/40" : "text-zinc-400";

  return (
    <div className={`rounded-2xl border p-4 ${surface} ${className}`}>
      <div className="flex items-center gap-3">
        <VoiceOrb phase={phase} size={36} />
        <div className="min-w-0">
          <p className={`font-mono text-[10px] uppercase tracking-[0.18em] ${eyebrow.tone}`}>
            {eyebrow.text}
          </p>
          {question && <p className={`truncate text-sm ${questionClass}`}>“{question}”</p>}
        </div>
      </div>
      {context && <div className="mt-3 flex flex-wrap gap-1.5">{context}</div>}
      {answer && (
        <div className={`mt-3 min-h-[3.5rem] rounded-xl p-3 text-[13px] leading-relaxed ${answerClass}`}>
          {answer}
        </div>
      )}
      <div className="mt-3 flex items-center gap-1" aria-hidden="true">
        {ACTIONS.map(({ icon: Icon, label }) => (
          <span
            key={label}
            title={label}
            className={`inline-flex h-7 items-center gap-1.5 rounded-lg px-2 text-[11px] ${actionClass}`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{label}</span>
          </span>
        ))}
      </div>
    </div>
  );
}
