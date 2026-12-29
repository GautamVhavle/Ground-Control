/**
 * Keyboard-driven slide navigation for the pitch deck.
 */
import { useCallback, useEffect, useState } from "react";

/** Direction of the most recent slide change, used to bias the transition. */
export type DeckDirection = 1 | -1;

interface DeckPosition {
  index: number;
  direction: DeckDirection;
}

export interface DeckNavigation extends DeckPosition {
  /** Advance one slide (clamped at the last slide). */
  next: () => void;
  /** Go back one slide (clamped at the first slide). */
  previous: () => void;
  /** Jump directly to a slide index. */
  goTo: (target: number) => void;
}

const FORWARD_KEYS = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Spacebar", "Enter"]);
const BACKWARD_KEYS = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);

/**
 * Wires arrow/space/home/end keys and fullscreen toggling to deck state.
 *
 * @param total - Total number of slides in the deck.
 * @returns Current slide position plus navigation callbacks.
 */
export function useDeckNavigation(total: number): DeckNavigation {
  const [position, setPosition] = useState<DeckPosition>(() => ({
    index: readIndexFromHash(total),
    direction: 1,
  }));

  const goTo = useCallback(
    (target: number) => {
      setPosition((current) => move(current, target, total));
    },
    [total],
  );

  const next = useCallback(() => {
    setPosition((current) => move(current, current.index + 1, total));
  }, [total]);

  const previous = useCallback(() => {
    setPosition((current) => move(current, current.index - 1, total));
  }, [total]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;

      if (FORWARD_KEYS.has(event.key)) {
        event.preventDefault();
        next();
        return;
      }
      if (BACKWARD_KEYS.has(event.key)) {
        event.preventDefault();
        previous();
        return;
      }
      if (event.key === "Home") {
        event.preventDefault();
        goTo(0);
        return;
      }
      if (event.key === "End") {
        event.preventDefault();
        goTo(total - 1);
        return;
      }
      if (event.key === "f" || event.key === "F") {
        event.preventDefault();
        void toggleFullscreen();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [goTo, next, previous, total]);

  // Mirror the active slide into the URL hash so a deck position is shareable.
  useEffect(() => {
    const slug = `#${position.index + 1}`;
    if (window.location.hash !== slug) {
      window.history.replaceState(null, "", slug);
    }
  }, [position.index]);

  return { ...position, next, previous, goTo };
}

function move(current: DeckPosition, target: number, total: number): DeckPosition {
  const clamped = Math.max(0, Math.min(total - 1, target));
  if (clamped === current.index) return current;
  return { index: clamped, direction: clamped > current.index ? 1 : -1 };
}

function readIndexFromHash(total: number): number {
  const parsed = Number.parseInt(window.location.hash.replace(/^#/, ""), 10) - 1;
  if (Number.isNaN(parsed)) return 0;
  return Math.max(0, Math.min(total - 1, parsed));
}

async function toggleFullscreen(): Promise<void> {
  try {
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else {
      await document.documentElement.requestFullscreen();
    }
  } catch {
    // Fullscreen can be blocked by browser policy; presenting still works windowed.
  }
}
