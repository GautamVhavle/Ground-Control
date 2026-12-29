/**
 * Shared layout primitives for pitch deck slides.
 *
 * Every slide is authored inside a fixed-height body so content is guaranteed to
 * fit within a single 16:9 page. Slides must never introduce vertical scrolling.
 */
import type { ReactNode } from "react";
import { motion } from "framer-motion";
import { ACCENTS, type AccentKey } from "./tokens";

const slideIn = {
  hidden: { opacity: 0, y: 18 },
  visible: { opacity: 1, y: 0 },
};

const slideStagger = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.06, delayChildren: 0.08 } },
};

interface SlideLayoutProps {
  /** Small uppercase eyebrow label above the title. */
  kicker: string;
  /** Main slide headline. */
  title: ReactNode;
  /** Optional one-line supporting sentence. */
  subtitle?: string;
  /** Accent colour applied to the kicker and title rule. */
  accent?: AccentKey;
  /** Slide body. Receives the full remaining height. */
  children: ReactNode;
}

/**
 * Standard titled slide: eyebrow, headline, optional subtitle, and a body region.
 */
export function SlideLayout({
  kicker,
  title,
  subtitle,
  accent = "blue",
  children,
}: SlideLayoutProps) {
  const color = ACCENTS[accent];

  return (
    <motion.div
      variants={slideStagger}
      initial="hidden"
      animate="visible"
      className="flex h-full w-full flex-col px-14 pt-8 pb-4"
    >
      <motion.header variants={slideIn} className="mb-6 shrink-0">
        <div className="mb-3 flex items-center gap-3">
          <span
            className="h-[3px] w-9 rounded-full"
            style={{ background: `linear-gradient(to right, ${color}, ${color}00)` }}
          />
          <span
            className="font-mono text-[12px] uppercase tracking-[0.32em]"
            style={{ color }}
          >
            {kicker}
          </span>
        </div>
        <h2 className="font-serif text-[46px] leading-[1.05] tracking-[-0.02em] text-white/95">
          {title}
        </h2>
        {subtitle ? (
          <p className="mt-2.5 max-w-4xl text-[16px] font-light leading-relaxed text-white/45">
            {subtitle}
          </p>
        ) : null}
      </motion.header>

      {/* Body sizes to its content and centres in the remaining space. */}
      <div className="flex min-h-0 flex-1 flex-col justify-center">{children}</div>
    </motion.div>
  );
}

/** Animated child wrapper - fades and lifts in as part of the slide stagger. */
export function SlideItem({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <motion.div variants={slideIn} className={className}>
      {children}
    </motion.div>
  );
}

