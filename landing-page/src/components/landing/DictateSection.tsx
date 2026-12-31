/**
 * DictateSection: bento grid of everything plain dictation does well.
 * Transcription comes first on the page, so this section carries the core story.
 */
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  Code2,
  Languages,
  Mail,
  MessageSquare,
  PenLine,
  Search,
  WifiOff,
  Wind,
} from "lucide-react";
import type { ReactNode } from "react";

import { fadeUp, stagger } from "../../lib/animations";
import { CARD_CLASS, SectionHeader } from "../ui";
import { AppWindow } from "../demo/AppWindow";
import { TypingBox } from "../demo/TypingBox";
import { useStoryboard } from "../demo/useStoryboard";

const APPS = [
  {
    icon: Mail,
    name: "Outlook",
    title: "Outlook: Re: Q3 launch plan",
    text: "Thanks Markus, the launch plan is attached. Can we review it on Thursday?",
    duration: 4200,
  },
  {
    icon: MessageSquare,
    name: "Teams",
    title: "Teams: Design sync",
    text: "Quick update: the meeting room is free from 2 pm, I have booked it for us.",
    duration: 4200,
  },
  {
    icon: Code2,
    name: "VS Code",
    title: "VS Code: api_client.py",
    text: "# Retry the API call three times before raising a timeout error",
    duration: 4200,
  },
] as const;

function Tile({
  className,
  icon,
  title,
  body,
  children,
}: {
  className: string;
  icon: ReactNode;
  title: string;
  body: string;
  children?: ReactNode;
}) {
  return (
    <motion.div
      variants={fadeUp}
      className={`${CARD_CLASS} flex flex-col overflow-hidden p-6 ${className}`}
    >
      {children && <div className="mb-5 flex-1">{children}</div>}
      <div className="mt-auto">
        <div className="flex items-start gap-2 text-ink">
          <span className="mt-0.5 flex shrink-0 items-center">{icon}</span>
          <h3 className="text-base font-semibold tracking-[-0.02em]">{title}</h3>
        </div>
        <p className="mt-1.5 text-sm leading-relaxed text-zinc-600">{body}</p>
      </div>
    </motion.div>
  );
}

