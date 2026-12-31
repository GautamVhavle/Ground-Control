/**
 * Hero: a focused product promise above a live reconstruction of the native
 * Ground Control workspace. The window borrows its material system, voice
 * meter, navigation, and dashboard surfaces from the desktop app.
 */
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  AudioLines,
  BrainCircuit,
  Copy,
  Download,
  History,
  Layers,
  LayoutDashboard,
  MessageSquareText,
  Mic,
  Pause,
  Play,
  Settings,
  Sparkles,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { MouseEvent as ReactMouseEvent } from "react";

import { LINKS, assetUrl, sitePath } from "../../lib/constants";
import { fadeUp, heroTransition, stagger } from "../../lib/animations";
import { TypingBox } from "../demo/TypingBox";
import { VoiceBars } from "../demo/VoiceBars";
import type { VoiceBarsMode } from "../demo/VoiceBars";
import { useStoryboard, type StoryStep } from "../demo/useStoryboard";

type Act = "speak" | "rewrite" | "ask";

interface HeroBeat extends StoryStep {
  act: Act;
  beat: string;
}

const BEATS: readonly HeroBeat[] = [
  { act: "speak", beat: "press", duration: 1000 },
  { act: "speak", beat: "listen", duration: 2200 },
  { act: "speak", beat: "type", duration: 3500 },
  { act: "rewrite", beat: "raw", duration: 1900 },
  { act: "rewrite", beat: "polish", duration: 1500 },
  { act: "rewrite", beat: "done", duration: 3100 },
  { act: "ask", beat: "attach", duration: 1300 },
  { act: "ask", beat: "listen", duration: 1900 },
  { act: "ask", beat: "think", duration: 1300 },
  { act: "ask", beat: "speak", duration: 4400 },
];

const ACTS: readonly { id: Act; label: string; hint: string; icon: LucideIcon }[] = [
  { id: "speak", label: "Speak", hint: "Your words, typed for you", icon: Mic },
  { id: "rewrite", label: "Polish", hint: "Rough speech, polished text", icon: Sparkles },
  { id: "ask", label: "Ask & hear", hint: "Answers spoken back", icon: AudioLines },
];

const DICTATED = "Thanks Anna, I’ll send the updated test plan by Thursday.";
const RAW = "so um can we move the thing to friday";
const POLISHED = "Could we move the design review to Friday?";
const QUESTION = "Why does this build keep failing?";
const ANSWER =
  "The service timed out reaching the database. Check the connection string in your config, then retry.";

const TRUST = ["Apple silicon native", "Works offline", "No account", "MIT open source"];

const SPECS = [
  { value: "3×", label: "faster than typing" },
  { value: "0", label: "bytes of speech uploaded" },
  { value: "41", label: "local Kokoro voices" },
  { value: "MIT", label: "free & open source" },
] as const;

