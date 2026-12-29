/**
 * Keycap: a keyboard key (or chord) that can render in a pressed state.
 * Supports a dark tone (product screenshots, slides) and a light tone (paper cards).
 */
import { motion } from "framer-motion";

/** Surface the keycap sits on. */
export type KeycapTone = "dark" | "light";

/** Props for {@link Keycap}. */
export interface KeycapProps {
  /** Key labels, rendered as a chord joined by "+". */
  keys: readonly string[];
  /** Show the keys pressed down and glowing. */
  pressed?: boolean;
  /** Visual size. */
  size?: "sm" | "md" | "lg";
  /** Surface tone. Defaults to dark. */
  tone?: KeycapTone;
  /** Extra wrapper classes. */
  className?: string;
}

const SIZES: Record<NonNullable<KeycapProps["size"]>, string> = {
  sm: "h-6 min-w-6 px-1.5 text-[10px]",
  md: "h-8 min-w-8 px-2.5 text-xs",
  lg: "h-12 min-w-12 px-4 text-base",
};

const TONE_CLASS: Record<KeycapTone, { plus: string; pressed: string; idle: string }> = {
  dark: {
    plus: "text-white/25",
    pressed:
      "border-[#3B82F6]/60 bg-[#3B82F6]/15 text-white shadow-[0_0_18px_rgba(59,130,246,0.45)]",
    idle: "border-white/15 bg-white/[0.04] text-white/70 shadow-[0_2px_0_rgba(255,255,255,0.08)]",
  },
  light: {
    plus: "text-zinc-400",
    pressed: "border-accent/50 bg-accent-soft text-ink shadow-[0_2px_0_rgba(79,70,229,0.18)]",
    idle: "border-line-strong bg-white text-zinc-700 shadow-[0_2px_0_#e4e4e7]",
  },
};

/** A keyboard chord such as Option. */
export function Keycap({
  keys,
  pressed = false,
  size = "md",
  tone = "dark",
  className = "",
}: KeycapProps) {
  const styles = TONE_CLASS[tone];
  return (
    <span className={`inline-flex items-center gap-1.5 ${className}`}>
      {keys.map((key, i) => (
        <span key={key} className="inline-flex items-center gap-1.5">
          {i > 0 && <span className={`text-xs ${styles.plus}`}>+</span>}
          <motion.kbd
            animate={{ y: pressed ? 2 : 0, scale: pressed ? 0.96 : 1 }}
            transition={{ duration: 0.12, ease: "easeOut" }}
            className={`inline-flex items-center justify-center rounded-md border font-mono font-semibold ${SIZES[size]} ${
              pressed ? styles.pressed : styles.idle
            }`}
          >
            {key}
          </motion.kbd>
        </span>
      ))}
    </span>
  );
}
