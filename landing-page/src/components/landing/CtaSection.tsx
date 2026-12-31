import { motion } from "framer-motion";
import { ArrowRight, Download, Keyboard, Mic, PackageCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { defaultTransition, fadeUp, stagger } from "../../lib/animations";
import { LINKS, sitePath } from "../../lib/constants";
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
    body: "Download the DMG, move it to Applications, and open it.",
  },
  {
    icon: Keyboard,
    title: "Hold Option",
    body: "Put your cursor anywhere you can type and press the shortcut.",
  },
  {
    icon: Mic,
    title: "Speak",
    body: "Let go. Clean words arrive at your cursor while your clipboard stays yours.",
  },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-[#eaf2ff]";

/** Light closing call to action with a plain three-step start. */
export function CtaSection() {
  return (
    <section id="get-started" className="relative px-5 py-20 sm:px-7 sm:py-28">
      <div className="relative mx-auto max-w-6xl overflow-hidden rounded-[2.5rem] border border-accent/10 bg-[#eaf2ff] px-5 py-14 shadow-[0_38px_100px_-58px_rgba(21,94,239,0.55)] sm:px-12 sm:py-20">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-32 -top-44 h-[34rem] w-[34rem] rounded-full border border-accent/10"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-10 -top-24 h-[24rem] w-[24rem] rounded-full border border-accent/10"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-52 -left-28 h-[30rem] w-[30rem] rounded-full bg-white/55 blur-3xl"
        />

        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: "-80px" }}
          variants={fadeUp}
          transition={defaultTransition}
          className="relative text-center"
        >
          <span className="inline-flex items-center gap-2 rounded-full border border-accent/15 bg-white/70 px-3 py-1.5 font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
            <span className="signal-bars" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
              <span />
            </span>
            Start speaking in about a minute
          </span>

          <h2 className="mx-auto mt-6 max-w-4xl font-display text-[2.75rem] font-semibold leading-[0.9] tracking-[-0.06em] text-ink sm:text-6xl md:text-[5rem]">
            Your next sentence starts with{" "}
            <span className="editorial-italic font-normal text-accent">a breath.</span>
          </h2>
          <p className="mx-auto mt-6 max-w-xl text-base leading-7 text-zinc-600 sm:text-lg">
            No account, subscription, or cloud sign-up. The app is free and open source under the
            MIT license.
          </p>
        </motion.div>

        <motion.ol
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, amount: 0.2 }}
          variants={stagger}
          className="relative mx-auto mt-12 grid max-w-4xl gap-3 text-left md:grid-cols-3"
        >
          {STEPS.map((step, i) => (
            <motion.li
              key={step.title}
              variants={fadeUp}
              transition={defaultTransition}
              className="rounded-[1.4rem] border border-white/90 bg-white/68 p-5 shadow-[0_16px_40px_-32px_rgba(16,20,27,0.45)] backdrop-blur-sm sm:p-6"
            >
              <div className="mb-6 flex items-center justify-between">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent text-xs font-semibold text-white">
                  {i + 1}
                </span>
                <step.icon className="h-4 w-4 text-accent/65" aria-hidden="true" />
              </div>
              <p className="mb-1.5 text-base font-semibold tracking-[-0.025em] text-ink">
                {step.title}
              </p>
              <p className="text-sm leading-6 text-zinc-600">{step.body}</p>
            </motion.li>
          ))}
        </motion.ol>

        <motion.p
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 1 }}
          viewport={{ once: true }}
          transition={{ duration: 0.5, delay: 0.2 }}
          className="relative mt-7 text-center text-sm text-zinc-600"
        >
          The installer contains runtimes only. Models download on demand and are verified locally.{" "}
          <a
            href={sitePath("docs")}
            className="rounded font-semibold text-accent underline decoration-accent/25 underline-offset-4 hover:decoration-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            Read the setup guide
          </a>
        </motion.p>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.6, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
          className="relative mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row"
        >
          <a
            href={LINKS.releases}
            target="_blank"
            rel="noopener noreferrer"
            className={`inline-flex h-12 items-center justify-center gap-2 rounded-full bg-ink px-6 text-sm font-semibold text-white shadow-[0_16px_30px_-16px_rgba(16,20,27,0.85)] transition-all hover:-translate-y-0.5 hover:bg-accent ${FOCUS_RING}`}
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Download for Mac
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </a>
          <a
            href={LINKS.repo}
            target="_blank"
            rel="noopener noreferrer"
            className={`inline-flex h-12 items-center justify-center gap-2 rounded-full border border-ink/10 bg-white/75 px-6 text-sm font-semibold text-ink transition-colors hover:bg-white ${FOCUS_RING}`}
          >
            <GithubMark className="h-4 w-4" />
            Explore the source
          </a>
        </motion.div>

        <p className="relative mt-5 text-center text-xs text-zinc-500">
          macOS 12 or later on Apple silicon. Windows support is on the roadmap.
        </p>
      </div>
    </section>
  );
}
