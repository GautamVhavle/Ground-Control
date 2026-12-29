/**
 * Visual tokens shared by every pitch deck slide.
 */

/** Accent colours used for per-topic colour coding across slides. */
export const ACCENTS = {
  blue: "#3B82F6",
  ice: "#00d4ff",
  ember: "#ff6b35",
  violet: "#a78bfa",
  mint: "#34d399",
  amber: "#f59e0b",
  pink: "#f472b6",
  teal: "#009999",
} as const;

export type AccentKey = keyof typeof ACCENTS;

/** Surface treatment shared by every card on the deck. */
export const DECK_CARD = "rounded-2xl border border-white/[0.07] bg-white/[0.02] backdrop-blur-sm";
