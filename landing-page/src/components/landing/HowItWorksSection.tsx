/**
 * HowItWorksSection: the whole product in three steps, readable by anyone.
 */
import { motion, useReducedMotion } from "framer-motion";
import { Check, Mic, MonitorSmartphone } from "lucide-react";

import { defaultTransition, fadeUp, stagger } from "../../lib/animations";
import { SectionHeader } from "../ui";
import { Keycap } from "../demo/Keycap";

const WAVE = [0.4, 0.75, 0.5, 1, 0.65, 0.85, 0.45, 0.7, 0.55, 0.9, 0.5];

function Wave() {
  const reduce = useReducedMotion() ?? false;
  return (
    <div className="flex h-12 items-center gap-1" aria-hidden="true">
      {WAVE.map((h, i) => (
        <motion.span
          key={i}
          className="w-1.5 origin-center rounded-full bg-accent/80"
          style={{ height: "100%", scaleY: h }}
          animate={reduce ? undefined : { scaleY: [h * 0.4, h, h * 0.55] }}
          transition={{ duration: 1.1, repeat: Infinity, repeatType: "mirror", delay: i * 0.08 }}
        />
      ))}
    </div>
  );
}

const STEPS = [
  {
    n: "1",
    title: "Hold Option",
    body: "Wherever your cursor is: an email, a chat, a document, a code editor.",
    visual: <Keycap keys={["Option"]} size="lg" pressed tone="light" />,
  },
  {
    n: "2",
    title: "Speak naturally",
    body: "No special commands. Pause, rephrase, change your mind. It keeps up.",
    visual: <Wave />,
  },
  {
    n: "3",
    title: "Let go. Done.",
    body: "Clean text appears right where you were typing. No copy, no paste.",
    visual: (
      <span className="flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-sm font-medium text-emerald-700">
        <Check className="h-4 w-4" aria-hidden="true" /> Text pasted
      </span>
    ),
  },
] as const;

/** Three step explainer with a short note about the tray app. */
export function HowItWorksSection() {
  return (
    <section id="how-it-works" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-6xl px-6">
        <SectionHeader
          index="01"
          label="How it works"
          meta="About 60 seconds"
          title="If you can talk, you already know how to use it."
          subtitle="One shortcut. No setup screens to learn. Your words go where your cursor is."
        />

        <motion.ol
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.25 }}
          variants={stagger}
          className="grid overflow-hidden rounded-2xl border border-line bg-card shadow-[0_1px_2px_rgba(17,17,19,0.04)] md:grid-cols-3"
        >
          {STEPS.map((step, i) => (
            <motion.li
              key={step.n}
              variants={fadeUp}
              transition={defaultTransition}
              className={`relative flex flex-col p-7 sm:p-8 ${
                i > 0 ? "border-t border-line md:border-l md:border-t-0" : ""
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] tracking-[0.16em] text-zinc-400">
                  0{step.n}
                </span>
                <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
              </div>
              <div className="mt-7 flex h-20 items-center">{step.visual}</div>
              <h3 className="mt-7 text-[17px] font-semibold tracking-[-0.02em] text-ink">
                {step.title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-zinc-600">{step.body}</p>
            </motion.li>
          ))}
        </motion.ol>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.5 }}
          className="mx-auto mt-8 flex max-w-3xl flex-col items-center justify-center gap-2 rounded-3xl border border-line bg-white px-6 py-3.5 text-center text-[13px] text-zinc-600 shadow-[0_1px_2px_rgba(17,17,19,0.03)] sm:flex-row sm:rounded-full"
        >
          <MonitorSmartphone className="h-4 w-4 text-zinc-400" aria-hidden="true" />
          Lives quietly in your system tray. Want answers instead of text?
          <span className="inline-flex items-center gap-1.5 font-medium text-ink">
            <Mic className="h-3.5 w-3.5 text-accent" aria-hidden="true" /> Switch to Voice mode
          </span>
        </motion.div>
      </div>
    </section>
  );
}
