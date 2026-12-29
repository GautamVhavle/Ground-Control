/**
 * Voice: ask out loud, hear the answer. A scripted conversation with an interruption.
 */
import { useState } from "react";
import { motion } from "framer-motion";
import { Brain, Hand, MonitorSmartphone } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { ACCENTS, DECK_CARD } from "../tokens";
import { ContextChip } from "../../demo/ContextChip";
import { Keycap } from "../../demo/Keycap";
import { PlaybackWidget } from "../../demo/PlaybackWidget";
import { TypingBox } from "../../demo/TypingBox";
import { VoiceOrb } from "../../demo/VoiceOrb";
import type { OrbPhase } from "../../demo/VoiceOrb";
import { VoicePickerStrip } from "../../demo/VoicePickerStrip";
import type { VoiceOption } from "../../demo/VoicePickerStrip";
import { useStoryboard } from "../../demo/useStoryboard";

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
  { duration: 2400, phase: "listening", caption: "Interrupt any time", question: Q2, interrupted: true },
  { duration: 1200, phase: "thinking", caption: "Remembers the conversation", question: Q2 },
  { duration: 4200, phase: "speaking", caption: "Answers the follow-up", question: Q2, answer: A2 },
];

const VOICES: readonly VoiceOption[] = [
  { name: "Heart", hint: "Warm" },
  { name: "Bella", hint: "Bright" },
  { name: "George", hint: "Calm" },
  { name: "Emma", hint: "Clear" },
];

/** Slide 6: Ground Control Voice, the spoken assistant (marked NEW). */
export function VoiceSlide() {
  const { ref, index, reduced } = useStoryboard<HTMLDivElement>(STEPS, {
    amount: 0.2,
    pauseOnInteraction: false,
  });
  const step = STEPS[index];
  const [voice, setVoice] = useState(VOICES[0].name);

  return (
    <SlideLayout
      kicker="Ground Control Voice"
      accent="ember"
      title={
        <>
          Ask out loud. <span className="font-serif italic">Hear the answer.</span>
          <span
            className="ml-4 inline-block -translate-y-2 rounded-full border px-3 py-1 align-middle font-sans text-[12px] font-semibold tracking-wider uppercase"
            style={{ borderColor: `${ACCENTS.ember}55`, background: `${ACCENTS.ember}1f`, color: ACCENTS.ember }}
          >
            New
          </span>
        </>
      }
      subtitle="Same shortcut, different mode. Show it your screen or a document, and it talks back in a natural voice that runs on your Mac."
    >
      <div ref={ref} className="grid w-full grid-cols-[1.25fr_1fr] gap-6">
        <SlideItem>
          <div className={`${DECK_CARD} relative flex h-[372px] items-center gap-6 overflow-hidden px-8`}>
            <div
              className="pointer-events-none absolute -top-20 left-10 h-64 w-64 rounded-full blur-3xl"
              style={{ background: `${ACCENTS.ember}18` }}
              aria-hidden="true"
            />
            <div className="relative flex w-[170px] shrink-0 flex-col items-center gap-4">
              <VoiceOrb phase={step.phase} size={130} />
              <Keycap keys={["Option"]} size="sm" pressed={step.phase === "listening"} />
              <motion.span
                key={step.caption}
                initial={{ opacity: 0, y: reduced ? 0 : 4 }}
                animate={{ opacity: 1, y: 0 }}
                className="h-10 text-center text-[13px] leading-snug"
                style={{ color: step.interrupted ? ACCENTS.ember : "rgba(255,255,255,0.6)" }}
                aria-live="polite"
              >
                {step.caption}
              </motion.span>
            </div>
            <PlaybackWidget
              phase={step.phase}
              question={step.question}
              className="relative min-w-0 flex-1"
              context={<ContextChip kind="screenshot" label="build-error.png" />}
              answer={
                step.answer ? (
                  <TypingBox key={step.answer} text={step.answer} speed={30} />
                ) : step.interrupted ? (
                  <span className="text-white/35 line-through">{A1}</span>
                ) : (
                  <span className="text-white/30">…</span>
                )
              }
            />
          </div>
        </SlideItem>

        <div className="flex flex-col gap-4">
          <SlideItem>
            <div className={`${DECK_CARD} h-[112px] p-5`}>
              <div className="mb-2 flex items-center gap-2.5">
                <MonitorSmartphone className="h-4 w-4" style={{ color: ACCENTS.ember }} />
                <h3 className="text-[16px] font-semibold text-white">Show it what you mean</h3>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <ContextChip kind="text" label="Selected text" />
                <ContextChip kind="screenshot" label="Screenshot" />
                <ContextChip kind="file" label="report.pdf" />
              </div>
              <p className="mt-2 text-[12px] text-white/40">Screenshots stay in memory and are never saved.</p>
            </div>
          </SlideItem>

          <SlideItem>
            <div className={`${DECK_CARD} h-[112px] p-5`}>
              <div className="mb-2 flex items-center gap-2.5">
                <Hand className="h-4 w-4" style={{ color: ACCENTS.ember }} />
                <h3 className="text-[16px] font-semibold text-white">Interrupt, then follow up</h3>
              </div>
              <p className="text-[13.5px] leading-relaxed text-white/55">
                Press the shortcut to cut in. It remembers the last 5 turns and forgets after 30 quiet minutes.
              </p>
            </div>
          </SlideItem>

          <SlideItem>
            <div className={`${DECK_CARD} h-[112px] p-5`}>
              <div className="mb-2 flex items-center gap-2.5">
                <Brain className="h-4 w-4" style={{ color: ACCENTS.ember }} />
                <h3 className="text-[16px] font-semibold text-white">41 voices, your pace</h3>
              </div>
              <VoicePickerStrip voices={VOICES} selected={voice} onSelect={setVoice} />
            </div>
          </SlideItem>
        </div>
      </div>
    </SlideLayout>
  );
}
