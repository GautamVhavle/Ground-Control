/**
 * SavingsCalculator: interactive estimate of hours and money saved by speaking
 * instead of typing. Two inputs drive the numbers; all results update live.
 */
import { motion } from "framer-motion";
import { useMemo, useState } from "react";
import { Clock, DollarSign, Keyboard, Mic, TrendingUp, Zap } from "lucide-react";
import type { ReactNode } from "react";

import { defaultTransition, fadeUp } from "../../lib/animations";
import { AmbientGlow } from "../ui";

const WORKING_DAYS_PER_MONTH = 22;
const AVG_WPM = 40;
const SPEED_MULTIPLIER = 3; // speaking is ~3× faster than typing
const MIN_HOURS = 0.5;
const MAX_HOURS = 6;

/** Monthly savings calculator embedded in the landing page. */
export function SavingsCalculator() {
  const [hoursTyping, setHoursTyping] = useState(2);
  const [hourlyRate, setHourlyRate] = useState(50);

  const stats = useMemo(() => {
    const wordsPerDay = hoursTyping * AVG_WPM * 60;
    const hoursSpeaking = hoursTyping / SPEED_MULTIPLIER;
    const hoursSavedPerDay = hoursTyping - hoursSpeaking;
    const hoursSavedMonthly = hoursSavedPerDay * WORKING_DAYS_PER_MONTH;
    const hoursTypingMonthly = hoursTyping * WORKING_DAYS_PER_MONTH;
    const valueSavedMonthly = hoursSavedMonthly * hourlyRate;

    return {
      wordsPerDay: Math.round(wordsPerDay),
      hoursSpeaking: +hoursSpeaking.toFixed(1),
      hoursSavedPerDay: +hoursSavedPerDay.toFixed(1),
      hoursSavedMonthly: +hoursSavedMonthly.toFixed(0),
      hoursTypingMonthly: +hoursTypingMonthly.toFixed(0),
      valueSavedMonthly: +valueSavedMonthly.toFixed(0),
      timeBackPct: Math.round((hoursSavedMonthly / hoursTypingMonthly) * 100) || 0,
    };
  }, [hoursTyping, hourlyRate]);

  const sliderPct = ((hoursTyping - MIN_HOURS) / (MAX_HOURS - MIN_HOURS)) * 100;

  return (
    <section id="calculator" className="relative overflow-hidden py-20 sm:py-24">
      <AmbientGlow className="left-1/2 top-1/2 h-[34rem] w-[52rem] -translate-x-1/2 -translate-y-1/2" />

      <div className="relative mx-auto max-w-5xl px-6">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: "-80px" }}
          variants={fadeUp}
          transition={defaultTransition}
        >
          <div className="mb-12 flex items-center gap-3 border-t border-line pt-5">
            <span className="font-mono text-[11px] tracking-[0.18em] text-accent">08</span>
            <span className="h-px w-5 bg-line-strong" aria-hidden="true" />
            <span className="font-mono text-[11px] font-medium uppercase tracking-[0.18em] text-zinc-500">
              Time is money
            </span>
            <span className="ml-auto hidden font-mono text-[11px] uppercase tracking-[0.14em] text-zinc-400 sm:block">
              Interactive
            </span>
          </div>

          <div className="mb-12 grid gap-6 lg:grid-cols-[1.1fr_0.9fr] lg:items-end">
            <h2 className="max-w-2xl font-display text-[2.35rem] font-semibold leading-[1.04] tracking-[-0.04em] text-ink sm:text-5xl md:text-[3.35rem]">
              Speaking is 3× faster. See what that adds up to.
            </h2>
            <p className="max-w-md text-base leading-relaxed text-zinc-600 lg:pb-2">
              Move the two inputs. We estimate the hours and money you get back every month by
              speaking instead of typing.
            </p>
          </div>

          <div className="overflow-hidden rounded-2xl border border-line bg-card shadow-[0_1px_2px_rgba(17,17,19,0.04),0_30px_70px_-40px_rgba(17,17,19,0.22)]">
            <div className="grid gap-8 p-6 sm:p-8 md:grid-cols-2 md:gap-10">
              {/* Slider: hours typing */}
              <div className="space-y-4">
                <div className="flex items-end justify-between gap-4">
                  <label
                    htmlFor="hours-typing"
                    className="flex items-center gap-2 text-sm text-zinc-600"
                  >
                    <Keyboard className="h-4 w-4 text-zinc-400" aria-hidden="true" />
                    Time spent typing each day
                  </label>
                  <div className="flex items-baseline gap-1.5">
                    <span className="font-display text-3xl font-semibold leading-none tracking-[-0.03em] text-ink">
                      {hoursTyping}
                    </span>
                    <span className="font-mono text-[11px] uppercase tracking-wider text-zinc-400">
                      hrs/day
                    </span>
                  </div>
                </div>

                <div className="relative py-2">
                  <div className="relative h-1.5 rounded-full bg-zinc-200">
                    <div
                      className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-accent to-cyan"
                      style={{ width: `${sliderPct}%` }}
                    />
                  </div>
                  <input
                    id="hours-typing"
                    type="range"
                    min={MIN_HOURS}
                    max={MAX_HOURS}
                    step="0.5"
                    value={hoursTyping}
                    onChange={(e) => setHoursTyping(parseFloat(e.target.value))}
                    className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                    aria-label="Hours spent typing per day"
                    aria-valuetext={`${hoursTyping} hours per day`}
                  />
                  <div
                    className="pointer-events-none absolute top-1/2 h-5 w-5 -translate-y-1/2 rounded-full border-2 border-accent bg-white shadow-[0_2px_8px_rgba(17,17,19,0.18)] transition-[left] duration-100"
                    style={{ left: `calc(${sliderPct}% - 10px)` }}
                    aria-hidden="true"
                  />
                </div>

                <div className="flex justify-between px-0.5 font-mono text-[10px] tracking-wide text-zinc-400">
                  <span>30 min</span>
                  <span>2 hrs</span>
                  <span>4 hrs</span>
                  <span>6 hrs</span>
                </div>

                <p className="text-xs leading-relaxed text-zinc-500">
                  That&apos;s roughly{" "}
                  <span className="font-medium text-zinc-700">
                    {stats.wordsPerDay.toLocaleString()} words
                  </span>{" "}
                  per day at ~40 WPM average typing speed.
                </p>
              </div>

              {/* Input: hourly rate */}
              <div className="space-y-4 md:border-l md:border-line md:pl-10">
                <label
                  htmlFor="hourly-rate"
                  className="flex items-center gap-2 text-sm text-zinc-600"
                >
                  <DollarSign className="h-4 w-4 text-zinc-400" aria-hidden="true" />
                  Your time is worth
                </label>
                <div className="relative max-w-[220px]">
                  <span
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 font-mono text-sm text-zinc-400"
                    aria-hidden="true"
                  >
                    $
                  </span>
                  <input
                    id="hourly-rate"
                    type="number"
                    min="1"
                    max="1000"
                    value={hourlyRate}
                    onChange={(e) => {
                      const val = parseFloat(e.target.value);
                      if (!Number.isNaN(val) && val >= 0 && val <= 10000) setHourlyRate(val);
                    }}
                    className="w-full rounded-xl border border-line bg-zinc-50 py-3 pl-8 pr-16 font-mono text-base text-ink transition-colors placeholder:text-zinc-400 focus:border-accent/50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-accent/25 [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                    aria-label="Hourly rate in US dollars"
                  />
                  <span
                    className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 font-mono text-xs text-zinc-400"
                    aria-hidden="true"
                  >
                    /hour
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-zinc-500">
                  A rough hourly cost of your working time. Used only for this estimate.
                </p>
              </div>
            </div>

            <div className="border-t border-line">
              <div className="grid grid-cols-2 gap-px bg-line sm:grid-cols-4">
                <ResultStat
                  icon={<Keyboard className="h-3.5 w-3.5" />}
                  value={`${stats.hoursTypingMonthly}`}
                  unit="hrs"
                  label="Monthly typing"
                />
                <ResultStat
                  icon={<Clock className="h-3.5 w-3.5" />}
                  value={`${stats.hoursSavedMonthly}`}
                  unit="hrs"
                  label="Hours saved"
                  tone="text-accent"
                />
                <ResultStat
                  icon={<TrendingUp className="h-3.5 w-3.5" />}
                  value={`${stats.timeBackPct}%`}
                  label="Time back"
                  tone="text-violet-700"
                />
                <ResultStat
                  icon={<Zap className="h-3.5 w-3.5" />}
                  value={`$${stats.valueSavedMonthly.toLocaleString()}`}
                  label="Value saved / mo"
                  tone="text-emerald-700"
                />
              </div>
            </div>

            <div className="p-6 pt-6 sm:p-8 sm:pt-7">
              <div className="rounded-xl border border-line bg-zinc-50/70 p-5">
                <p className="mb-4 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
                  Daily time comparison
                </p>

                <div className="space-y-4">
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-1.5 text-zinc-600">
                        <Keyboard className="h-3 w-3" aria-hidden="true" />
                        Typing
                      </span>
                      <span className="font-mono text-zinc-500">{hoursTyping} hrs</span>
                    </div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-zinc-200/80">
                      <motion.div
                        className="h-full rounded-full bg-zinc-400"
                        initial={false}
                        animate={{ width: `${(hoursTyping / MAX_HOURS) * 100}%` }}
                        transition={{ duration: 0.5, ease: "easeOut" }}
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-1.5 font-medium text-accent">
                        <Mic className="h-3 w-3" aria-hidden="true" />
                        Ground Control
                      </span>
                      <span className="font-mono text-accent/80">{stats.hoursSpeaking} hrs</span>
                    </div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-zinc-200/80">
                      <motion.div
                        className="h-full rounded-full bg-gradient-to-r from-accent to-cyan"
                        initial={false}
                        animate={{
                          width: `${(hoursTyping / SPEED_MULTIPLIER / MAX_HOURS) * 100}%`,
                        }}
                        transition={{ duration: 0.5, ease: "easeOut" }}
                      />
                    </div>
                  </div>
                </div>

                <div className="mt-5 flex items-start gap-2.5 border-t border-line pt-4">
                  <span
                    className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500"
                    aria-hidden="true"
                  />
                  <p className="text-xs leading-relaxed text-zinc-600">
                    You get back{" "}
                    <span className="font-semibold text-emerald-700">
                      {stats.hoursSavedPerDay} hours
                    </span>{" "}
                    every day - that&apos;s{" "}
                    <span className="font-medium text-zinc-800">
                      {stats.hoursSavedMonthly} hours a month
                    </span>
                    .
                  </p>
                </div>
              </div>

              <p className="mt-5 text-center font-mono text-[10px] leading-relaxed text-zinc-400">
                Based on average typing speed of 40 WPM · Speech-to-text at ~120 WPM effective · 22
                working days a month
              </p>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}

/* ── Result stat ──────────────────────────────────── */
function ResultStat({
  icon,
  value,
  unit,
  label,
  tone = "text-ink",
}: {
  icon: ReactNode;
  value: string;
  unit?: string;
  label: string;
  tone?: string;
}) {
  return (
    <div className="bg-card p-5 sm:p-6">
      <div className="mb-3 text-zinc-400">{icon}</div>
      <div className="flex items-baseline gap-1.5">
        <motion.span
          key={value}
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className={`font-display text-3xl font-semibold leading-none tracking-[-0.035em] sm:text-[2.1rem] ${tone}`}
        >
          {value}
        </motion.span>
        {unit && (
          <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
            {unit}
          </span>
        )}
      </div>
      <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-400">
        {label}
      </p>
    </div>
  );
}
