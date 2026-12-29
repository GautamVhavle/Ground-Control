/**
 * DayAtWorkSection: one working day, six moments. Each shows the bottleneck,
 * what changes with Ground Control and the outcome. Auto-advances while in view.
 */
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, CircleAlert, Sparkles, Trophy } from "lucide-react";

import { DAY_AT_WORK } from "../../lib/useCases";
import type { Audience } from "../../lib/useCases";
import { CARD_CLASS, SectionHeader } from "../ui";
import { useStoryboard } from "../demo/useStoryboard";

const STEPS = DAY_AT_WORK.map(() => ({ duration: 6500 }));

const AUDIENCE_STYLE: Record<Audience, string> = {
  Everyone: "border-emerald-200 bg-emerald-50 text-emerald-700",
  Leadership: "border-violet-200 bg-violet-50 text-violet-700",
  Engineering: "border-blue-200 bg-blue-50 text-blue-700",
};

/** Use cases told as a timeline of a typical working day. */
export function DayAtWorkSection() {
  const { ref: sceneRef, ...board } = useStoryboard<HTMLDivElement>(STEPS);
  const moment = DAY_AT_WORK[board.index];

  return (
    <section id="use-cases" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-6xl px-6">
        <SectionHeader
          index="04"
          label="A day at work"
          meta="Six moments"
          title="Where the hours actually go, and how you get them back."
          subtitle="Managers, office teams and engineers lose time in the same places: typing, retyping and switching tools. Here is one ordinary day."
        />

        <div ref={sceneRef} {...board.handlers} className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <ol role="tablist" aria-label="Moments of the day" className="relative space-y-1">
            <span
              className="absolute bottom-3 left-[27px] top-3 w-px bg-line"
              aria-hidden="true"
            />
            {DAY_AT_WORK.map((m, i) => {
              const active = i === board.index;
              return (
                <li key={m.id}>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={active}
                    aria-controls="use-case-panel"
                    onClick={() => board.jumpTo(i)}
                    className="relative flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                  >
                    {active && (
                      <motion.span
                        layoutId="day-active"
                        className="absolute inset-0 rounded-xl border border-line bg-white shadow-[0_1px_2px_rgba(17,17,19,0.05)]"
                        transition={{ duration: board.reduced ? 0 : 0.25 }}
                      />
                    )}
                    <span
                      className={`relative z-10 h-2.5 w-2.5 shrink-0 rounded-full border-2 ${
                        active
                          ? "border-accent bg-accent"
                          : "border-line-strong bg-paper"
                      }`}
                      aria-hidden="true"
                    />
                    <span className="relative z-10 font-mono text-xs text-zinc-400">{m.time}</span>
                    <span
                      className={`relative z-10 text-sm ${
                        active ? "font-medium text-ink" : "text-zinc-600"
                      }`}
                    >
                      {m.title}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>

          <div
            id="use-case-panel"
            role="tabpanel"
            aria-live="polite"
            className={`${CARD_CLASS} p-6 md:p-8`}
          >
            <AnimatePresence mode="wait">
              <motion.div
                key={moment.id}
                initial={{ opacity: 0, y: board.reduced ? 0 : 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: board.reduced ? 0 : -10 }}
                transition={{ duration: 0.3 }}
              >
                <div className="mb-6 flex flex-wrap items-center gap-x-3 gap-y-2">
                  <span className="font-mono text-xs tracking-[0.08em] text-zinc-400">
                    {moment.time}
                  </span>
                  <h3 className="font-display text-2xl font-semibold tracking-[-0.03em] text-ink md:text-[1.75rem]">
                    {moment.title}
                  </h3>
                  <span
                    className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${AUDIENCE_STYLE[moment.audience]}`}
                  >
                    {moment.audience}
                  </span>
                </div>

                <div className="grid gap-3 md:grid-cols-[1fr_auto_1fr_auto_1fr] md:items-stretch">
                  <div className="rounded-xl border border-amber-200/80 bg-amber-50/60 p-4">
                    <div className="mb-2 flex items-center gap-2 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-amber-700">
                      <CircleAlert className="h-3.5 w-3.5" aria-hidden="true" /> Today
                    </div>
                    <p className="text-sm leading-relaxed text-zinc-700">{moment.bottleneck}</p>
                  </div>
                  <ArrowRight
                    className="hidden h-4 w-4 self-center text-zinc-300 md:block"
                    aria-hidden="true"
                  />
                  <div className="rounded-xl border border-accent/20 bg-accent-soft/70 p-4">
                    <div className="mb-2 flex items-center gap-2 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-accent">
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> With Ground Control
                    </div>
                    <p className="text-sm leading-relaxed text-zinc-800">{moment.withApp}</p>
                    <span className="mt-3 inline-block rounded-md border border-line bg-white px-2 py-0.5 font-mono text-[11px] text-zinc-600">
                      {moment.mode}
                    </span>
                  </div>
                  <ArrowRight
                    className="hidden h-4 w-4 self-center text-zinc-300 md:block"
                    aria-hidden="true"
                  />
                  <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/60 p-4">
                    <div className="mb-2 flex items-center gap-2 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-emerald-700">
                      <Trophy className="h-3.5 w-3.5" aria-hidden="true" /> Outcome
                    </div>
                    <p className="text-sm font-medium leading-relaxed text-ink">
                      {moment.outcome}
                    </p>
                  </div>
                </div>
              </motion.div>
            </AnimatePresence>

            <div className="mt-8 h-0.5 overflow-hidden rounded-full bg-zinc-100" aria-hidden="true">
              {board.playing && !board.reduced && (
                <motion.div
                  key={`${moment.id}-progress`}
                  className="h-full origin-left bg-accent"
                  initial={{ scaleX: 0 }}
                  animate={{ scaleX: 1 }}
                  transition={{ duration: STEPS[board.index].duration / 1000, ease: "linear" }}
                />
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
