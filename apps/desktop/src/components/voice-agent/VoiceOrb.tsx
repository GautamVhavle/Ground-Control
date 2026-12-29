/**
 * VoiceOrb - the animated, decorative "presence" of the Ground Control Voice Agent.
 *
 * Each phase has its own body language:
 * - idle: a slow breathing glow
 * - listening: pulsing rings in a warm destructive tint
 * - thinking: an aurora arc orbiting the core
 * - speaking: the core swells with the output `level`, ripples radiate outwards
 * - error: a muted, destructive-tinted core
 *
 * Only `opacity` and `transform` are animated. With reduced motion the orb is static
 * and communicates phase/level through opacity alone.
 */

import { AnimatePresence, m, useReducedMotion, type Transition } from "framer-motion";
import type * as React from "react";

import { cn } from "@/lib/utils";
import type { AgentPhase } from "@/stores/voiceAgent";

/** Props of {@link VoiceOrb}. */
export interface VoiceOrbProps {
  /** What the agent is doing; drives the orb's motion and colour. */
  phase: AgentPhase;
  /** Smoothed output level 0-1; only used while `phase` is "speaking". */
  level: number;
  /** Diameter in pixels (default 96). */
  size?: number;
  /** Extra classes for the outer wrapper (e.g. margins). */
  className?: string;
}

const CORE_GRADIENT: Record<AgentPhase, string> = {
  idle: "from-accent via-agent-violet to-agent-cyan",
  listening: "from-destructive via-agent-rose to-agent-violet",
  thinking: "from-agent-violet via-accent to-agent-cyan",
  speaking: "from-agent-cyan via-accent to-agent-violet",
  error: "from-destructive/80 via-muted to-destructive/40",
};

const HALO_TINT: Record<AgentPhase, string> = {
  idle: "bg-accent/40",
  listening: "bg-destructive/45",
  thinking: "bg-agent-violet/50",
  speaking: "bg-agent-cyan/40",
  error: "bg-destructive/25",
};

/** Static opacity per phase, used when reduced motion is requested. */
const REDUCED_CORE_OPACITY: Record<AgentPhase, number> = {
  idle: 0.85,
  listening: 1,
  thinking: 0.9,
  speaking: 0.8,
  error: 0.6,
};

const RING_MASK: React.CSSProperties = {
  WebkitMaskImage:
    "radial-gradient(farthest-side, transparent calc(100% - 3px), black calc(100% - 2px))",
  maskImage: "radial-gradient(farthest-side, transparent calc(100% - 3px), black calc(100% - 2px))",
};

const FADE: Transition = { duration: 0.2, ease: "easeOut" };

/** Static volume cues inside the core: lower-right shade, cool bounce light, top specular. */
function CoreVolume(): React.JSX.Element {
  return (
    <>
      <span className="absolute inset-0 rounded-full bg-agent-depth" />
      <span className="absolute inset-0 rounded-full bg-agent-bounce" />
      <span className="absolute inset-0 rounded-full bg-agent-shine" />
    </>
  );
}

function clampLevel(level: number): number {
  if (Number.isNaN(level)) return 0;
  return Math.min(Math.max(level, 0), 1);
}

/** Core scale/opacity target for the animated (non-reduced) variant. */
function coreAnimation(phase: AgentPhase, level: number): {
  animate: { scale: number | number[]; opacity: number };
  transition: Transition;
} {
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
      return { animate: { scale: 0.92, opacity: 0.95 }, transition: { duration: 0.3, ease: "easeOut" } };
    case "speaking":
      return {
        animate: { scale: 1 + level * 0.3, opacity: 1 },
        transition: { duration: 0.12, ease: "easeOut" },
      };
    case "error":
      return { animate: { scale: 0.96, opacity: 0.7 }, transition: { duration: 0.3, ease: "easeOut" } };
  }
}

/** Decorative animated orb representing the Voice Agent. */
export function VoiceOrb({ phase, level, size = 96, className }: VoiceOrbProps): React.JSX.Element {
  const reduced = useReducedMotion() ?? false;
  const safeLevel = clampLevel(level);

  return (
    <div
      aria-hidden="true"
      data-phase={phase}
      data-reduced-motion={reduced ? "true" : "false"}
      className={cn("relative inline-flex shrink-0 items-center justify-center", className)}
      style={{ width: size, height: size }}
    >
      {reduced ? (
        <ReducedOrb phase={phase} level={safeLevel} />
      ) : (
        <AnimatedOrb phase={phase} level={safeLevel} />
      )}
    </div>
  );
}

interface OrbLayerProps {
  phase: AgentPhase;
  level: number;
}

