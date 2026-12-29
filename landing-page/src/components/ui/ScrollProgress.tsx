/**
 * Thin reading-progress bar pinned to the top of the landing page.
 */
import { motion, useReducedMotion, useScroll, useSpring } from "framer-motion";

/** Indigo to cyan progress line that tracks scroll position. */
export function ScrollProgress() {
  const { scrollYProgress } = useScroll();
  const reduce = useReducedMotion() ?? false;
  const smoothed = useSpring(scrollYProgress, { stiffness: 140, damping: 30, restDelta: 0.001 });

  return (
    <motion.div
      aria-hidden="true"
      className="fixed inset-x-0 top-0 z-[60] h-[2px] origin-left bg-gradient-to-r from-accent via-violet to-cyan"
      style={{ scaleX: reduce ? scrollYProgress : smoothed }}
    />
  );
}
