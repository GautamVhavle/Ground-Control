/**
 * Dictation: hold a hotkey, speak, and polished text lands in any app.
 */
import { motion } from "framer-motion";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { ACCENTS, DECK_CARD } from "../tokens";
import { AppWindow } from "../../demo/AppWindow";
import { Keycap } from "../../demo/Keycap";
import { OverlayPill, type OverlayState } from "../../demo/OverlayPill";
import { TypingBox } from "../../demo/TypingBox";
import { useStoryboard } from "../../demo/useStoryboard";
import { ALWAYS_ON_FEATURE, SPEED_CLAIM } from "../../../lib/messaging";

interface DictateStep {
  duration: number;
  pill: OverlayState | null;
  typing: boolean;
  caption: string;
}

const DICTATED = "Hi Anna, the launch brief is ready. I will send it to the team by Thursday.";

const STEPS: readonly DictateStep[] = [
  { duration: 1400, pill: null, typing: false, caption: "Click where you want the words" },
  { duration: 2800, pill: "listening", typing: false, caption: "Hold the hotkey and speak" },
  { duration: 1200, pill: "processing", typing: false, caption: "Transcribed on your Mac" },
  { duration: 4200, pill: "done", typing: true, caption: "Pasted into the app, ready to send" },
];

/** Slide 3: the dictation loop, with the 3x speed claim. */
export function DictateSlide() {
  const { ref, index, reduced } = useStoryboard<HTMLDivElement>(STEPS, {
    amount: 0.2,
    pauseOnInteraction: false,
  });
  const step = STEPS[index];
  const wpmBars = [
    { label: "Speaking", wpm: SPEED_CLAIM.speakingWPM, color: ACCENTS.ice },
    { label: "Typing", wpm: SPEED_CLAIM.typingWPM, color: "rgba(255,255,255,0.3)" },
  ];

  return (
    <SlideLayout
      kicker="Dictate"
      accent="ice"
      title={
        <>
          Speak. <span className="font-serif italic">It types.</span>
        </>
      }
      subtitle="Hold a hotkey, say it, let go. Clean text appears in whatever app you are using."
    >
      <div ref={ref} className="grid w-full grid-cols-[1.25fr_1fr] gap-6">
        <SlideItem>
          <div className="relative">
            <AppWindow title="Outlook: New message" bodyClassName="p-0">
              <div className="flex h-[300px] flex-col gap-3 p-6">
                <div className="flex gap-3 border-b border-white/[0.05] pb-2 text-[13px]">
                  <span className="text-white/35">To</span>
                  <span className="text-white/70">anna.weber@acme.example</span>
                </div>
                <div className="flex gap-3 border-b border-white/[0.05] pb-2 text-[13px]">
                  <span className="text-white/35">Subject</span>
                  <span className="text-white/70">Test report</span>
                </div>
                <TypingBox
                  key={step.typing ? "on" : "off"}
                  text={DICTATED}
                  active={step.typing || reduced}
                  speed={32}
                  placeholder="Write your message"
                  className="text-[16px] leading-relaxed text-white/85"
                />
              </div>
            </AppWindow>
            <div className="absolute inset-x-0 -bottom-5 flex justify-center">
              {step.pill && <OverlayPill state={step.pill} />}
            </div>
          </div>
          <div className="mt-9 flex items-center justify-center gap-3">
            <Keycap keys={["Option"]} size="md" pressed={step.pill === "listening"} />
            <motion.span
              key={step.caption}
              initial={{ opacity: 0, y: reduced ? 0 : 4 }}
              animate={{ opacity: 1, y: 0 }}
              className="text-[15px] text-white/60"
            >
              {step.caption}
            </motion.span>
          </div>
        </SlideItem>

        <div className="flex flex-col gap-4">
          <SlideItem>
            <div className={`${DECK_CARD} p-6`}>
              <p className="mb-4 font-mono text-[11px] tracking-[0.25em] text-white/35 uppercase">
                Words per minute
              </p>
              <div className="space-y-3">
                {wpmBars.map((bar) => (
                  <div key={bar.label} className="flex items-center gap-3">
                    <span className="w-20 text-[13px] text-white/55">{bar.label}</span>
                    <div className="h-3 flex-1 overflow-hidden rounded-full bg-white/[0.05]">
                      <motion.div
                        className="h-full origin-left rounded-full"
                        style={{ width: `${(bar.wpm / SPEED_CLAIM.speakingWPM) * 100}%`, background: bar.color }}
                        initial={{ scaleX: reduced ? 1 : 0 }}
                        animate={{ scaleX: 1 }}
                        transition={{ duration: 0.8, ease: "easeOut", delay: 0.3 }}
                      />
                    </div>
                    <span className="w-10 text-right font-mono text-[13px] text-white/70">{bar.wpm}</span>
                  </div>
                ))}
              </div>
              <p className="font-serif mt-4 text-[26px] text-white/90">
                <span style={{ color: ACCENTS.ice }}>{SPEED_CLAIM.multiplier}×</span> faster than typing
              </p>
            </div>
          </SlideItem>

          <SlideItem>
            <div className={`${DECK_CARD} p-6`}>
              <p className="mb-3 font-mono text-[11px] tracking-[0.25em] text-white/35 uppercase">
                {ALWAYS_ON_FEATURE.title}
              </p>
              <ul className="space-y-2">
                {ALWAYS_ON_FEATURE.features.map((feature) => (
                  <li key={feature} className="flex items-center gap-2.5 text-[14px] text-white/60">
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: ACCENTS.ice }} />
                    {feature}
                  </li>
                ))}
              </ul>
            </div>
          </SlideItem>
        </div>
      </div>
    </SlideLayout>
  );
}