/** Static orb: no transforms, phase and level expressed through opacity only. */
function ReducedOrb({ phase, level }: OrbLayerProps): React.JSX.Element {
  const coreOpacity =
    phase === "speaking" ? 0.65 + level * 0.35 : REDUCED_CORE_OPACITY[phase];
  return (
    <>
      <m.span
        data-layer="halo"
        className={cn("absolute inset-[-12%] rounded-full blur-2xl", HALO_TINT[phase])}
        initial={false}
        animate={{ opacity: phase === "idle" ? 0.45 : 0.75 }}
        transition={{ duration: 0 }}
      />
      {phase === "listening" && (
        <span data-layer="ring" className="absolute inset-0 rounded-full border-2 border-destructive/60" />
      )}
      {phase === "thinking" && (
        <span
          data-layer="arc"
          className="absolute inset-[-4%] rounded-full bg-agent-conic opacity-80"
          style={RING_MASK}
        />
      )}
      {phase === "error" && (
        <span data-layer="ring" className="absolute inset-[8%] rounded-full border border-destructive/50" />
      )}
      <m.span
        data-layer="core"
        className={cn(
          "absolute inset-[18%] overflow-hidden rounded-full bg-gradient-to-br shadow-agent-orb",
          CORE_GRADIENT[phase],
        )}
        initial={false}
        animate={{ opacity: coreOpacity }}
        transition={{ duration: 0 }}
      >
        <CoreVolume />
      </m.span>
    </>
  );
}

/** Fully animated orb (transform + opacity only). */
function AnimatedOrb({ phase, level }: OrbLayerProps): React.JSX.Element {
  const core = coreAnimation(phase, level);

  return (
    <>
      {/* Halo: breathes when idle, flares with level while speaking. */}
      <m.span
        data-layer="halo"
        className={cn("absolute inset-[-12%] rounded-full blur-2xl", HALO_TINT[phase])}
        animate={
          phase === "speaking"
            ? { opacity: 0.45 + level * 0.5, scale: 0.95 + level * 0.2 }
            : phase === "idle"
              ? { opacity: [0.3, 0.6, 0.3], scale: [0.94, 1.04, 0.94] }
              : { opacity: phase === "error" ? 0.4 : 0.7, scale: 1 }
        }
        transition={
          phase === "idle"
            ? { duration: 4.2, repeat: Infinity, ease: "easeInOut" }
            : { duration: phase === "speaking" ? 0.12 : 0.3, ease: "easeOut" }
        }
      />

      <AnimatePresence>
        {phase === "listening" &&
          [0, 1].map((i) => (
            <m.span
              key={`listen-${i}`}
              data-layer="ring"
              className="absolute inset-[6%] rounded-full border-2 border-destructive/70"
              initial={{ opacity: 0, scale: 1 }}
              animate={{ opacity: [0.75, 0], scale: [1, 1.5] }}
              exit={{ opacity: 0, transition: FADE }}
              transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut", delay: i * 0.7 }}
            />
          ))}

        {phase === "thinking" && (
          <m.span
            key="arc"
            data-layer="arc"
            className="absolute inset-[-4%] rounded-full bg-agent-arc"
            style={RING_MASK}
            initial={{ opacity: 0, rotate: 0 }}
            animate={{ opacity: 1, rotate: 360 }}
            exit={{ opacity: 0, transition: FADE }}
            transition={{
              rotate: { duration: 1.6, repeat: Infinity, ease: "linear" },
              opacity: FADE,
            }}
          />
        )}

        {phase === "thinking" && (
          <m.span
            key="arc-inner"
            data-layer="arc"
            className="absolute inset-[8%] rounded-full bg-agent-arc opacity-60"
            style={RING_MASK}
            initial={{ opacity: 0, rotate: 180 }}
            animate={{ opacity: 0.55, rotate: -180 }}
            exit={{ opacity: 0, transition: FADE }}
            transition={{
              rotate: { duration: 2.4, repeat: Infinity, ease: "linear" },
              opacity: FADE,
            }}
          />
        )}

        {phase === "speaking" &&
          [0, 1, 2].map((i) => (
            <m.span
              key={`ripple-${i}`}
              data-layer="ripple"
              className="absolute inset-[18%] rounded-full border border-agent-cyan/60"
              initial={{ opacity: 0, scale: 1 }}
              animate={{ opacity: [0.6, 0], scale: [1, 1.75] }}
              exit={{ opacity: 0, transition: FADE }}
              transition={{ duration: 1.8, repeat: Infinity, ease: "easeOut", delay: i * 0.6 }}
            />
          ))}

        {phase === "error" && (
          <m.span
            key="error-ring"
            data-layer="ring"
            className="absolute inset-[8%] rounded-full border border-destructive/50"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={FADE}
          />
        )}
      </AnimatePresence>

      <m.span
        data-layer="core"
        className={cn(
          "absolute inset-[18%] overflow-hidden rounded-full bg-gradient-to-br shadow-agent-orb",
          CORE_GRADIENT[phase],
        )}
        animate={core.animate}
        transition={core.transition}
      >
        {/* A slow inner swirl gives the core a liquid feel; it speeds up while working. */}
        <m.span
          className={cn(
            "absolute inset-[-30%] rounded-full bg-agent-conic mix-blend-overlay",
            phase === "thinking" || phase === "speaking" ? "opacity-40" : "opacity-25",
          )}
          animate={{ rotate: 360 }}
          transition={{
            duration: phase === "thinking" ? 3 : phase === "speaking" ? 6 : 24,
            repeat: Infinity,
            ease: "linear",
          }}
        />
        <CoreVolume />
      </m.span>
    </>
  );
}
