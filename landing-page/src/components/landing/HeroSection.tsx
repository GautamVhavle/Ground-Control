/**
 * HeroSection: headline plus a live three-act demo (dictate, rewrite, ask and hear).
 * The demo sits in a dark product frame so it reads like the real desktop app
 * against the light paper page.
 */
import { AnimatePresence, motion } from "framer-motion";
import { ArrowDown, ArrowRight, Check, Download, Pause, Play } from "lucide-react";

import { LINKS } from "../../lib/constants";
import { EASE_OUT, fadeUp, heroTransition, stagger } from "../../lib/animations";
import { AmbientGlow } from "../ui";
import { AppWindow } from "../demo/AppWindow";
import { ContextChip } from "../demo/ContextChip";
import { Keycap } from "../demo/Keycap";
import { OverlayPill, type OverlayState } from "../demo/OverlayPill";
import { PlaybackWidget } from "../demo/PlaybackWidget";
import { TypingBox } from "../demo/TypingBox";
import { useStoryboard, type StoryStep } from "../demo/useStoryboard";
import type { OrbPhase } from "../demo/VoiceOrb";

type Act = "dictate" | "rewrite" | "ask";

interface HeroBeat extends StoryStep {
  act: Act;
  beat: string;
}

const BEATS: readonly HeroBeat[] = [
  { act: "dictate", beat: "press", duration: 900 },
  { act: "dictate", beat: "listen", duration: 1800 },
  { act: "dictate", beat: "type", duration: 3200 },
  { act: "rewrite", beat: "raw", duration: 1800 },
  { act: "rewrite", beat: "polish", duration: 1000 },
  { act: "rewrite", beat: "done", duration: 2800 },
  { act: "ask", beat: "attach", duration: 1300 },
  { act: "ask", beat: "listen", duration: 1800 },
  { act: "ask", beat: "think", duration: 1100 },
  { act: "ask", beat: "speak", duration: 4200 },
];

const ACTS: readonly { id: Act; label: string; hint: string }[] = [
  { id: "dictate", label: "Speak", hint: "Your words, typed for you" },
  { id: "rewrite", label: "Rewrite", hint: "Rough speech, polished text" },
  { id: "ask", label: "Ask and hear", hint: "Answers spoken back" },
];

const DICTATED = "Thanks Anna, I'll send the updated test plan by Thursday.";
const RAW = "so um can we move the thing to friday";
const POLISHED = "Could we move the design review to Friday?";
const QUESTION = "What does this error mean?";
const ANSWER =
  "The service timed out reaching the database. Check the connection string in your config, then retry.";

const TRUST = ["Apple silicon native", "Works offline", "No account", "MIT open source"];

const SPECS = [
  { value: "3×", label: "faster than typing" },
  { value: "0", label: "bytes of speech uploaded" },
  { value: "99+", label: "languages via Whisper" },
  { value: "MIT", label: "free & open source" },
] as const;

const SPEC_CELL_CLASS = [
  "py-6",
  "border-l border-line py-6 pl-5 md:pl-6",
  "border-t border-line py-6 md:border-l md:border-t-0 md:pl-6",
  "border-l border-t border-line py-6 pl-5 md:border-t-0 md:pl-6",
] as const;

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-paper";

function firstBeatOf(act: Act): number {
  return BEATS.findIndex((b) => b.act === act);
}

function overlayFor(act: Act, beat: string): OverlayState | null {
  if (act === "dictate") return beat === "type" ? "done" : beat === "listen" ? "listening" : null;
  if (act === "rewrite") return beat === "polish" ? "processing" : beat === "done" ? "done" : null;
  return null;
}

function orbFor(beat: string): OrbPhase {
  if (beat === "listen") return "listening";
  if (beat === "think") return "thinking";
  if (beat === "speak") return "speaking";
  return "idle";
}

function DictateScene({ beat }: { beat: string }) {
  return (
    <AppWindow title="Teams: Anna Weber" bodyClassName="min-h-[232px] space-y-4 p-5">
      <div className="max-w-[82%] rounded-2xl rounded-tl-sm bg-white/[0.05] px-4 py-2.5 text-sm text-white/70">
        Can you share the new test plan this week?
      </div>
      <div className="flex items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3 text-sm text-white/85">
        <TypingBox
          text={DICTATED}
          active={beat === "type"}
          speed={30}
          placeholder="Type a message"
          className="flex-1"
        />
      </div>
      <div className="flex items-center gap-2 text-xs text-white/40">
        <Keycap keys={["Option"]} size="sm" pressed={beat !== "type"} />
        <span>{beat === "type" ? "Released. Text pasted." : "Hold and speak"}</span>
      </div>
    </AppWindow>
  );
}

