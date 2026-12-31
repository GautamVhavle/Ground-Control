/**
 * OverlayPill: landing-page version of the small recording overlay that sits
 * at the bottom of the screen while Ground Control is listening.
 */
import { motion, useReducedMotion } from "framer-motion";

/** What the overlay is showing. */
export type OverlayState = "listening" | "processing" | "done" | "speaking";

/** Props for {@link OverlayPill}. */
export interface OverlayPillProps {
  /** Overlay state. */
  state: OverlayState;
  /** Optional label override. */
  label?: string;
  /** Extra classes. */
  className?: string;
}

const BAR_HEIGHTS = [0.45, 0.8, 0.6, 1, 0.7, 0.9, 0.5, 0.75, 0.55];

const DEFAULT_LABEL: Record<OverlayState, string> = {
  listening: "Listening",
  processing: "Writing",
  done: "Pasted",
  speaking: "Speaking",
};

const DOT: Record<OverlayState, string> = {
  listening: "bg-[#ef4444]",
  processing: "bg-[#4f8fff]",
  done: "bg-[#00ff88]",
  speaking: "bg-[#00d4ff]",
};

const BAR: Record<OverlayState, string> = {
  listening: "bg-gradient-to-t from-[#ef4444] to-[#fb7185]",
  processing: "bg-[#4f8fff]/60",
  done: "bg-[#00ff88]/50",
  speaking: "bg-gradient-to-t from-[#3B82F6] to-[#00d4ff]",
};

/** A compact capsule with a status dot, live bars and a label. */
export function OverlayPill({ state, label, className = "" }: OverlayPillProps) {
  const reduce = useReducedMotion() ?? false;
  const live = !reduce && (state === "listening" || state === "speaking");

  return (
    <motion.div
      role="status"
      aria-label={label ?? DEFAULT_LABEL[state]}
      layout
      className={`inline-flex items-center gap-2.5 rounded-full border border-white/10 bg-[#0b0b14]/95 px-3.5 py-2 shadow-[0_12px_32px_-8px_rgba(0,0,0,0.8)] backdrop-blur ${className}`}
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[state]} ${live ? "animate-pulse" : ""}`} />
      <span className="flex h-4 items-center gap-[3px]" aria-hidden="true">
        {BAR_HEIGHTS.map((h, i) => (
          <motion.span
            key={i}
            className={`w-[3px] origin-center rounded-full ${BAR[state]}`}
            style={{ height: 16 }}
            animate={
              live
                ? { scaleY: [h * 0.3, h, h * 0.5, h * 0.9, h * 0.3] }
                : state === "processing" && !reduce
                  ? { scaleY: [0.25, 0.5, 0.25] }
                  : { scaleY: state === "done" ? 0.2 : 0.3 }
            }
            transition={
              live
                ? { duration: 0.9 + (i % 3) * 0.15, repeat: Infinity, ease: "easeInOut" }
                : { duration: 0.8, repeat: state === "processing" ? Infinity : 0, delay: i * 0.06 }
            }
          />
        ))}
      </span>
      <span className="font-mono text-[11px] text-white/70">
        {state === "done" && <span aria-hidden="true">✓ </span>}
        {label ?? DEFAULT_LABEL[state]}
      </span>
    </motion.div>
  );
}
