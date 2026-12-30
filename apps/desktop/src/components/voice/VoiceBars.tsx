/** Five-bar, voice-reactive equalizer used by the overlay and dictation control. */

import type { CSSProperties } from "react";

import { cn } from "@/lib/utils";
import "@/styles/voice-bars.css";

/** Visual states shared by the floating overlay and dashboard control. */
export type VoiceBarsMode =
  | "idle"
  | "hover"
  | "recording"
  | "processing"
  | "thinking"
  | "speaking"
  | "done"
  | "skipped";

interface VoiceBarsProps {
  /** Current visual state. */
  mode: VoiceBarsMode;
  /** Live 0-1 speech/voice level. */
  level?: number;
  /** Rendered width in CSS pixels; height follows the 68:46 ratio. */
  size?: number;
  className?: string;
}

/** Static idle silhouette: short, calm, and never animated. */
const BAR_FLOORS = [0.34, 0.5, 0.66, 0.5, 0.34] as const;

/**
 * Lightweight voice meter built from five HTML bars instead of filtered SVG.
 *
 * Bars are compositor-friendly transform layers with no drop-shadow filters. Idle is
 * completely static; only active dictation, agent speech and brief completion feedback
 * animate. Hover changes only the color. This keeps the floating overlay nearly free
 * while the app is waiting.
 */
export function VoiceBars({
  mode,
  level = 0,
  size = 48,
  className,
}: VoiceBarsProps): React.JSX.Element {
  const normalized = Math.min(1, Math.max(0, Number.isFinite(level) ? level : 0));
  const live = mode === "recording" || mode === "speaking";
  const active = live ? normalized : 0;

  return (
    <span
      className={cn("voice-bars", `voice-bars--${mode}`, className)}
      data-voice-bars={mode}
      data-level={normalized.toFixed(2)}
      style={{ width: size, height: Math.round(size * 0.68) }}
      aria-hidden="true"
    >
      {BAR_FLOORS.map((floor, index) => {
        const scale = live
          ? Math.min(1, floor + active * (0.28 + floor * 0.42) + (index === 2 ? 0.04 : 0))
          : floor;
        return (
          <span
            key={index}
            className="voice-bars__bar"
            style={
              {
                "--bar-index": index,
                "--bar-scale": scale.toFixed(3),
              } as CSSProperties
            }
          />
        );
      })}
    </span>
  );
}
