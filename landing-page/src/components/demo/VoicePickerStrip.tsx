/**
 * VoicePickerStrip: a row of selectable voice chips, a taste of the 41 Kokoro voices.
 */
import { motion } from "framer-motion";

/** A voice shown in the strip. */
export interface VoiceOption {
  /** Display name, e.g. "Heart". */
  name: string;
  /** Accent / gender hint, e.g. "US · F". */
  hint: string;
}

/** Surface the strip sits on. */
export type VoicePickerTone = "dark" | "light";

/** Props for {@link VoicePickerStrip}. */
export interface VoicePickerStripProps {
  /** Voices to show. */
  voices: readonly VoiceOption[];
  /** Currently selected voice name. */
  selected: string;
  /** Called when a chip is chosen. */
  onSelect: (name: string) => void;
  /** Surface tone. Defaults to dark. */
  tone?: VoicePickerTone;
  /** Extra classes. */
  className?: string;
}

/** Interactive voice chips with a shared selection highlight. */
export function VoicePickerStrip({
  voices,
  selected,
  onSelect,
  tone = "dark",
  className = "",
}: VoicePickerStripProps) {
  const activeText = tone === "dark" ? "text-white" : "text-ink";
  const idleText =
    tone === "dark" ? "text-white/50 hover:text-white/80" : "text-zinc-500 hover:text-ink";
  const activePill =
    tone === "dark"
      ? "border-[#00d4ff]/40 bg-[#00d4ff]/10"
      : "border-accent/30 bg-accent-soft";
  const hintText = tone === "dark" ? "text-white/30" : "text-zinc-400";

  return (
    <div role="radiogroup" aria-label="Voice" className={`flex flex-wrap gap-1.5 ${className}`}>
      {voices.map((v) => {
        const active = v.name === selected;
        return (
          <button
            key={v.name}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onSelect(v.name)}
            className={`relative min-h-[36px] rounded-full px-3 py-1.5 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4f46e5] ${
              active ? activeText : idleText
            }`}
          >
            {active && (
              <motion.span
                layoutId={`voice-picker-active-${tone}`}
                className={`absolute inset-0 rounded-full border ${activePill}`}
                transition={{ duration: 0.2, ease: "easeInOut" }}
              />
            )}
            <span className="relative">
              {v.name} <span className={`font-mono text-[10px] ${hintText}`}>{v.hint}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
