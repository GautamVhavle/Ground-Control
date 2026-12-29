/**
 * LocalSection: shows, in plain language, what runs where.
 * A small privacy map (with a local or company AI switch), promises and a short "what's inside".
 */
import { AnimatePresence, LayoutGroup, motion, useReducedMotion } from "framer-motion";
import {
  AudioLines,
  BadgeCheck,
  Brain,
  Building2,
  EyeOff,
  History,
  Mic,
  UserX,
  Volume2,
  WifiOff,
} from "lucide-react";
import { useState } from "react";
import type { ComponentType } from "react";

import { fadeUp, stagger } from "../../lib/animations";
import { PRIVACY_PROMISE } from "../../lib/messaging";
import { CARD_CLASS, SectionHeader } from "../ui";

type AiPlacement = "local" | "company";

interface MapNode {
  id: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
}

const ON_PC: readonly MapNode[] = [
  { id: "mic", label: "Your voice", icon: Mic },
  { id: "speech", label: "Speech to text", icon: AudioLines },
  { id: "voice", label: "Spoken answers", icon: Volume2 },
  { id: "history", label: "History", icon: History },
];

const AI_NODE: MapNode = { id: "ai", label: "AI model (optional)", icon: Brain };

const PROMISES = [
  { icon: EyeOff, title: "No telemetry", body: "No analytics, no tracking, nothing phones home." },
  { icon: WifiOff, title: "Works offline", body: "Dictation works on a plane or in a secure lab." },
  { icon: UserX, title: "No account", body: "Install it and start talking. No sign-up." },
  { icon: BadgeCheck, title: "Signed updates", body: "Updates are verified before they install." },
] as const;

const INSIDE = [
  { job: "Hears you", tech: "Phonon 2.5 and Whisper" },
  { job: "Speaks", tech: "Kokoro-82M" },
  {
    job: "Thinks (optional)",
    tech: "Ollama, LM Studio, llama.cpp, Azure OpenAI or any OpenAI-compatible endpoint",
  },
  { job: "Runs as", tech: "A Tauri desktop app with an on-device Python engine" },
] as const;

function Node({ node, highlight = false }: { node: MapNode; highlight?: boolean }) {
  const Icon = node.icon;
  return (
    <div
      className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-sm ${
        highlight
          ? "border-violet-200 bg-violet-50 text-violet-900"
          : "border-line bg-white text-zinc-700 shadow-[0_1px_2px_rgba(17,17,19,0.03)]"
      }`}
    >
      <Icon className={`h-4 w-4 ${highlight ? "text-violet-600" : "text-emerald-600"}`} />
      {node.label}
    </div>
  );
}

function PrivacyMap() {
  const [placement, setPlacement] = useState<AiPlacement>("local");
  const reduced = useReducedMotion() ?? false;
  const transition = { duration: reduced ? 0 : 0.35, ease: "easeInOut" as const };

  return (
    <div className={`${CARD_CLASS} p-6 md:p-8`}>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-lg font-semibold tracking-[-0.02em] text-ink">What runs where</h3>
        <div
          role="radiogroup"
          aria-label="Where the AI model runs"
          className="flex rounded-full border border-line bg-zinc-100 p-1"
        >
          {(
            [
              ["local", "Local AI"],
              ["company", "Company endpoint"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={placement === value}
              onClick={() => setPlacement(value)}
              className={`min-h-11 rounded-full px-4 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                placement === value
                  ? "bg-white font-medium text-ink shadow-[0_1px_2px_rgba(17,17,19,0.08)]"
                  : "text-zinc-500 hover:text-ink"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <LayoutGroup>
        <div className="grid gap-4 md:grid-cols-[1fr_auto]">
          <motion.div
            layout
            transition={transition}
            className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4"
          >
            <p className="mb-3 font-mono text-[11px] font-medium uppercase tracking-[0.14em] text-emerald-700">
              Your Mac
            </p>
            <div className="grid grid-cols-2 gap-2">
              {ON_PC.map((n) => (
                <Node key={n.id} node={n} />
              ))}
              {placement === "local" && (
                <motion.div layoutId="ai-node" transition={transition} className="col-span-2">
                  <Node node={AI_NODE} highlight />
                </motion.div>
              )}
            </div>
          </motion.div>

          {placement === "company" && (
            <motion.div
              layout
              transition={transition}
              className="flex flex-col justify-center rounded-2xl border border-dashed border-violet-300 bg-violet-50/40 p-4 md:w-56"
            >
              <p className="mb-3 flex items-center gap-1.5 font-mono text-[11px] font-medium uppercase tracking-[0.14em] text-violet-700">
                <Building2 className="h-3.5 w-3.5" aria-hidden="true" /> Your company cloud
              </p>
              <motion.div layoutId="ai-node" transition={transition}>
                <Node node={AI_NODE} highlight />
              </motion.div>
            </motion.div>
          )}
        </div>
      </LayoutGroup>

      <AnimatePresence mode="wait" initial={false}>
        <motion.p
          key={placement}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: reduced ? 0 : 0.2 }}
          className="mt-5 text-sm leading-relaxed text-zinc-600"
          aria-live="polite"
        >
          {placement === "local"
            ? "Everything, including the AI, runs on your machine. Nothing leaves it."
            : "Only the text (and any screenshot you share) that you ask the AI to work on goes to the endpoint your company configured. Your audio and spoken answers stay on your Mac."}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}

/** Privacy and transparency section. */
export function LocalSection() {
  return (
    <section id="privacy" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-6xl px-6">
        <SectionHeader
          index="07"
          label="Private by design"
          meta="Local-first"
          title="Everything stays on your Mac."
          subtitle={PRIVACY_PROMISE}
        />

        <motion.div
          variants={stagger}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.15 }}
          className="grid gap-4 lg:grid-cols-12"
        >
          <motion.div variants={fadeUp} className="lg:col-span-7">
            <PrivacyMap />
          </motion.div>

          <div className="grid gap-4 sm:grid-cols-2 lg:col-span-5">
            {PROMISES.map(({ icon: Icon, title, body }) => (
              <motion.div key={title} variants={fadeUp} className={`${CARD_CLASS} p-5`}>
                <Icon className="mb-3 h-5 w-5 text-emerald-600" aria-hidden="true" />
                <h3 className="font-semibold tracking-[-0.02em] text-ink">{title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-zinc-600">{body}</p>
              </motion.div>
            ))}
          </div>

          <motion.div variants={fadeUp} className={`${CARD_CLASS} p-6 lg:col-span-12`}>
            <h3 className="mb-4 text-lg font-semibold tracking-[-0.02em] text-ink">What's inside</h3>
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {INSIDE.map((item) => (
                <div key={item.job}>
                  <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-zinc-400">
                    {item.job}
                  </dt>
                  <dd className="mt-1 text-sm text-zinc-700">{item.tech}</dd>
                </div>
              ))}
            </dl>
          </motion.div>
        </motion.div>
      </div>
    </section>
  );
}
