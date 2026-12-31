/**
 * VoiceSection: introduces Ground Control Voice, the spoken assistant.
 * A scripted conversation (with an interruption) plus a bento of the details.
 */
import { motion } from "framer-motion";
import { Clock, Gauge, Hand, MonitorSmartphone } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";

import { fadeUp, stagger } from "../../lib/animations";
import { CARD_CLASS, SectionHeader } from "../ui";
import { ContextChip } from "../demo/ContextChip";
import { Keycap } from "../demo/Keycap";
import { PlaybackWidget } from "../demo/PlaybackWidget";
import { TypingBox } from "../demo/TypingBox";
import { VoiceOrb } from "../demo/VoiceOrb";
import type { OrbPhase } from "../demo/VoiceOrb";
import { VoicePickerStrip } from "../demo/VoicePickerStrip";
import type { VoiceOption } from "../demo/VoicePickerStrip";
import { useStoryboard } from "../demo/useStoryboard";

interface VoiceStep {
  duration: number;
  phase: OrbPhase;
  caption: string;
  question: string;
  answer?: string;
  interrupted?: boolean;
}

const Q1 = "Why does this build keep failing?";
const A1 =
  "The log shows the config file has no port set. Add a port under server, then run the build again. If it still";
const Q2 = "Which file is that?";
const A2 = "It's config.yaml in the project root, the one in your screenshot.";

const STEPS: readonly VoiceStep[] = [
  { duration: 2600, phase: "listening", caption: "Hold the shortcut and ask", question: Q1 },
  { duration: 1400, phase: "thinking", caption: "Reads your screenshot", question: Q1 },
  { duration: 4200, phase: "speaking", caption: "Answers out loud", question: Q1, answer: A1 },
  {
    duration: 2400,
    phase: "listening",
    caption: "Interrupt any time",
    question: Q2,
    interrupted: true,
  },
  { duration: 1200, phase: "thinking", caption: "Remembers the conversation", question: Q2 },
  { duration: 4200, phase: "speaking", caption: "Answers the follow-up", question: Q2, answer: A2 },
];

const VOICES: readonly VoiceOption[] = [
  { name: "Heart", hint: "Warm" },
  { name: "Bella", hint: "Bright" },
  { name: "George", hint: "Calm" },
  { name: "Emma", hint: "Clear" },
];

const LENGTHS = ["Short", "Balanced", "Detailed"] as const;

function Tile({
  className = "",
  icon,
  title,
  body,
  children,
}: {
  className?: string;
  icon: ReactNode;
  title: string;
  body: string;
  children?: ReactNode;
}) {
  return (
    <motion.div variants={fadeUp} className={`${CARD_CLASS} flex flex-col gap-3 p-6 ${className}`}>
      <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-zinc-50 text-accent">
        {icon}
      </div>
      <h3 className="text-lg font-semibold tracking-[-0.02em] text-ink">{title}</h3>
      <p className="text-sm leading-relaxed text-zinc-600">{body}</p>
      {children}
    </motion.div>
  );
}

