import type { CSSProperties } from "react";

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
  mode: VoiceBarsMode;
  level?: number;
  size?: number;
  className?: string;
}

/** Mirrors the five-bar compositor-only meter used by the desktop app and overlay. */
const BAR_FLOORS = [0.34, 0.5, 0.66, 0.5, 0.34] as const;

export function VoiceBars({ mode, level = 0, size = 48, className = "" }: VoiceBarsProps) {
  const normalized = Math.min(1, Math.max(0, Number.isFinite(level) ? level : 0));
  const live = mode === "recording" || mode === "speaking";
  const active = live ? normalized : 0;

  return (
    <span
      className={`gc-voice-bars gc-voice-bars--${mode} ${className}`}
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
            className="gc-voice-bars__bar"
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