function RewriteScene({ beat }: { beat: string }) {
  const polished = beat === "done";
  return (
    <AppWindow
      title="Outlook: Re: Design review"
      accessory={
        <span className="rounded-full border border-[#a78bfa]/30 bg-[#a78bfa]/10 px-2 py-0.5 font-mono text-[10px] text-[#c4b5fd]">
          Professional
        </span>
      }
      bodyClassName="min-h-[232px] space-y-4 p-5"
    >
      <div>
        <p className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.2em] text-white/30">
          You said
        </p>
        <p
          className={`text-sm italic transition-opacity duration-500 ${
            polished ? "text-white/30" : "text-white/70"
          }`}
        >
          "{RAW}"
        </p>
      </div>
      <div className="h-px bg-white/[0.05]" />
      <div>
        <p className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.2em] text-[#00ff88]/60">
          Ground Control wrote
        </p>
        <p className="min-h-[1.5em] text-base text-white/90">
          <TypingBox
            text={POLISHED}
            active={polished}
            speed={26}
            placeholder={beat === "polish" ? "Rewriting..." : ""}
          />
        </p>
      </div>
    </AppWindow>
  );
}

function AskScene({ beat }: { beat: string }) {
  return (
    <PlaybackWidget
      className="min-h-[260px]"
      phase={orbFor(beat)}
      question={beat === "attach" ? undefined : QUESTION}
      context={
        <AnimatePresence>
          <ContextChip key="shot" kind="screenshot" label="Screenshot: build log" />
        </AnimatePresence>
      }
      answer={
        beat === "speak" ? (
          <TypingBox text={ANSWER} active speed={34} caret={false} />
        ) : beat === "think" ? (
          <span className="text-white/35">Reading your screenshot...</span>
        ) : null
      }
    />
  );
}

function HeroDemo() {
  const { ref: sceneRef, ...story } = useStoryboard<HTMLDivElement>(BEATS, {
    amount: 0.3,
    pauseOnInteraction: false,
  });
  const current = BEATS[story.index] ?? BEATS[0];
  const overlay = overlayFor(current.act, current.beat);

  return (
    <div ref={sceneRef} className="relative w-full" {...story.handlers}>
      <div className="relative overflow-hidden rounded-[1.75rem] border border-black/10 bg-[#09090b] p-2 shadow-[0_40px_90px_-30px_rgba(17,17,24,0.45),0_12px_30px_-12px_rgba(17,17,24,0.22)] sm:p-2.5">
        <div className="dark-grid pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="relative rounded-[1.25rem] border border-white/[0.06] bg-[#0b0b10]/70 p-3 sm:p-4">
          <div
            role="tablist"
            aria-label="Demo chapters"
            className="mb-4 flex items-center gap-0.5 rounded-full border border-white/[0.08] bg-white/[0.03] p-1 sm:gap-1"
          >
            {ACTS.map((act) => {
              const active = current.act === act.id;
              return (
                <button
                  key={act.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => story.jumpTo(firstBeatOf(act.id))}
                  className="relative min-w-0 flex-1 rounded-full px-2 py-2 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6] sm:px-3 sm:text-xs"
                >
                  {active && (
                    <motion.span
                      layoutId="hero-act"
                      className="absolute inset-0 rounded-full bg-white/[0.1]"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                    />
                  )}
                  <span
                    className={`relative ${active ? "text-white" : "text-white/45 hover:text-white/70"}`}
                  >
                    {act.label}
                  </span>
                </button>
              );
            })}
            <button
              type="button"
              onClick={story.togglePlay}
              aria-label={story.playing ? "Pause demo" : "Play demo"}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-white/45 transition-colors hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6]"
            >
              {story.playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            </button>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={current.act}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.3, ease: "easeOut" }}
              role="tabpanel"
              aria-label={ACTS.find((a) => a.id === current.act)?.hint}
              className="min-h-[285px]"
            >
              {current.act === "dictate" && <DictateScene beat={current.beat} />}
              {current.act === "rewrite" && <RewriteScene beat={current.beat} />}
              {current.act === "ask" && <AskScene beat={current.beat} />}
            </motion.div>
          </AnimatePresence>

          <div className="mt-5 flex h-10 justify-center">
            <AnimatePresence>
              {overlay && (
                <motion.div
                  key={overlay}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 8 }}
                  transition={{ duration: 0.2 }}
                >
                  <OverlayPill state={overlay} />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </div>
  );
}