function ConversationDemo() {
  const { ref: sceneRef, ...board } = useStoryboard<HTMLDivElement>(STEPS);
  const step = STEPS[board.index];

  return (
    <div
      ref={sceneRef}
      {...board.handlers}
      className={`${CARD_CLASS} relative flex flex-col items-center gap-6 overflow-hidden p-6 md:p-8`}
    >
      <div
        className="pointer-events-none absolute -top-28 left-1/2 h-64 w-64 -translate-x-1/2 rounded-full bg-accent/[0.09] blur-3xl"
        aria-hidden="true"
      />
      <div className="relative flex flex-col items-center gap-3">
        <VoiceOrb phase={step.phase} size={120} />
        <div className="flex items-center gap-2">
          <Keycap keys={["Option"]} size="sm" pressed={step.phase === "listening"} tone="light" />
          <motion.span
            key={step.caption}
            initial={{ opacity: 0, y: board.reduced ? 0 : 4 }}
            animate={{ opacity: 1, y: 0 }}
            className={`text-sm ${step.interrupted ? "font-medium text-rose-600" : "text-zinc-600"}`}
            aria-live="polite"
          >
            {step.caption}
          </motion.span>
        </div>
      </div>

      <PlaybackWidget
        phase={step.phase}
        question={step.question}
        tone="light"
        className="relative w-full max-w-md"
        context={<ContextChip kind="screenshot" label="build-error.png" tone="light" />}
        answer={
          step.answer ? (
            <TypingBox key={step.answer} text={step.answer} speed={30} />
          ) : step.interrupted ? (
            <span className="text-zinc-400 line-through">{A1}</span>
          ) : (
            <span className="text-zinc-400">…</span>
          )
        }
      />

      <div className="flex gap-1.5" role="tablist" aria-label="Conversation steps">
        {STEPS.map((s, i) => (
          <button
            key={`${s.caption}-${i}`}
            type="button"
            role="tab"
            aria-selected={i === board.index}
            aria-label={s.caption}
            onClick={() => board.jumpTo(i)}
            className="flex h-11 w-6 items-center justify-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full transition-[transform,background-color] ${
                i === board.index ? "scale-125 bg-accent" : "bg-zinc-300"
              }`}
            />
          </button>
        ))}
      </div>
    </div>
  );
}

/** Voice section with live conversation demo and detail tiles. */
export function VoiceSection() {
  const [voice, setVoice] = useState(VOICES[0].name);
  const [length, setLength] = useState<(typeof LENGTHS)[number]>("Balanced");

  return (
    <section id="voice" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-6xl px-6">
        <SectionHeader
          index="03"
          label="Ground Control Voice"
          meta="Complete-sentence speech in v1.5"
          title="Ask out loud. Hear the answer."
          subtitle="Hold Option+Space, ask a question, and keep the whole exchange in one calm workspace. Show it your screen or a document, type a follow-up, and hear a natural answer that is spoken on your Mac."
        />

        <motion.div
          variants={stagger}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.15 }}
          className="grid gap-4 lg:grid-cols-12"
        >
          <motion.div variants={fadeUp} className="lg:col-span-7 lg:row-span-2">
            <ConversationDemo />
          </motion.div>

          <Tile
            className="lg:col-span-5"
            icon={<MonitorSmartphone className="h-4 w-4" />}
            title="Show it what you mean"
            body="Attach selected text, a screenshot or a file like a PDF. Screenshots stay in memory and are never saved."
          >
            <div className="flex flex-wrap gap-1.5">
              <ContextChip kind="text" label="Selected text" tone="light" />
              <ContextChip kind="screenshot" label="Screenshot" tone="light" />
              <ContextChip kind="file" label="report.pdf" tone="light" />
            </div>
          </Tile>

          <Tile
            className="lg:col-span-5"
            icon={<Hand className="h-4 w-4" />}
            title="Interrupt any time"
            body="Press the shortcut again, click the overlay or hit Stop. It stops talking and listens."
          />

          <Tile
            className="lg:col-span-4"
            icon={<span className="text-sm font-semibold">41</span>}
            title="41 voices to choose from"
            body="Pick the one you like listening to. Speech is generated on your Mac."
          >
            <VoicePickerStrip voices={VOICES} selected={voice} onSelect={setVoice} tone="light" />
          </Tile>

          <Tile
            className="lg:col-span-4"
            icon={<Gauge className="h-4 w-4" />}
            title="As short as you like"
            body="Choose how long answers should be."
          >
            <div role="radiogroup" aria-label="Answer length" className="flex gap-1.5">
              {LENGTHS.map((l) => (
                <button
                  key={l}
                  type="button"
                  role="radio"
                  aria-checked={length === l}
                  onClick={() => setLength(l)}
                  className={`min-h-11 flex-1 rounded-lg border text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                    length === l
                      ? "border-accent/40 bg-accent-soft text-ink"
                      : "border-line bg-white text-zinc-500 hover:border-line-strong hover:text-ink"
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </Tile>

          <Tile
            className="lg:col-span-4"
            icon={<Clock className="h-4 w-4" />}
            title="Remembers the thread"
            body="Follow-up questions just work. It keeps the last 5 turns and forgets after 30 minutes of quiet."
          />
        </motion.div>

        <p className="mt-8 text-center text-sm text-zinc-500">
          Kokoro voice · 41 voices · synthesized on your Mac · complete sentences, not fragments
        </p>
        <p className="mt-1 text-center text-xs text-zinc-400">
          *Voice Agent needs an AI model set up. Speed depends on your Mac and provider.
        </p>
      </div>
    </section>
  );
}
