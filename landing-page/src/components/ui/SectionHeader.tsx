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
        className="flex items-center gap-3"
      >
        <span className="inline-flex items-center gap-2 rounded-full border border-accent/15 bg-accent-soft/80 px-3 py-1.5 font-mono text-[10px] font-medium uppercase tracking-[0.16em] text-accent">
          <span>{index}</span>
          <span className="h-3 w-px bg-accent/25" aria-hidden="true" />
          <span>{label}</span>
        </span>
        {meta && (
          <span className="ml-auto hidden items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-400 sm:flex">
            <span className="h-px w-8 bg-line-strong" aria-hidden="true" />
            {meta}
          </span>
        )}
      </motion.div>
      <motion.h2
        variants={fadeUp}
        transition={defaultTransition}
        className="mt-6 max-w-4xl font-display text-[2.5rem] font-semibold leading-[0.98] tracking-[-0.055em] text-ink sm:text-5xl md:text-[3.75rem]"
      >
        {title}
      </motion.h2>
      {subtitle && (
        <motion.p
          variants={fadeUp}
          transition={defaultTransition}
          className="mt-5 max-w-2xl text-base leading-relaxed text-zinc-600 sm:text-[18px]"
        >
          {subtitle}
        </motion.p>
      )}
    </motion.div>
  );
}