const NAV_ITEMS: readonly { label: string; icon: LucideIcon; act?: Act }[] = [
  { label: "Dashboard", icon: LayoutDashboard, act: "speak" },
  { label: "Ask AI", icon: Sparkles },
  { label: "Voice Agent", icon: AudioLines, act: "ask" },
  { label: "Models", icon: Mic },
  { label: "Transformations", icon: Layers, act: "rewrite" },
  { label: "History", icon: History },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-paper";

function firstBeatOf(act: Act): number {
  return BEATS.findIndex((beat) => beat.act === act);
}

function openBrowserDemo(event: ReactMouseEvent<HTMLAnchorElement>): void {
  const width = 1180;
  const height = 820;
  const left = Math.max(0, window.screenX + (window.outerWidth - width) / 2);
  const top = Math.max(0, window.screenY + (window.outerHeight - height) / 2);
  const popup = window.open(
    sitePath("demo"),
    "ground-control-browser-demo",
    `popup=yes,width=${width},height=${height},left=${Math.round(left)},top=${Math.round(top)},resizable=yes,scrollbars=yes`,
  );
  if (popup) {
    event.preventDefault();
    popup.focus();
  }
}

function voiceStateFor(beat: string): { mode: VoiceBarsMode; level: number; label: string } {
  if (beat === "listen") return { mode: "recording", level: 0.76, label: "Listening" };
  if (beat === "type" || beat === "done") return { mode: "done", level: 0.42, label: "Done" };
  if (beat === "polish") return { mode: "processing", level: 0, label: "Polishing" };
  if (beat === "think") return { mode: "thinking", level: 0, label: "Thinking" };
  if (beat === "speak") return { mode: "speaking", level: 0.7, label: "Speaking" };
  return { mode: "idle", level: 0, label: "Ready" };
}

function AppTrafficLights() {
  return (
    <span className="flex items-center gap-[7px]" aria-hidden="true">
      <span className="h-[9px] w-[9px] rounded-full bg-[#ff5f57] shadow-[inset_0_0_0_0.5px_rgba(0,0,0,0.22)]" />
      <span className="h-[9px] w-[9px] rounded-full bg-[#febc2e] shadow-[inset_0_0_0_0.5px_rgba(0,0,0,0.22)]" />
      <span className="h-[9px] w-[9px] rounded-full bg-[#28c840] shadow-[inset_0_0_0_0.5px_rgba(0,0,0,0.22)]" />
    </span>
  );
}

function AppSidebar({ act }: { act: Act }) {
  return (
    <aside className="hidden h-full w-[178px] shrink-0 flex-col border-r border-white/[0.055] bg-white/[0.012] md:flex">
      <div className="flex h-[76px] items-center px-4 pt-3">
        <AppTrafficLights />
      </div>
      <div className="flex items-center gap-2.5 px-4 pb-5">
        <img src={assetUrl("logo.png")} alt="" className="h-6 w-6 rounded-[7px] object-contain" />
        <span className="text-[12px] font-semibold tracking-[-0.015em] text-[#f5f5f7]">
          Ground Control
        </span>
      </div>

      <nav aria-label="Ground Control demo navigation" className="flex-1 space-y-0.5 px-2.5">
        {NAV_ITEMS.map((item) => {
          const active = item.act === act;
          return (
            <div
              key={item.label}
              className={`flex h-9 items-center gap-2.5 rounded-[9px] px-2.5 text-[11.5px] font-medium transition-colors ${
                active
                  ? "bg-white/[0.065] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]"
                  : "text-[#8e8e93]"
              }`}
            >
              <item.icon
                className={`h-[15px] w-[15px] ${active ? "text-[#409cff]" : ""}`}
                aria-hidden="true"
              />
              {item.label}
            </div>
          );
        })}
      </nav>

      <div className="mb-3 space-y-0.5 border-t border-white/[0.055] px-2.5 pt-2.5">
        <div className="flex h-8 items-center gap-2.5 px-2.5 text-[11.5px] text-[#8e8e93]">
          <Settings className="h-[14px] w-[14px]" aria-hidden="true" /> Settings
        </div>
        <div className="flex h-8 items-center gap-2.5 px-2.5 text-[11.5px] text-[#8e8e93]">
          <BrainCircuit className="h-[14px] w-[14px]" aria-hidden="true" /> AI Providers
        </div>
      </div>
    </aside>
  );
}

interface SceneProps {
  beat: string;
}

function SpeakScene({ beat }: SceneProps) {
  const voice = voiceStateFor(beat);
  const title =
    beat === "listen" ? "Listening" : beat === "type" ? "Transcript ready" : "Ready to dictate";

  return (
    <div className="grid gap-3 p-3 sm:p-5">
      <section className="overflow-hidden rounded-[20px] border border-white/[0.075] bg-white/[0.042] shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]">
        <div className="flex items-center gap-4 px-5 py-5 sm:px-6">
          <div
            className={`grid h-11 w-14 shrink-0 place-items-center rounded-[14px] border transition-colors ${
              beat === "listen"
                ? "border-[#0a84ff]/60 bg-[#0a84ff]/[0.16] shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]"
                : "border-white/[0.08] bg-black/25 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
            }`}
          >
            <VoiceBars mode={voice.mode} level={voice.level} size={34} />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-[18px] font-semibold tracking-[-0.025em] text-white">{title}</h3>
            <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[12px] text-[#8e8e93]">
              {beat === "listen" ? (
                "Release Option when you finish"
              ) : beat === "type" ? (
                "Pasted into your app · clipboard restored"
              ) : (
                <>
                  Hold
                  <kbd className="rounded-md border border-white/10 bg-white/[0.045] px-1.5 py-0.5 font-sans text-[10px] font-medium text-zinc-200">
                    Option
                  </kbd>
                  to speak
                </>
              )}
            </p>
          </div>
          <span className="hidden rounded-full border border-[#0a84ff]/25 bg-[#0a84ff]/[0.08] px-3 py-1.5 text-[10px] font-medium text-[#64b5ff] sm:inline-flex">
            Default polish
          </span>
        </div>
        <div className="border-t border-white/[0.055] px-5 pb-5 pt-4 sm:px-6">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="font-mono text-[9px] font-medium uppercase tracking-[0.16em] text-zinc-500">
              Latest transcript
            </span>
            {beat === "type" && (
              <span className="flex items-center gap-1.5 text-[10px] text-zinc-500">
                <Copy className="h-3 w-3" aria-hidden="true" /> Copy
              </span>
            )}
          </div>
          <div className="flex min-h-[108px] items-start text-[15px] leading-7 tracking-[-0.005em] text-zinc-100 sm:min-h-[94px] sm:text-[16px]">
            {beat === "type" ? (
              <TypingBox text={DICTATED} active speed={28} caret={false} />
            ) : beat === "listen" ? (
              <div className="flex flex-wrap items-center gap-1.5 text-zinc-500">
                <span>Capturing your voice</span>
                <motion.span
                  animate={{ opacity: [0.25, 1, 0.25] }}
                  transition={{ duration: 1.2, repeat: Infinity }}
                >
                  ···
                </motion.span>
              </div>
            ) : (
              <p className="max-w-md text-sm text-zinc-500">
                Your last transcript will appear here, ready to copy.
              </p>
            )}
          </div>
        </div>
      </section>

      <div className="grid grid-cols-3 gap-2.5">
        {[
          ["Speech", "Phonon 2.5", "Ready"],
          ["Polish", "Default", beat === "type" ? "Applied" : "Ready"],
          ["Storage", "History", "On this Mac"],
        ].map(([label, value, status], index) => (
          <div
            key={label}
            className="rounded-[15px] border border-white/[0.065] bg-white/[0.026] px-3.5 py-3 sm:px-4"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[8px] uppercase tracking-[0.14em] text-zinc-500">
                {label}
              </span>
              <span
                className={`h-1.5 w-1.5 rounded-full ${index === 1 && beat === "type" ? "bg-[#30d158]" : "bg-[#409cff]"}`}
              />
            </div>
            <p className="mt-2 truncate text-[11px] font-medium text-zinc-200 sm:text-xs">
              {value}
            </p>
            <p className="mt-0.5 hidden text-[9px] text-zinc-500 sm:block">{status}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function RewriteScene({ beat }: SceneProps) {
  const polished = beat === "done";
  const voice = voiceStateFor(beat);

  return (
    <div className="p-3 sm:p-5">
      <section className="overflow-hidden rounded-[20px] border border-white/[0.075] bg-white/[0.042] shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]">
        <div className="flex items-center gap-4 border-b border-white/[0.055] px-5 py-4 sm:px-6">
          <div className="grid h-10 w-12 place-items-center rounded-[13px] border border-white/[0.08] bg-black/25">
            <VoiceBars mode={voice.mode} level={voice.level} size={30} />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-[16px] font-semibold tracking-[-0.02em] text-white">
              {polished
                ? "Professional reply ready"
                : beat === "polish"
                  ? "Polishing your meaning"
                  : "Choose a transformation"}
            </h3>
            <p className="mt-0.5 text-[11px] text-zinc-500">
              {beat === "polish"
                ? "Model-backed cleanup · local inference"
                : "Your selected tone runs locally on this Mac"}
            </p>
          </div>
          <span className="rounded-full border border-[#0a84ff]/25 bg-[#0a84ff]/[0.09] px-3 py-1.5 text-[10px] font-medium text-[#64b5ff]">
            Professional
          </span>
        </div>

        <div className="grid gap-0 md:grid-cols-[1fr_auto_1fr]">
          <div className="p-5 sm:p-6">
            <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-zinc-500">
              You said
            </span>
            <p className="mt-3 text-[15px] leading-7 text-zinc-400">“{RAW}”</p>
          </div>
          <div className="hidden items-center justify-center border-x border-white/[0.05] px-3 md:flex">
            <ArrowRight className="h-4 w-4 text-[#409cff]/65" aria-hidden="true" />
          </div>
          <div className="border-t border-white/[0.055] bg-[#0a84ff]/[0.035] p-5 sm:p-6 md:border-t-0">
            <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-[#64b5ff]">
              Ground Control wrote
            </span>
            <p className="mt-3 min-h-[56px] text-[15px] leading-7 text-white">
              {polished ? (
                <TypingBox text={POLISHED} active speed={25} caret={false} />
              ) : beat === "polish" ? (
                <span className="text-zinc-500">Thinking in your selected tone…</span>
              ) : (
                <span className="text-zinc-600">Ready when you release Option.</span>
              )}
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}

function AskScene({ beat }: SceneProps) {
  const voice = voiceStateFor(beat);
  const answerActive = beat === "speak";

  return (
    <div className="grid gap-3 p-3 sm:p-5 lg:grid-cols-[1fr_170px]">
      <section className="flex min-h-[318px] flex-col overflow-hidden rounded-[20px] border border-white/[0.075] bg-white/[0.042] shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]">
        <div className="flex items-center gap-3 border-b border-white/[0.055] px-4 py-4 sm:px-5">
          <div className="grid h-9 w-11 place-items-center rounded-xl border border-white/[0.08] bg-black/25">
            <VoiceBars mode={voice.mode} level={voice.level} size={27} />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold tracking-[-0.015em] text-white">Voice Agent</p>
            <p className="text-[10px] text-zinc-500">Local conversation · Option + Space</p>
          </div>
          <span className="flex items-center gap-1.5 rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5 text-[9px] text-zinc-400">
            <MessageSquareText className="h-3 w-3 text-[#409cff]" aria-hidden="true" />
            build-error.png
          </span>
        </div>

        <div className="flex flex-1 flex-col gap-3 px-4 py-4 sm:px-5">
          <div className="ml-auto max-w-[85%] rounded-[17px] rounded-br-[5px] bg-[#0a84ff] px-3.5 py-2.5 text-[12px] leading-5 text-white shadow-[0_8px_20px_-12px_rgba(10,132,255,0.8)]">
            {QUESTION}
          </div>
          <AnimatePresence mode="wait">
            {beat !== "attach" && (
              <motion.div
                key={beat === "speak" ? "answer" : "status"}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                className="max-w-[90%] rounded-[17px] rounded-bl-[5px] border border-white/[0.07] bg-white/[0.045] px-3.5 py-2.5 text-[12px] leading-5 text-zinc-200"
              >
                {answerActive ? (
                  <TypingBox text={ANSWER} active speed={31} caret={false} />
                ) : beat === "think" ? (
                  <span className="text-zinc-500">
                    Reading the screenshot · finding the failure…
                  </span>
                ) : (
                  <span className="text-zinc-500">Listening for your question…</span>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <div className="mx-4 mb-4 flex items-center gap-2 rounded-[14px] border border-white/[0.075] bg-black/20 px-3 py-2.5 sm:mx-5 sm:mb-5">
          <span className="flex-1 text-[11px] text-zinc-500">Ask a follow-up or interrupt…</span>
          <span className="grid h-7 w-7 place-items-center rounded-[9px] bg-[#0a84ff]/15 text-[#64b5ff]">
            <AudioLines className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
        </div>
      </section>

      <aside className="hidden space-y-2.5 lg:block">
        <div className="rounded-[17px] border border-white/[0.07] bg-white/[0.032] p-3.5">
          <span className="font-mono text-[8px] uppercase tracking-[0.15em] text-zinc-500">
            Voice
          </span>
          <div className="mt-3 flex items-center gap-2.5">
            <span className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-[#ffbf69] to-[#ff6b6b] text-[11px] font-semibold text-white">
              H
            </span>
            <div>
              <p className="text-[11px] font-medium text-zinc-200">Heart</p>
              <p className="text-[9px] text-zinc-500">Warm · local</p>
            </div>
          </div>
        </div>
        <div className="rounded-[17px] border border-white/[0.07] bg-white/[0.032] p-3.5">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[8px] uppercase tracking-[0.15em] text-zinc-500">
              Memory
            </span>
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          </div>
          <p className="mt-2.5 text-[11px] font-medium text-zinc-200">Thread remembered</p>
          <p className="mt-1 text-[9px] leading-4 text-zinc-500">
            Last 5 turns · clears after 30 minutes
          </p>
        </div>
        <div className="rounded-[17px] border border-[#0a84ff]/20 bg-[#0a84ff]/[0.07] p-3.5">
          <p className="text-[11px] font-medium text-[#8ac6ff]">Speech stays local</p>
          <p className="mt-1 text-[9px] leading-4 text-zinc-500">
            Kokoro voices are generated on this Mac.
          </p>
        </div>
      </aside>
    </div>
  );
}

function DesktopWindow({ current }: { current: HeroBeat }) {
  const voice = voiceStateFor(current.beat);
  const title =
    current.act === "speak"
      ? "Dashboard"
      : current.act === "rewrite"
        ? "Transformations"
        : "Voice Agent";
  const description =
    current.act === "speak"
      ? "Ground Control dashboard with the five-bar voice meter and a live dictation transcript."
      : current.act === "rewrite"
        ? "Ground Control Transformations workspace polishing rough speech into a professional reply."
        : "Ground Control Voice Agent workspace showing a spoken question, answer, and local voice controls.";

  return (
    <div className="relative" role="img" aria-label={description}>
      <div className="overflow-hidden rounded-[1.75rem] border border-white/[0.09] bg-[#0e0f13] p-1.5 shadow-[0_48px_100px_-42px_rgba(15,23,42,0.72),0_22px_45px_-28px_rgba(10,132,255,0.38),inset_0_1px_0_rgba(255,255,255,0.06)] sm:rounded-[2rem] sm:p-2">
        <div className="relative min-h-[420px] overflow-hidden rounded-[1.35rem] border border-white/[0.05] bg-[#101217] sm:min-h-[440px] sm:rounded-[1.55rem]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 opacity-60"
            style={{
              background:
                "radial-gradient(ellipse 55% 50% at 62% 10%, rgba(10,132,255,0.11), transparent 70%), radial-gradient(ellipse 40% 35% at 25% 100%, rgba(52,199,89,0.045), transparent 75%)",
            }}
          />
          <div className="relative grid min-h-[420px] sm:min-h-[440px] md:grid-cols-[178px_minmax(0,1fr)]">
            <AppSidebar act={current.act} />

            <div className="flex min-w-0 flex-col">
              <div className="flex h-[58px] items-center justify-between gap-3 px-4 sm:h-[68px] sm:px-6">
                <div className="flex items-center gap-3">
                  <span className="md:hidden">
                    <AppTrafficLights />
                  </span>
                  <div>
                    <h3 className="text-[15px] font-semibold tracking-[-0.02em] text-[#f5f5f7] sm:text-[17px]">
                      {title}
                    </h3>
                    <p className="hidden text-[10px] text-zinc-500 sm:block">
                      {current.act === "speak"
                        ? "Speak naturally. Your words land where you work."
                        : current.act === "rewrite"
                          ? "Shape rough speech without losing your meaning."
                          : "Ask out loud, keep the thread, hear the answer."}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="hidden items-center gap-1.5 rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5 text-[9px] font-medium text-zinc-400 sm:inline-flex">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,199,89,0.65)]" />
                    Local engine ready
                  </span>
                  <span className="rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5 font-mono text-[8px] text-zinc-500">
                    v1.7
                  </span>
                </div>
              </div>

              <div className="min-w-0 flex-1 pb-9">
                <AnimatePresence mode="wait">
                  <motion.div
                    key={current.act}
                    initial={{ opacity: 0, y: 8, filter: "blur(4px)" }}
                    animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                    exit={{ opacity: 0, y: -6, filter: "blur(3px)" }}
                    transition={{ type: "spring", bounce: 0, duration: 0.42 }}
                  >
                    {current.act === "speak" && <SpeakScene beat={current.beat} />}
                    {current.act === "rewrite" && <RewriteScene beat={current.beat} />}
                    {current.act === "ask" && <AskScene beat={current.beat} />}
                  </motion.div>
                </AnimatePresence>
              </div>
            </div>
          </div>
        </div>
      </div>

      <motion.div
        layout
        className="pointer-events-none absolute bottom-[-18px] left-1/2 flex -translate-x-1/2 items-center gap-2.5 rounded-[16px] border border-white/[0.1] bg-[#14161b]/95 px-3 py-2.5 text-zinc-300 shadow-[0_18px_40px_-18px_rgba(0,0,0,0.75),inset_0_1px_0_rgba(255,255,255,0.07)] backdrop-blur-xl"
      >
        <VoiceBars mode={voice.mode} level={voice.level} size={30} />
        <span className="h-4 w-px bg-white/10" aria-hidden="true" />
        <span className="font-mono text-[8px] font-medium uppercase tracking-[0.14em] text-zinc-400">
          {voice.label}
        </span>
      </motion.div>
    </div>
  );
}

function HeroDemo() {
  const { ref: sceneRef, ...story } = useStoryboard<HTMLDivElement>(BEATS, {
    amount: 0.24,
    pauseOnInteraction: false,
  });
  const current = BEATS[story.index] ?? BEATS[0];

  return (
    <div ref={sceneRef} className="relative w-full" {...story.handlers}>
      <div className="mb-5 flex items-center justify-center gap-2 sm:mb-6">
        <div
          role="tablist"
          aria-label="Demo chapters"
          className="flex min-w-0 items-center gap-1 rounded-full border border-ink/[0.07] bg-white/78 p-1 shadow-[0_12px_34px_-24px_rgba(15,23,42,0.5),inset_0_1px_0_rgba(255,255,255,0.9)] backdrop-blur-xl"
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
                className={`relative inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-[11px] font-semibold transition-colors sm:px-4 sm:text-xs ${FOCUS_RING} ${
                  active ? "text-white" : "text-zinc-500 hover:text-ink"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="hero-act"
                    className="absolute inset-0 rounded-full bg-ink shadow-[0_5px_12px_-7px_rgba(15,23,42,0.8)]"
                    transition={{ type: "spring", bounce: 0, duration: 0.36 }}
                  />
                )}
                <act.icon className="relative h-3.5 w-3.5" aria-hidden="true" />
                <span className="relative">{act.label}</span>
              </button>
            );
          })}
        </div>
        <button
          type="button"
          onClick={story.togglePlay}
          aria-label={story.playing ? "Pause demo" : "Play demo"}
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-ink/[0.07] bg-white/78 text-zinc-500 shadow-[0_12px_34px_-24px_rgba(15,23,42,0.5),inset_0_1px_0_rgba(255,255,255,0.9)] backdrop-blur-xl transition-colors hover:text-ink ${FOCUS_RING}`}
        >
          {story.playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
        </button>
      </div>
      <DesktopWindow current={current} />
    </div>
  );
}

/** Top of the page: one clear promise and a faithful native product demo. */
export function HeroSection() {
  return (
    <section className="hero-room relative overflow-hidden px-5 pb-20 pt-28 sm:px-7 sm:pb-24 sm:pt-36">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-20 h-[30rem] w-[30rem] -translate-x-1/2 rounded-full border border-accent/10 sm:h-[40rem] sm:w-[40rem]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-28 h-[22rem] w-[22rem] -translate-x-1/2 rounded-full border border-accent/[0.07] sm:h-[30rem] sm:w-[30rem]"
      />

      <div className="relative mx-auto max-w-7xl">
        <motion.div
          initial="hidden"
          animate="visible"
          variants={stagger}
          className="mx-auto flex max-w-5xl flex-col items-center text-center"
        >
          <motion.div variants={fadeUp} transition={heroTransition}>
            <a
              href={sitePath("changelog")}
              className={`group relative inline-flex items-center gap-2.5 rounded-full bg-white/82 px-4 py-2 text-[11px] font-medium text-zinc-600 shadow-[0_8px_30px_-20px_rgba(21,94,239,0.65)] backdrop-blur-md transition-colors hover:bg-white hover:text-ink sm:text-xs ${FOCUS_RING}`}
            >
              <span
                aria-hidden="true"
                className="hero-ring pointer-events-none absolute inset-0 rounded-full"
              />
              <span className="inline-flex items-center gap-1.5 rounded-full bg-accent px-2 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.1em] text-white">
                New in 1.7
              </span>
              More local models, original logos, compatible imports
              <ArrowRight
                className="h-3.5 w-3.5 text-accent transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </a>
          </motion.div>

          <motion.p
            variants={fadeUp}
            transition={heroTransition}
            className="mt-8 flex items-center gap-2.5 font-mono text-[10px] font-medium uppercase tracking-[0.2em] text-zinc-500"
          >
            <span className="signal-bars text-accent" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
              <span />
            </span>
            Local-first voice for Mac
          </motion.p>

          <motion.h1
            variants={fadeUp}
            transition={heroTransition}
            className="mt-4 font-display text-[clamp(4.3rem,12vw,9.2rem)] font-semibold leading-[0.79] tracking-[-0.07em] text-ink"
          >
            <span className="block">Say it.</span>
            <span className="mt-4 block sm:mt-6">
              It&rsquo;s <span className="text-accent">written.</span>
            </span>
          </motion.h1>

          <motion.p
            variants={fadeUp}
            transition={heroTransition}
            className="mt-8 max-w-2xl text-balance text-[17px] leading-7 text-zinc-600 sm:text-xl sm:leading-8"
          >
            Clean, corrected words land in any Mac app. Ask a question and Ground Control answers
            out loud. Your microphone, your models, your words.
          </motion.p>

          <motion.div
            variants={fadeUp}
            transition={heroTransition}
            className="mt-9 flex w-full flex-col items-stretch justify-center gap-3 sm:w-auto sm:flex-row sm:items-center"
          >
            <a
              href={LINKS.releases}
              target="_blank"
              rel="noreferrer"
              className={`group inline-flex h-13 items-center justify-center gap-2 whitespace-nowrap rounded-full bg-ink px-7 text-sm font-semibold text-white shadow-[0_18px_38px_-18px_rgba(16,20,27,0.9)] transition-all hover:-translate-y-0.5 hover:bg-accent active:translate-y-0 ${FOCUS_RING}`}
            >
              <Download className="h-4 w-4" aria-hidden="true" /> Download for Mac
              <ArrowRight
                className="h-4 w-4 transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </a>
            <a
              href={sitePath("demo")}
              target="_blank"
              rel="noopener"
              onClick={openBrowserDemo}
              className={`group inline-flex h-13 items-center justify-center gap-2 rounded-full border border-accent/20 bg-white/82 px-7 text-sm font-semibold text-ink shadow-[0_14px_34px_-24px_rgba(21,94,239,0.65)] backdrop-blur-md transition-all hover:-translate-y-0.5 hover:border-accent/40 hover:bg-white ${FOCUS_RING}`}
            >
              <Sparkles className="h-4 w-4 text-accent" aria-hidden="true" />
              Try now in browser
            </a>
          </motion.div>

          <motion.p
            variants={fadeUp}
            transition={heroTransition}
            className="mt-5 text-xs text-zinc-500"
          >
            macOS 12+ on Apple silicon &nbsp;·&nbsp; Free &amp; MIT licensed &nbsp;·&nbsp; No
            account
          </motion.p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 30, scale: 0.985 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ type: "spring", bounce: 0, duration: 0.85, delay: 0.2 }}
          className="relative mx-auto mt-16 max-w-6xl sm:mt-20"
        >
          <div
            aria-hidden="true"
            className="absolute -inset-x-10 -bottom-12 top-20 rounded-[4rem] bg-[#0a84ff]/10 blur-[78px] sm:-inset-x-20"
          />
          <HeroDemo />
        </motion.div>

        <motion.dl
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.75, delay: 0.55, ease: [0.16, 1, 0.3, 1] }}
          className="mx-auto mt-14 grid max-w-5xl grid-cols-2 overflow-hidden rounded-[1.75rem] border border-ink/[0.07] bg-white/68 shadow-[0_24px_70px_-48px_rgba(16,20,27,0.42)] backdrop-blur-md sm:grid-cols-4"
        >
          {SPECS.map((spec, i) => (
            <div
              key={spec.label}
              className={`px-5 py-5 text-center sm:px-7 sm:py-6 ${i > 0 ? "border-l border-line/75" : ""} ${i > 1 ? "border-t border-line/75 sm:border-t-0" : ""}`}
            >
              <dt className="sr-only">{spec.label}</dt>
              <dd>
                <span className="block font-display text-3xl font-semibold leading-none tracking-[-0.05em] text-ink sm:text-4xl">
                  {spec.value}
                </span>
                <span className="mt-2 block font-mono text-[9px] uppercase tracking-[0.14em] text-zinc-500 sm:text-[10px]">
                  {spec.label}
                </span>
              </dd>
            </div>
          ))}
        </motion.dl>

        <motion.ul
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.8, duration: 0.6 }}
          className="mx-auto mt-7 flex max-w-4xl flex-wrap justify-center gap-x-5 gap-y-2 text-[11px] font-medium text-zinc-500 sm:text-xs"
        >
          {TRUST.map((item) => (
            <li key={item} className="flex items-center gap-2">
              <span className="h-1 w-1 rounded-full bg-accent" aria-hidden="true" />
              {item}
            </li>
          ))}
        </motion.ul>
      </div>
    </section>
  );
}
