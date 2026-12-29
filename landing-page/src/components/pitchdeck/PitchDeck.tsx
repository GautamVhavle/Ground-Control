/**
 * Pitch deck presentation shell.
 *
 * Renders a fixed 16:9 stage that is uniformly scaled into the viewport, so each
 * slide always occupies exactly one page regardless of screen size. Navigation is
 * keyboard-first (arrows, space, home/end) with a fade transition between slides.
 */
import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { DeckFooter, DeckHeader } from "./DeckChrome";
import { SLIDES } from "./deck";
import { LaserPointer } from "./LaserPointer";
import { STAGE_HEIGHT, STAGE_WIDTH, useStageScale } from "./stage";
import { useDeckNavigation } from "./useDeckNavigation";

/** Full-screen pitch deck presented at `/pitchdeck`. */
export function PitchDeck() {
  const scale = useStageScale();
  const reduceMotion = useReducedMotion();
  const { index, direction, next, previous, goTo } = useDeckNavigation(SLIDES.length);
  const [showHint, setShowHint] = useState(true);

  const slide = SLIDES[index];
  const { Component } = slide;

  useEffect(() => {
    const timer = window.setTimeout(() => setShowHint(false), 5000);
    return () => window.clearTimeout(timer);
  }, []);

  const drift = reduceMotion ? 0 : direction * 26;

  return (
    <div className="fixed inset-0 flex items-center justify-center overflow-hidden bg-[#06060a]">
      <div
        style={{
          width: STAGE_WIDTH,
          height: STAGE_HEIGHT,
          transform: `scale(${scale})`,
          transformOrigin: "center center",
        }}
        className="relative shrink-0"
      >
        <StageBackdrop />

        <div className="relative flex h-full w-full flex-col">
          <DeckHeader section={slide.section} />

          <main className="relative min-h-0 flex-1">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={slide.id}
                initial={{ opacity: 0, x: drift }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -drift }}
                transition={{
                  duration: reduceMotion ? 0.001 : 0.38,
                  ease: [0.25, 0.46, 0.45, 0.94],
                }}
                className="absolute inset-0"
              >
                <Component />
              </motion.div>
            </AnimatePresence>
          </main>

          <DeckFooter
            index={index}
            total={SLIDES.length}
            onPrevious={previous}
            onNext={next}
            onSelect={goTo}
          />
        </div>

        <AnimatePresence>
          {showHint && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 8 }}
              transition={{ duration: 0.35 }}
              className="pointer-events-none absolute bottom-[82px] left-1/2 z-30 -translate-x-1/2 rounded-full border border-white/[0.08] bg-black/60 px-5 py-2 font-mono text-[11px] tracking-[0.18em] text-white/35 uppercase backdrop-blur-md"
            >
              ← → navigate · F fullscreen · drag to draw · L laser off
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <LaserPointer clearToken={index} />
    </div>
  );
}

/** Static ambient background shared by every slide. */
function StageBackdrop() {
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      <div
        className="absolute inset-0 opacity-[0.55]"
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.018) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.018) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          maskImage: "radial-gradient(ellipse at center, black 30%, transparent 78%)",
        }}
      />
      <div className="absolute -top-40 left-1/2 h-[560px] w-[1100px] -translate-x-1/2 rounded-full bg-[#3B82F6]/[0.045] blur-[170px]" />
      <div className="absolute -right-40 -bottom-40 h-[440px] w-[640px] rounded-full bg-[#00d4ff]/[0.03] blur-[150px]" />
      <div className="absolute -bottom-32 -left-32 h-[380px] w-[520px] rounded-full bg-[#009999]/[0.035] blur-[150px]" />
    </div>
  );
}