/** Top of the page: promise, calls to action and live demo. */
export function HeroSection() {
  return (
    <section className="relative overflow-hidden pt-32 pb-16 sm:pt-40 sm:pb-20">
      <AmbientGlow className="-top-72 left-1/2 h-[46rem] w-[68rem] -translate-x-1/2" />
      <AmbientGlow
        className="top-16 right-[-12rem] h-[28rem] w-[28rem]"
        color="radial-gradient(closest-side, rgba(124,58,237,0.07), transparent)"
      />
      <AmbientGlow
        className="top-52 left-[-10rem] h-[24rem] w-[24rem]"
        color="radial-gradient(closest-side, rgba(8,145,178,0.06), transparent)"
      />

      <div className="relative mx-auto max-w-6xl px-6">
        <div className="grid items-center gap-14 lg:grid-cols-[1.02fr_0.98fr] lg:gap-12">
          <motion.div
            initial="hidden"
            animate="visible"
            variants={stagger}
            className="min-w-0"
          >
            <motion.div variants={fadeUp} transition={heroTransition}>
              <a
                href="#voice"
                className={`mb-7 inline-flex items-center gap-2.5 rounded-full border border-line bg-white py-1 pl-1 pr-3.5 text-xs text-zinc-600 shadow-[0_1px_2px_rgba(17,17,19,0.05)] transition-colors hover:border-line-strong hover:text-ink ${FOCUS_RING}`}
              >
                <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-[0.08em] text-accent">
                  <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
                  New
                </span>
                Ground Control Voice now answers out loud
                <ArrowRight className="h-3 w-3 text-zinc-400" aria-hidden="true" />
              </a>
            </motion.div>

            <motion.h1
              variants={fadeUp}
              transition={heroTransition}
              className="font-display text-[2.6rem] font-semibold leading-[1.0] tracking-[-0.045em] text-ink sm:text-[3.1rem] md:text-[3.25rem] xl:text-[3.55rem]"
            >
              Speak it. Type it.
              <span className="text-gradient-brand block">Ask it, and hear the answer.</span>
            </motion.h1>

            <motion.p
              variants={fadeUp}
              transition={heroTransition}
              className="mt-6 max-w-[34rem] text-[17px] leading-[1.65] text-zinc-600"
            >
              Ground Control turns your voice into text in any app on your Mac, and talks back when you
              have a question. All of it runs on your own computer.
            </motion.p>

            <motion.div
              variants={fadeUp}
              transition={heroTransition}
              className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center"
            >
              <a
                href={LINKS.releases}
                target="_blank"
                rel="noreferrer"
                className={`inline-flex h-12 items-center justify-center gap-2 whitespace-nowrap rounded-full bg-ink px-5 text-[13px] font-medium text-white shadow-[0_6px_16px_-6px_rgba(17,17,19,0.45)] transition-all hover:bg-[#26262b] active:scale-[0.98] sm:px-6 sm:text-sm ${FOCUS_RING}`}
              >
                <Download className="h-4 w-4" aria-hidden="true" /> Download for Mac
              </a>
              <a
                href="#how-it-works"
                className={`inline-flex h-12 items-center justify-center gap-2 whitespace-nowrap rounded-full border border-line bg-white px-5 text-[13px] font-medium text-ink shadow-[0_1px_2px_rgba(17,17,19,0.04)] transition-colors hover:border-line-strong hover:bg-zinc-50 sm:px-6 sm:text-sm ${FOCUS_RING}`}
              >
                See how it works <ArrowDown className="h-4 w-4 text-zinc-400" aria-hidden="true" />
              </a>
            </motion.div>

            <motion.p
              variants={fadeUp}
              transition={heroTransition}
              className="mt-3 text-[12px] text-zinc-500"
            >
              Free download for Apple silicon. Windows version coming soon.
            </motion.p>

            <motion.ul
              variants={fadeUp}
              transition={heroTransition}
              className="mt-8 flex flex-wrap gap-x-5 gap-y-2 text-[13px] text-zinc-500"
            >
              {TRUST.map((item) => (
                <li key={item} className="flex items-center gap-1.5">
                  <Check className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  {item}
                </li>
              ))}
            </motion.ul>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.9, delay: 0.25, ease: EASE_OUT }}
            className="min-w-0"
          >
            <HeroDemo />
          </motion.div>
        </div>

        <motion.dl
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.55, ease: EASE_OUT }}
          className="mt-20 grid grid-cols-2 border-t border-line md:grid-cols-4"
        >
          {SPECS.map((spec, i) => (
            <div key={spec.label} className={SPEC_CELL_CLASS[i]}>
              <dt className="sr-only">{spec.label}</dt>
              <dd>
                <span className="block font-display text-4xl font-semibold leading-none tracking-[-0.045em] text-ink sm:text-[2.6rem]">
                  {spec.value}
                </span>
                <span className="mt-2.5 block font-mono text-[11px] uppercase tracking-[0.14em] text-zinc-500">
                  {spec.label}
                </span>
              </dd>
            </div>
          ))}
        </motion.dl>
      </div>
    </section>
  );
}
