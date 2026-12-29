/**
 * Reusable section header: hairline rule, numbered mono label,
 * tight geometric headline and an optional supporting sentence.
 */
import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { fadeUp, stagger, defaultTransition } from "../../lib/animations";

export interface SectionHeaderProps {
  /** Section number shown before the label, e.g. "01". */
  index: string;
  /** Short uppercase label. */
  label: string;
  /** Headline; wrap emphasised words in a styled span. */
  title: ReactNode;
  /** Optional supporting sentence. */
  subtitle?: ReactNode;
  /** Optional right-aligned note on the label row. */
  meta?: string;
  /** Extra wrapper classes. */
  className?: string;
}

export function SectionHeader({
  index,
  label,
  title,
  subtitle,
  meta,
  className = "",
}: SectionHeaderProps) {
  return (
    <motion.div
      initial="hidden"
      whileInView="visible"
      viewport={{ once: true, margin: "-80px" }}
      variants={stagger}
      className={`mb-12 md:mb-16 ${className}`}
    >
      <motion.div
        variants={fadeUp}
        transition={defaultTransition}
        className="flex items-center gap-3 border-t border-line pt-5"
      >
        <span className="font-mono text-[11px] tracking-[0.18em] text-accent">{index}</span>
        <span className="h-px w-5 bg-line-strong" aria-hidden="true" />
        <span className="font-mono text-[11px] font-medium uppercase tracking-[0.18em] text-zinc-500">
          {label}
        </span>
        {meta && (
          <span className="ml-auto hidden font-mono text-[11px] uppercase tracking-[0.14em] text-zinc-400 sm:block">
            {meta}
          </span>
        )}
      </motion.div>
      <motion.h2
        variants={fadeUp}
        transition={defaultTransition}
        className="mt-6 max-w-3xl font-display text-[2.35rem] font-semibold leading-[1.04] tracking-[-0.04em] text-ink sm:text-5xl md:text-[3.35rem]"
      >
        {title}
      </motion.h2>
      {subtitle && (
        <motion.p
          variants={fadeUp}
          transition={defaultTransition}
          className="mt-4 max-w-2xl text-base leading-relaxed text-zinc-600 sm:text-[17px]"
        >
          {subtitle}
        </motion.p>
      )}
    </motion.div>
  );
}
