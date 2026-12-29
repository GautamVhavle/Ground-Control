/**
 * WithWithoutSection: the same working day with and without Ground Control.
 * A single switch flips every row so the difference is felt, not argued.
 */
import { AnimatePresence, motion } from "framer-motion";
import { Check, X } from "lucide-react";

import { SPEED_CLAIM } from "../../lib/messaging";
import { CARD_CLASS, SectionHeader } from "../ui";
import { useStoryboard } from "../demo/useStoryboard";

interface Row {
  topic: string;
  without: string;
  with: string;
}

const ROWS: readonly Row[] = [
  {
    topic: "Writing",
    without: "Typing every email, ticket and note by hand, about 40 words a minute.",
    with: "Speaking at around 120 words a minute, straight into any app.",
  },
  {
    topic: "Tone",
    without: "Rewriting the same message three times until it sounds right.",
    with: "Say it plainly once. A tone mode makes it professional or friendly.",
  },
  {
    topic: "Getting help",
    without: "Copying errors and documents into a browser tab and waiting.",
    with: "Hold the shortcut, ask out loud, hear the answer without switching windows.",
  },
  {
    topic: "Confidentiality",
    without: "Pasting internal text into web tools and hoping it is fine.",
    with: "Speech, voice and history never leave your Mac.",
  },
  {
    topic: "Wellbeing",
    without: "Hours at the keyboard, sore wrists by Friday.",
    with: "Lean back and talk. Your hands get a break.",
  },
];

const STEPS = [{ duration: 4500 }, { duration: 5500 }] as const;

const STATS = [
  { value: `${SPEED_CLAIM.multiplier}×`, label: "faster than typing" },
  { value: "0", label: "bytes of your speech uploaded" },
  { value: "Any", label: "app with a text box" },
] as const;

/** Before and after comparison of a working day. */
export function WithWithoutSection() {
  const { ref: sceneRef, ...board } = useStoryboard<HTMLDivElement>(STEPS);
  const withApp = board.index === 1;

  return (
    <section id="with-without" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-5xl px-6">
        <SectionHeader
          index="06"
          label="The difference"
          title="Same day. Less friction."
          subtitle="Flip the switch and see what changes."
        />

        <div ref={sceneRef} {...board.handlers}>
          <div className="mb-6 flex justify-center">
            <div
              role="radiogroup"
              aria-label="Compare a day"
              className="relative flex rounded-full border border-line bg-zinc-100 p-1"
            >
              {(["Without Ground Control", "With Ground Control"] as const).map((label, i) => {
                const active = board.index === i;
                return (
                  <button
                    key={label}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => board.jumpTo(i)}
                    className={`relative min-h-11 rounded-full px-5 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                      active ? "font-medium text-ink" : "text-zinc-500 hover:text-ink"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="with-without-pill"
                        className={`absolute inset-0 rounded-full border bg-white shadow-[0_1px_3px_rgba(17,17,19,0.1)] ${
                          i === 1 ? "border-emerald-200" : "border-amber-200"
                        }`}
                        transition={{ duration: board.reduced ? 0 : 0.25 }}
                      />
                    )}
                    <span className="relative">{label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <ul className={`${CARD_CLASS} divide-y divide-line overflow-hidden`}>
            {ROWS.map((row, i) => (
              <li
                key={row.topic}
                className="grid items-center gap-2 px-6 py-5 sm:grid-cols-[140px_1fr]"
              >
                <span className="font-mono text-[11px] font-medium uppercase tracking-[0.14em] text-zinc-400">
                  {row.topic}
                </span>
                <div className="relative min-h-[2.75rem] sm:min-h-6">
                  <AnimatePresence mode="wait" initial={false}>
                    <motion.p
                      key={withApp ? "with" : "without"}
                      initial={{ opacity: 0, x: board.reduced ? 0 : withApp ? 16 : -16 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: board.reduced ? 0 : withApp ? -16 : 16 }}
                      transition={{ duration: 0.25, delay: board.reduced ? 0 : i * 0.05 }}
                      className={`flex items-start gap-2.5 text-[15px] leading-relaxed ${
                        withApp ? "text-zinc-800" : "text-zinc-600"
                      }`}
                    >
                      {withApp ? (
                        <Check
                          className="mt-1 h-4 w-4 shrink-0 text-emerald-600"
                          aria-hidden="true"
                        />
                      ) : (
                        <X className="mt-1 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
                      )}
                      {withApp ? row.with : row.without}
                    </motion.p>
                  </AnimatePresence>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="mt-12 grid gap-8 border-t border-line pt-10 sm:grid-cols-3">
          {STATS.map((s) => (
            <div key={s.label} className="text-center">
              <div className="font-display text-5xl font-semibold leading-none tracking-[-0.045em] text-ink sm:text-[3.4rem]">
                {s.value}
              </div>
              <div className="mt-2.5 font-mono text-[11px] uppercase tracking-[0.12em] text-zinc-500">
                {s.label}
              </div>
            </div>
          ))}
        </div>
        <p className="mt-10 text-center text-sm text-zinc-500">
          Curious what that means for your team?{" "}
          <a
            href="#calculator"
            className="rounded font-medium text-accent underline decoration-accent/25 underline-offset-4 transition-colors hover:decoration-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            Work out the hours saved
          </a>
        </p>
      </div>
    </section>
  );
}
