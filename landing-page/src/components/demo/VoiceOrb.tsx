/**
 * VoiceOrb: landing-page port of the desktop Voice Agent orb.
 * Each phase has its own body language (breathing, listening rings, thinking arc,
 * speaking ripples). Only opacity and transform are animated; with reduced motion
 * the orb is static and shows phase through colour alone.
 */
import type { CSSProperties } from "react";
import { AnimatePresence, motion, useReducedMotion, type Transition } from "framer-motion";

/** What the agent is doing. */
export type OrbPhase = "idle" | "listening" | "thinking" | "speaking";

/** Props for {@link VoiceOrb}. */
export interface VoiceOrbProps {
  /** Current phase; drives motion and colour. */
  phase: OrbPhase;
  /** Output level 0 to 1, used while speaking. */
  level?: number;
  /** Diameter in pixels. */
  size?: number;
  /** Extra wrapper classes. */
  className?: string;
}

const CORE_GRADIENT: Record<OrbPhase, string> = {
  idle: "linear-gradient(135deg, #3B82F6, #a78bfa, #00d4ff)",
  listening: "linear-gradient(135deg, #ef4444, #fb7185, #a78bfa)",
  thinking: "linear-gradient(135deg, #a78bfa, #3B82F6, #00d4ff)",
  speaking: "linear-gradient(135deg, #00d4ff, #3B82F6, #a78bfa)",
};

const HALO: Record<OrbPhase, string> = {
  idle: "rgba(59,130,246,0.4)",
  listening: "rgba(239,68,68,0.45)",
  thinking: "rgba(167,139,250,0.5)",
  speaking: "rgba(0,212,255,0.4)",
};

const CONIC = "conic-gradient(from 0deg, #3B82F6, #8B5CF6, #22D3EE, #3B82F6)";
const ARC =
  "conic-gradient(from 0deg, rgba(59,130,246,0) 0deg, #3B82F6 120deg, #8B5CF6 210deg, #22D3EE 290deg, rgba(34,211,238,0) 330deg)";
const VOLUME =
  "radial-gradient(circle at 32% 26%, rgba(250,250,250,0.6), rgba(250,250,250,0) 55%), radial-gradient(circle at 22% 90%, rgba(34,211,238,0.45), rgba(34,211,238,0) 50%), radial-gradient(circle at 72% 86%, rgba(11,10,22,0.6), rgba(11,10,22,0) 62%)";
const CORE_SHADOW =
  "inset 0 1px 1px rgba(250,250,250,0.35), inset 0 -10px 22px rgba(11,10,22,0.5), 0 10px 30px rgba(11,10,22,0.55)";
const MASK = "radial-gradient(farthest-side, transparent calc(100% - 3px), black calc(100% - 2px))";
const RING_MASK: CSSProperties = { WebkitMaskImage: MASK, maskImage: MASK };
const FADE: Transition = { duration: 0.2, ease: "easeOut" };

function clamp(level: number): number {
  return Number.isNaN(level) ? 0 : Math.min(Math.max(level, 0), 1);
}

interface MotionSpec {
  animate: { scale: number | number[]; opacity: number };
  transition: Transition;
}

function coreMotion(phase: OrbPhase, level: number): MotionSpec {
  switch (phase) {
    case "idle":
      return {
        animate: { scale: [1, 1.035, 1], opacity: 0.92 },
        transition: { duration: 4.2, repeat: Infinity, ease: "easeInOut" },
      };
    case "listening":
      return {
        animate: { scale: [1, 1.06, 1], opacity: 1 },
        transition: { duration: 1.1, repeat: Infinity, ease: "easeInOut" },
      };
    case "thinking":
      return { animate: { scale: 0.92, opacity: 0.95 }, transition: { duration: 0.3 } };
    case "speaking":
      return { animate: { scale: 1 + level * 0.3, opacity: 1 }, transition: { duration: 0.12 } };
  }
}

