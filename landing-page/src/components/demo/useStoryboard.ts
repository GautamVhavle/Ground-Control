/**
 * useStoryboard: drives scripted demo scenes step by step.
 * Plays only while the scene is in view, pauses on hover or keyboard focus,
 * and never autoplays when the visitor prefers reduced motion.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { FocusEvent, RefObject } from "react";
import { useInView, useReducedMotion } from "framer-motion";

/** One step of a storyboard. */
export interface StoryStep {
  /** How long the step stays on screen, in milliseconds. */
  duration: number;
}

/** Returns the step that follows `index`, wrapping around (or stopping when `loop` is false). */
export function nextStepIndex(index: number, length: number, loop = true): number {
  if (length <= 0) return 0;
  if (index + 1 < length) return index + 1;
  return loop ? 0 : length - 1;
}

/** Total runtime of a storyboard, in milliseconds. */
export function totalDuration(steps: readonly StoryStep[]): number {
  return steps.reduce((sum, step) => sum + step.duration, 0);
}

/** Options for {@link useStoryboard}. */
export interface StoryboardOptions {
  /** Restart from the first step after the last one. Defaults to true. */
  loop?: boolean;
  /** Fraction of the scene that must be visible before playing. Defaults to 0.45. */
  amount?: number;
  /** Resume autoplay this many ms after a manual jump. 0 keeps it paused. Defaults to 8000. */
  resumeAfterMs?: number;
  /** Pause on hover/focus and after manual jumps. Set false to keep playing while the visitor interacts. Defaults to true. */
  pauseOnInteraction?: boolean;
}

/** Value returned by {@link useStoryboard}. */
export interface Storyboard<T extends HTMLElement> {
  /** Attach to the scene root. */
  ref: RefObject<T | null>;
  /** Index of the active step. */
  index: number;
  /** Whether the storyboard is currently advancing on its own. */
  playing: boolean;
  /** True when the visitor prefers reduced motion. */
  reduced: boolean;
  /** Jump to a step and pause autoplay for a while. */
  jumpTo: (index: number) => void;
  /** Toggle the manual pause. */
  togglePlay: () => void;
  /** Spread onto the scene root to pause on hover and focus. */
  handlers: {
    onMouseEnter: () => void;
    onMouseLeave: () => void;
    onFocus: () => void;
    onBlur: (event: FocusEvent<T>) => void;
  };
}

/**
 * Advance through `steps` automatically.
 * @param steps Step durations; their count defines the storyboard length.
 * @param options Looping, visibility threshold and resume delay.
 * @returns Current step, play state, controls and handlers for the scene root.
 */
export function useStoryboard<T extends HTMLElement = HTMLDivElement>(
  steps: readonly StoryStep[],
  options: StoryboardOptions = {},
): Storyboard<T> {
  const { loop = true, amount = 0.45, resumeAfterMs = 8000, pauseOnInteraction = true } = options;
  const ref = useRef<T | null>(null);
  const inView = useInView(ref, { amount });
  const reduced = useReducedMotion() ?? false;
  const [index, setIndex] = useState(0);
  const [hovered, setHovered] = useState(false);
  const [userPaused, setUserPaused] = useState(false);
  const resumeTimer = useRef<number | undefined>(undefined);

  const playing = inView && !reduced && !hovered && !userPaused;
  const length = steps.length;
  const duration = steps[index]?.duration ?? 0;

  useEffect(() => {
    if (!playing || length === 0) return;
    if (!loop && index === length - 1) return;
    const id = window.setTimeout(() => setIndex((i) => nextStepIndex(i, length, loop)), duration);
    return () => window.clearTimeout(id);
  }, [playing, index, duration, length, loop]);

  useEffect(() => () => window.clearTimeout(resumeTimer.current), []);

  const jumpTo = useCallback(
    (target: number) => {
      setIndex(Math.max(0, Math.min(target, length - 1)));
      if (!pauseOnInteraction) return;
      setUserPaused(true);
      window.clearTimeout(resumeTimer.current);
      if (resumeAfterMs > 0) {
        resumeTimer.current = window.setTimeout(() => setUserPaused(false), resumeAfterMs);
      }
    },
    [length, resumeAfterMs, pauseOnInteraction],
  );

  const togglePlay = useCallback(() => {
    window.clearTimeout(resumeTimer.current);
    setUserPaused((p) => !p);
  }, []);

  const handlers = {
    onMouseEnter: () => pauseOnInteraction && setHovered(true),
    onMouseLeave: () => setHovered(false),
    onFocus: () => pauseOnInteraction && setHovered(true),
    onBlur: (event: FocusEvent<T>) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setHovered(false);
    },
  };

  return { ref, index, playing, reduced, jumpTo, togglePlay, handlers };
}