function AnyAppDemo() {
  const { ref: sceneRef, ...board } = useStoryboard<HTMLDivElement>(APPS);
  const app = APPS[board.index];
  return (
    <div ref={sceneRef} {...board.handlers} className="flex h-full flex-col gap-4">
      <div
        role="tablist"
        aria-label="Example apps"
        className="flex flex-wrap gap-0.5 rounded-full border border-line bg-zinc-50 p-1"
      >
        {APPS.map((a, i) => {
          const Icon = a.icon;
          const active = i === board.index;
          return (
            <button
              key={a.name}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => board.jumpTo(i)}
              className={`relative inline-flex min-h-10 items-center gap-2 rounded-full px-3 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                active ? "text-ink" : "text-zinc-500 hover:text-ink"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="dictate-app"
                  className="absolute inset-0 rounded-full border border-line bg-white shadow-[0_1px_2px_rgba(17,17,19,0.06)]"
                  transition={{ type: "spring", stiffness: 400, damping: 35 }}
                />
              )}
              <Icon className="relative h-4 w-4" aria-hidden="true" />
              <span className="relative font-medium">{a.name}</span>
            </button>
          );
        })}
      </div>
      <AnimatePresence mode="wait">
        <motion.div
          key={app.name}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.25 }}
          className="flex-1"
        >
          <AppWindow title={app.title} className="h-full" bodyClassName="min-h-32 p-5">
            <TypingBox
              text={app.text}
              speed={app.name === "VS Code" ? 22 : 26}
              className={`text-sm leading-relaxed ${
                app.name === "VS Code" ? "font-mono text-[#00ff88]/85" : "text-white/80"
              }`}
            />
          </AppWindow>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

const TRANSLATE_STEPS = [
  {
    duration: 2400,
    lang: "You say (English)",
    text: "The deck is ready for review.",
    tone: "text-zinc-500",
  },
  {
    duration: 2800,
    lang: "It types (German)",
    text: "Die Präsentation ist bereit zur Durchsicht.",
    tone: "text-ink",
  },
] as const;

function TranslateFlip() {
  const { ref: sceneRef, ...board } = useStoryboard<HTMLDivElement>(TRANSLATE_STEPS);
  const step = TRANSLATE_STEPS[board.index];
  return (
    <div
      ref={sceneRef}
      className="flex h-full flex-col justify-center gap-1.5 [perspective:600px]"
    >
      <span
        className={`font-mono text-[11px] ${
          board.index === 1 ? "text-violet-600" : "text-zinc-400"
        }`}
      >
        {step.lang}
      </span>
      <AnimatePresence mode="wait">
        <motion.p
          key={step.text}
          initial={{ opacity: 0, rotateX: -70 }}
          animate={{ opacity: 1, rotateX: 0 }}
          exit={{ opacity: 0, rotateX: 70 }}
          transition={{ duration: 0.3 }}
          className={`text-sm font-medium ${step.tone}`}
        >
          {step.text}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}

function SelfCorrection() {
  const reduce = useReducedMotion() ?? false;
  return (
    <div className="space-y-2 text-sm">
      <p className="text-zinc-500">
        You say: <span className="italic">“Let's meet at 3, no, 4 pm.”</span>
      </p>
      <motion.p
        initial={reduce ? false : { opacity: 0, x: -8 }}
        whileInView={{ opacity: 1, x: 0 }}
        viewport={{ once: true, amount: 0.8 }}
        transition={{ duration: 0.35, delay: 0.4 }}
        className="text-zinc-700"
      >
        It types: <span className="font-medium text-emerald-700">Let's meet at 4 pm.</span>
      </motion.p>
    </div>
  );
}

function OfflineStatus() {
  return (
    <div className="flex h-full flex-col justify-center gap-2 text-xs">
      <div className="flex items-center justify-between rounded-lg border border-line bg-zinc-50 px-3 py-2">
        <span className="text-zinc-500">Network</span>
        <span className="inline-flex items-center gap-1.5 text-zinc-400">
          <WifiOff className="h-3.5 w-3.5" aria-hidden="true" /> Off
        </span>
      </div>
      <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2">
        <span className="text-zinc-600">Dictation</span>
        <span className="inline-flex items-center gap-1.5 font-medium text-emerald-700">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" aria-hidden="true" /> Working
        </span>
      </div>
    </div>
  );
}

const SOFT_BARS = [
  0.3, 0.5, 0.4, 0.7, 0.45, 0.6, 0.35, 0.55, 0.4, 0.65, 0.3, 0.5, 0.42, 0.58, 0.36,
];

function SoftWave() {
  const reduce = useReducedMotion() ?? false;
  return (
    <div className="flex h-full min-h-16 items-center gap-1" aria-hidden="true">
      {SOFT_BARS.map((h, i) => (
        <motion.span
          key={i}
          className="h-10 w-1.5 origin-center rounded-full bg-accent/50"
          initial={{ scaleY: h * 0.6 }}
          animate={reduce ? { scaleY: h * 0.6 } : { scaleY: [h * 0.45, h, h * 0.45] }}
          transition={
            reduce
              ? { duration: 0 }
              : { duration: 1.6, repeat: Infinity, delay: i * 0.08, ease: "easeInOut" }
          }
        />
      ))}
      <span className="ml-3 text-xs text-zinc-500">quiet voice, full text</span>
    </div>
  );
}

function HistoryList() {
  const rows = ["Q3 launch reply", "Design sync notes", "API retry comment"];
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 rounded-lg border border-line bg-zinc-50 px-3 py-2 text-xs text-zinc-500">
        <Search className="h-3.5 w-3.5" aria-hidden="true" /> launch
      </div>
      <ul className="space-y-1 text-xs">
        {rows.map((r, i) => (
          <li
            key={r}
            className={`rounded-md px-3 py-1.5 ${
              i === 0 ? "bg-accent-soft font-medium text-ink" : "text-zinc-500"
            }`}
          >
            {r}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Dictation bento: any app, offline, translation, self-corrections, whisper mode, history. */
export function DictateSection() {
  return (
    <section id="dictate" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-6xl px-6">
        <SectionHeader
          index="01"
          label="Dictate"
          meta="Core mode"
          title="Your voice, typed. In any app you already use."
          subtitle="Emails, chats, reports, tickets, code comments. If there is a text box, Ground Control can fill it."
        />
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.15 }}
          variants={stagger}
          className="grid auto-rows-[minmax(190px,auto)] gap-4 md:grid-cols-12"
        >
          <Tile
            className="md:col-span-6 md:row-span-2"
            icon={<MessageSquare className="h-4 w-4 text-accent" aria-hidden="true" />}
            title="Works wherever your cursor is"
            body="No plugins or copy and paste. Text lands in the app you are using, the same way typing would."
          >
            <AnyAppDemo />
          </Tile>
          <Tile
            className="md:col-span-3"
            icon={<WifiOff className="h-4 w-4 text-emerald-600" aria-hidden="true" />}
            title="Works offline"
            body="On a plane, at a client site or behind a strict firewall. Speech never leaves your Mac."
          >
            <OfflineStatus />
          </Tile>
          <Tile
            className="md:col-span-3"
            icon={<Languages className="h-4 w-4 text-violet-600" aria-hidden="true" />}
            title="Speak one language, type another"
            body="30+ languages. Needs an AI model; non-English speech uses Whisper."
          >
            <TranslateFlip />
          </Tile>
          <Tile
            className="md:col-span-6"
            icon={<PenLine className="h-4 w-4 text-amber-600" aria-hidden="true" />}
            title="Understands self-corrections"
            body="Change your mind mid-sentence. Model-backed Default polish keeps the final meaning, including temporal corrections like “Friday, sorry, Saturday.”"
          >
            <SelfCorrection />
          </Tile>
          <Tile
            className="md:col-span-5"
            icon={<Wind className="h-4 w-4 text-cyan-600" aria-hidden="true" />}
            title="Whisper mode"
            body="Open-plan office or a sleeping house? Speak softly and it still hears every word."
          >
            <SoftWave />
          </Tile>
          <Tile
            className="md:col-span-7"
            icon={<Search className="h-4 w-4 text-accent" aria-hidden="true" />}
            title="Searchable history"
            body="Find anything you said last week, with the model and timing for each entry. Stored only on this Mac."
          >
            <HistoryList />
          </Tile>
        </motion.div>
      </div>
    </section>
  );
}
