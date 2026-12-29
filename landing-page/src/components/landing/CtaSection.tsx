/**
 * CtaSection: closing call to action with the three-step setup, presented as a
 * dark ink panel for contrast against the light page.
 */
import { motion } from "framer-motion";
import { ArrowRight, Download, Keyboard, Mic, PackageCheck, Sparkles } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { defaultTransition, fadeUp, stagger } from "../../lib/animations";
import { LINKS } from "../../lib/constants";
import { GithubMark } from "../ui/GithubMark";

interface Step {
  icon: LucideIcon;
  title: string;
  body: string;
}

const STEPS: readonly Step[] = [
  {
    icon: PackageCheck,
    title: "Install",
    body: "Download the DMG, drag Ground Control into Applications, and open it. Models download locally on demand.",
  },
  {
    icon: Keyboard,
    title: "Hold Option",
    body: "Put your cursor anywhere you can type and hold the shortcut.",
  },
  {
    icon: Mic,
    title: "Speak",
    body: "Let go and your words appear, right where your cursor is.",
  },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0b0e]";

/** Closing call to action with the three-step setup. */
export function CtaSection() {
  return (
    <section id="get-started" className="relative overflow-hidden px-6 py-20 sm:py-24">
      <div className="relative mx-auto max-w-6xl">
        <div className="relative overflow-hidden rounded-[2rem] bg-[#0b0b0e] px-6 py-14 text-center text-white shadow-[0_40px_100px_-40px_rgba(17,17,24,0.55)] sm:px-12 sm:py-20">
          <div className="dark-grid pointer-events-none absolute inset-0" aria-hidden="true" />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-40 left-1/2 h-[28rem] w-[44rem] -translate-x-1/2 rounded-full bg-[#4f46e5]/25 blur-[120px]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-48 -right-24 h-[24rem] w-[28rem] rounded-full bg-[#0891b2]/20 blur-[110px]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-40 -left-20 h-[20rem] w-[24rem] rounded-full bg-[#7c3aed]/20 blur-[110px]"
          />

          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={{ once: true, margin: "-80px" }}
            variants={fadeUp}
            transition={defaultTransition}
            className="relative"
          >
            <div className="flex items-center justify-center gap-3">
              <span
                className="h-px w-8 bg-gradient-to-r from-transparent to-white/25"
                aria-hidden="true"
              />
              <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-white/55">
                Free &amp; open source · MIT License
              </span>
              <span
                className="h-px w-8 bg-gradient-to-l from-transparent to-white/25"
                aria-hidden="true"
              />
            </div>

            <h2 className="mx-auto mt-6 max-w-3xl font-display text-[2.5rem] font-semibold leading-[1.02] tracking-[-0.045em] text-white sm:text-6xl md:text-[4rem]">
              Up and running in{" "}
              <span className="text-gradient-light">60 seconds.</span>
            </h2>
            <p className="mx-auto mt-5 max-w-xl text-base leading-relaxed text-white/60 sm:text-lg">
              No account, no subscription, no cloud sign-up. Install it, pick your microphone and
              start talking.
            </p>
          </motion.div>

          <motion.ol
            initial="hidden"
            whileInView="visible"
            viewport={{ once: true, amount: 0.2 }}
            variants={stagger}
            className="relative mx-auto mb-8 mt-12 grid max-w-4xl overflow-hidden rounded-2xl border border-white/10 bg-white/[0.03] text-left sm:grid-cols-3"
          >
            {STEPS.map((step, i) => (
              <motion.li
                key={step.title}
                variants={fadeUp}
                transition={defaultTransition}
                className={`p-6 sm:p-7 ${i > 0 ? "border-t border-white/10 sm:border-l sm:border-t-0" : ""}`}
              >
                <div className="mb-5 flex items-center justify-between">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full border border-white/15 bg-white/[0.06] font-mono text-[11px] font-medium text-white/80">
                    {i + 1}
                  </span>
                  <step.icon className="h-4 w-4 text-white/40" aria-hidden="true" />
                </div>
                <p className="mb-1 text-base font-semibold tracking-[-0.02em] text-white">
                  {step.title}
                </p>
                <p className="text-sm leading-relaxed text-white/55">{step.body}</p>
              </motion.li>
            ))}
          </motion.ol>

          <motion.p
            initial={{ opacity: 0 }}
            whileInView={{ opacity: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5, delay: 0.2 }}
            className="relative mb-10 flex items-center justify-center gap-2 text-center text-sm text-white/50"
          >
            <Sparkles className="h-4 w-4 shrink-0 text-[#a5b4fc]" aria-hidden="true" />
            <span>
              Optional: connect an AI model to unlock polishing and Voice.{" "}
              <a
                href={LINKS.readme}
                target="_blank"
                rel="noopener noreferrer"
                className="rounded font-medium text-white underline decoration-white/30 underline-offset-4 transition-colors hover:decoration-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
              >
                See the guide
              </a>
            </span>
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
            className="relative flex flex-col items-center justify-center gap-3 sm:flex-row"
          >
            <a
              href={LINKS.releases}
              target="_blank"
              rel="noopener noreferrer"
              className={`group inline-flex h-12 items-center gap-2.5 whitespace-nowrap rounded-full bg-white px-7 text-sm font-medium text-[#0b0b0e] shadow-[0_8px_24px_-8px_rgba(255,255,255,0.35)] transition-all hover:bg-zinc-100 active:scale-[0.98] ${FOCUS_RING}`}
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Download for Mac
              <ArrowRight
                className="h-4 w-4 transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </a>
            <a
              href={LINKS.repo}
              target="_blank"
              rel="noopener noreferrer"
              className={`inline-flex h-12 items-center gap-2.5 whitespace-nowrap rounded-full border border-white/15 bg-white/[0.04] px-7 text-sm font-medium text-white transition-colors hover:border-white/30 hover:bg-white/[0.08] ${FOCUS_RING}`}
            >
              <GithubMark className="h-4 w-4" />
              View on GitHub
            </a>
          </motion.div>

          <motion.p
            initial={{ opacity: 0 }}
            whileInView={{ opacity: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5, delay: 0.15 }}
            className="relative mt-4 text-sm text-white/45"
          >
            macOS 12 or later on Apple silicon. Windows version coming soon.
          </motion.p>
        </div>
      </div>
    </section>
  );
}