/** Decorative animated orb representing Ground Control Voice. */
export function VoiceOrb({ phase, level = 0, size = 96, className = "" }: VoiceOrbProps) {
  const reduce = useReducedMotion() ?? false;
  const lvl = clamp(level);
  const core = coreMotion(phase, lvl);

  const haloAnimate = reduce
    ? { opacity: 0.6 }
    : phase === "speaking"
      ? { opacity: 0.45 + lvl * 0.5, scale: 0.95 + lvl * 0.2 }
      : phase === "idle"
        ? { opacity: [0.3, 0.6, 0.3], scale: [0.94, 1.04, 0.94] }
        : { opacity: 0.7, scale: 1 };
  const haloTransition: Transition =
    !reduce && phase === "idle"
      ? { duration: 4.2, repeat: Infinity, ease: "easeInOut" }
      : { duration: phase === "speaking" ? 0.12 : 0.3 };

  return (
    <div
      aria-hidden="true"
      data-phase={phase}
      className={`relative inline-flex shrink-0 items-center justify-center ${className}`}
      style={{ width: size, height: size }}
    >
      <motion.span
        className="absolute inset-[-12%] rounded-full blur-2xl"
        style={{ background: HALO[phase] }}
        animate={haloAnimate}
        transition={haloTransition}
      />

      {!reduce && (
        <AnimatePresence>
          {phase === "listening" &&
            [0, 1].map((i) => (
              <motion.span
                key={`listen-${i}`}
                className="absolute inset-[6%] rounded-full border-2 border-[#ef4444]/70"
                initial={{ opacity: 0, scale: 1 }}
                animate={{ opacity: [0.75, 0], scale: [1, 1.5] }}
                exit={{ opacity: 0, transition: FADE }}
                transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut", delay: i * 0.7 }}
              />
            ))}
          {phase === "thinking" && (
            <motion.span
              key="arc"
              className="absolute inset-[-4%] rounded-full"
              style={{ ...RING_MASK, background: ARC }}
              initial={{ opacity: 0, rotate: 0 }}
              animate={{ opacity: 1, rotate: 360 }}
              exit={{ opacity: 0, transition: FADE }}
              transition={{
                rotate: { duration: 1.6, repeat: Infinity, ease: "linear" },
                opacity: FADE,
              }}
            />
          )}
          {phase === "speaking" &&
            [0, 1, 2].map((i) => (
              <motion.span
                key={`ripple-${i}`}
                className="absolute inset-[18%] rounded-full border border-[#00d4ff]/60"
                initial={{ opacity: 0, scale: 1 }}
                animate={{ opacity: [0.6, 0], scale: [1, 1.75] }}
                exit={{ opacity: 0, transition: FADE }}
                transition={{ duration: 1.8, repeat: Infinity, ease: "easeOut", delay: i * 0.6 }}
              />
            ))}
        </AnimatePresence>
      )}
      {reduce && phase === "listening" && (
        <span className="absolute inset-0 rounded-full border-2 border-[#ef4444]/60" />
      )}

      <motion.span
        className="absolute inset-[18%] overflow-hidden rounded-full"
        style={{ background: CORE_GRADIENT[phase], boxShadow: CORE_SHADOW }}
        animate={reduce ? { opacity: 0.95 } : core.animate}
        transition={reduce ? { duration: 0 } : core.transition}
      >
        <motion.span
          className="absolute inset-[-30%] rounded-full mix-blend-overlay"
          style={{
            background: CONIC,
            opacity: phase === "thinking" || phase === "speaking" ? 0.4 : 0.25,
          }}
          animate={reduce ? undefined : { rotate: 360 }}
          transition={{
            duration: phase === "thinking" ? 3 : phase === "speaking" ? 6 : 24,
            repeat: Infinity,
            ease: "linear",
          }}
        />
        <span className="absolute inset-0 rounded-full" style={{ background: VOLUME }} />
      </motion.span>
    </div>
  );
}
