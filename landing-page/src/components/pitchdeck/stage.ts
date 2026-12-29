/**
 * Presentation stage geometry and viewport scaling.
 *
 * The deck is authored against a fixed 16:9 design canvas so every slide can be
 * laid out with absolute confidence that it fits on exactly one page. At runtime
 * the canvas is uniformly scaled (never stretched) to fill the viewport.
 */
import { useEffect, useState } from "react";

/** Authoring width of the 16:9 slide canvas, in design pixels. */
export const STAGE_WIDTH = 1600;

/** Authoring height of the 16:9 slide canvas, in design pixels. */
export const STAGE_HEIGHT = 900;

/**
 * Returns the uniform scale factor that fits the 16:9 canvas inside the viewport.
 *
 * @returns Scale multiplier to apply to the stage via `transform: scale()`.
 */
export function useStageScale(): number {
  const [scale, setScale] = useState(() => computeScale());

  useEffect(() => {
    const update = (): void => setScale(computeScale());
    update();
    window.addEventListener("resize", update);
    window.addEventListener("orientationchange", update);
    return () => {
      window.removeEventListener("resize", update);
      window.removeEventListener("orientationchange", update);
    };
  }, []);

  return scale;
}

function computeScale(): number {
  if (typeof window === "undefined") return 1;
  return Math.min(window.innerWidth / STAGE_WIDTH, window.innerHeight / STAGE_HEIGHT);
}
