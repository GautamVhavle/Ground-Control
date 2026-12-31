/**
 * Decorative page atmosphere: a drafting-paper grid, a fine paper grain and
 * restrained ambient light. No space, no neon - just depth on warm paper.
 */
import { useRef } from "react";
import type { MouseEvent, ReactNode } from "react";

/** Fixed paper grain plus a top-of-page grid that fades away as you scroll. */
export function SiteBackdrop() {
  return (
    <>
      <div
        aria-hidden="true"
        className="backdrop-grid pointer-events-none absolute inset-x-0 top-0 h-[1200px]"
      />
      <div aria-hidden="true" className="backdrop-grain pointer-events-none fixed inset-0" />
    </>
  );
}

interface AmbientGlowProps {
  /** Extra Tailwind classes for position and size. */
  className?: string;
  /** CSS background for the glow. Defaults to a soft indigo wash. */
  color?: string;
}

/** A single restrained radial light behind a section. */
export function AmbientGlow({
  className = "",
  color = "radial-gradient(closest-side, rgba(21,94,239,0.10), rgba(21,94,239,0.025) 55%, transparent)",
}: AmbientGlowProps) {
  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute rounded-full ${className}`}
      style={{ background: color }}
    />
  );
}

/** Props for {@link SpotlightCard}. */
export interface SpotlightCardProps {
  children: ReactNode;
  /** Extra wrapper classes, including rounding and borders. */
  className?: string;
  /** Spotlight colour shown under the pointer. */
  color?: string;
  /** Spotlight radius in pixels. */
  size?: number;
}

/**
 * Surface wrapper with a soft radial spotlight that follows the pointer.
 * Purely decorative; content sits above the glow.
 */
export function SpotlightCard({
  children,
  className = "",
  color = "rgba(21,94,239,0.07)",
  size = 360,
}: SpotlightCardProps) {
  const ref = useRef<HTMLDivElement>(null);

  const handleMove = (event: MouseEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.style.setProperty("--spot-x", `${event.clientX - rect.left}px`);
    el.style.setProperty("--spot-y", `${event.clientY - rect.top}px`);
  };

  return (
    <div ref={ref} onMouseMove={handleMove} className={`group/spot relative ${className}`}>
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-500 group-hover/spot:opacity-100"
        style={{
          background: `radial-gradient(${size}px circle at var(--spot-x, 50%) var(--spot-y, 50%), ${color}, transparent 65%)`,
        }}
      />
      <div className="relative h-full">{children}</div>
    </div>
  );
}
