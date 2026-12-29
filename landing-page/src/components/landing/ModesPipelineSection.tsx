/**
 * ModesPipelineSection: shows every valid pipeline the app can run.
 * Cycles through presets on its own; visitors can flip switches to build their own.
 */
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { ArrowRight, History, Pause, Play } from "lucide-react";
import { useEffect, useState } from "react";

import { PIPELINE_PRESETS, buildPipeline, translationAllowed } from "../../lib/pipelines";
import type { AiMode, NodeKind, PipelineConfig, PipelinePreset } from "../../lib/pipelines";
import { CARD_CLASS, SectionHeader } from "../ui";
import { useStoryboard } from "../demo/useStoryboard";

const STEPS = PIPELINE_PRESETS.map(() => ({ duration: 5000 }));

const KIND_STYLE: Record<NodeKind, { ring: string; text: string; glow: string }> = {
  input: {
    ring: "border-blue-200 bg-blue-50/60",
    text: "text-blue-700",
    glow: "shadow-[0_0_0_3px_rgba(59,130,246,0.14)]",
  },
  context: {
    ring: "border-zinc-300 bg-zinc-50",
    text: "text-zinc-700",
    glow: "shadow-[0_0_0_3px_rgba(24,24,27,0.10)]",
  },
  speech: {
    ring: "border-emerald-200 bg-emerald-50/60",
    text: "text-emerald-700",
    glow: "shadow-[0_0_0_3px_rgba(5,150,105,0.14)]",
  },
  ai: {
    ring: "border-violet-200 bg-violet-50/60",
    text: "text-violet-700",
    glow: "shadow-[0_0_0_3px_rgba(124,58,237,0.14)]",
  },
  voice: {
    ring: "border-amber-200 bg-amber-50/60",
    text: "text-amber-700",
    glow: "shadow-[0_0_0_3px_rgba(217,119,6,0.14)]",
  },
  output: {
    ring: "border-cyan-200 bg-cyan-50/60",
    text: "text-cyan-700",
    glow: "shadow-[0_0_0_3px_rgba(8,145,178,0.14)]",
  },
};

const FOCUS_RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent";

const AI_OPTIONS: readonly { value: AiMode; label: string; isNew?: boolean }[] = [
  { value: "off", label: "Off" },
  { value: "cleanup", label: "Clean up" },
  { value: "tone", label: "Tone" },
  { value: "ask", label: "Ask AI" },
  { value: "voice", label: "Voice", isNew: true },
];

function sampleFor(config: PipelineConfig): PipelinePreset {
  const translate = config.translate && translationAllowed(config.ai);
  return (
    PIPELINE_PRESETS.find(
      (p) =>
        p.config.ai === config.ai &&
        (p.config.translate && translationAllowed(p.config.ai)) === translate,
    ) ??
    PIPELINE_PRESETS.find((p) => p.config.ai === config.ai) ??
    PIPELINE_PRESETS[0]
  );
}

function Switch({
  label,
  hint,
  checked,
  disabled = false,
  onChange,
}: {
  label: string;
  hint: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`flex min-h-11 w-full items-center justify-between gap-4 rounded-lg px-1 text-left ${FOCUS_RING} disabled:cursor-not-allowed disabled:opacity-40`}
    >
      <span>
        <span className="block text-sm font-medium text-ink">{label}</span>
        <span className="block text-xs text-zinc-500">{hint}</span>
      </span>
      <span
        className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors ${
          checked ? "border-accent bg-accent" : "border-line-strong bg-zinc-100"
        }`}
        aria-hidden="true"
      >
        <motion.span
          className="h-4 w-4 rounded-full bg-white shadow-[0_1px_2px_rgba(17,17,19,0.25)]"
          animate={{ x: checked ? 22 : 4 }}
          transition={{ type: "spring", stiffness: 500, damping: 32 }}
        />
      </span>
    </button>
  );
}

/** Modes section: preset auto-cycle, switch panel and a live pipeline diagram. */
export function ModesPipelineSection() {
  const { ref: sceneRef, ...board } = useStoryboard<HTMLDivElement>(STEPS);
  const [custom, setCustom] = useState<{ index: number; config: PipelineConfig } | null>(null);
  const preset = PIPELINE_PRESETS[board.index];
  const isCustom = custom !== null && custom.index === board.index;
  const config = isCustom ? custom.config : preset.config;
  const nodes = buildPipeline(config);
  const sample = isCustom ? sampleFor(config) : preset;
  const canTranslate = translationAllowed(config.ai);
  const isVoice = config.ai === "voice";

  const [pulse, setPulse] = useState(0);
  useEffect(() => {
    if (board.reduced) return;
    const id = window.setInterval(() => setPulse((p) => p + 1), 650);
    return () => window.clearInterval(id);
  }, [board.reduced]);
  const activeNode = board.reduced ? -1 : pulse % (nodes.length + 1);

  const update = (patch: Partial<PipelineConfig>) => {
    setCustom({ index: board.index, config: { ...config, ...patch } });
    board.jumpTo(board.index);
  };

  return (
    <section id="modes" className="relative py-20 sm:py-24">
      <div className="mx-auto max-w-6xl px-6">
        <SectionHeader
          index="03"
          label="Modes"
          meta="Live pipeline"
          title="One shortcut. Many ways to work."
          subtitle="Plain dictation, polished writing, translation, quick answers or a spoken conversation. Pick a mode and the pipeline changes with it."
        />

        <div ref={sceneRef} {...board.handlers} className="space-y-6">
          <div className="flex flex-wrap items-center justify-center gap-2">
            <div
              role="tablist"
              aria-label="Pipeline presets"
              className="flex flex-wrap justify-center gap-2"
            >
              {PIPELINE_PRESETS.map((p, i) => {
                const active = i === board.index && !isCustom;
                return (
                  <button
                    key={p.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => {
                      setCustom(null);
                      board.jumpTo(i);
                    }}
                    className={`relative inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm font-medium transition-all ${FOCUS_RING} ${
                      active
                        ? "border-ink/15 bg-ink text-white shadow-[0_4px_10px_-4px_rgba(17,17,19,0.4)]"
                        : "border-line bg-white text-zinc-600 shadow-[0_1px_2px_rgba(17,17,19,0.04)] hover:border-line-strong hover:text-ink"
                    }`}
                  >
                    {p.name}
                    {p.isNew && (
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                          active ? "bg-white/15 text-white" : "bg-accent-soft text-accent"
                        }`}
                      >
                        New
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            <button
              type="button"
              onClick={board.togglePlay}
              aria-label={board.playing ? "Pause the tour" : "Play the tour"}
              className={`inline-flex h-11 w-11 items-center justify-center rounded-full border border-line bg-white text-zinc-600 shadow-[0_1px_2px_rgba(17,17,19,0.04)] transition-colors hover:border-line-strong hover:text-ink ${FOCUS_RING}`}
            >
              {board.playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            </button>
          </div>

          <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
            <div className={`${CARD_CLASS} space-y-4 p-5`}>
              <fieldset>
                <legend className="mb-2 font-mono text-[10px] uppercase tracking-[0.16em] text-zinc-400">
                  AI step
                </legend>
                <div className="grid grid-cols-3 gap-1.5">
                  {AI_OPTIONS.map((o) => (
                    <button
                      key={o.value}
                      type="button"
                      aria-pressed={config.ai === o.value}
                      onClick={() => update({ ai: o.value })}
                      className={`min-h-11 rounded-lg border px-2 text-xs font-medium transition-colors ${FOCUS_RING} ${
                        config.ai === o.value
                          ? "border-accent/40 bg-accent-soft text-ink"
                          : "border-line bg-white text-zinc-600 hover:border-line-strong hover:text-ink"
                      }`}
                    >
                      {o.label}
                      {o.isNew && <span className="ml-1 text-[9px] font-bold text-accent">NEW</span>}
                    </button>
                  ))}
                </div>
              </fieldset>
              <div className="space-y-1 border-t border-line pt-3">
                <Switch
                  label="Translate"
                  hint={canTranslate ? "Into 30+ languages" : "Not used with Ask AI or Voice"}
                  checked={config.translate && canTranslate}
                  disabled={!canTranslate}
                  onChange={(v) => update({ translate: v })}
                />
                <Switch
                  label="Auto-paste"
                  hint={isVoice ? "Voice answers out loud" : "Off means copy only"}
                  checked={config.autoPaste && !isVoice}
                  disabled={isVoice}
                  onChange={(v) => update({ autoPaste: v })}
                />
                <Switch
                  label="Whisper mode"
                  hint="Boosts quiet speech"
                  checked={config.whisper}
                  onChange={(v) => update({ whisper: v })}
                />
              </div>
            </div>

            <div className={`${CARD_CLASS} flex flex-col gap-6 p-6`}>
              <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-[0.12em] text-zinc-400">
                <span>{isCustom ? "Your pipeline" : preset.name}</span>
                <span>{nodes.length} steps</span>
              </div>

              <LayoutGroup>
                <ol
                  aria-label="Pipeline steps"
                  className="flex flex-col items-stretch gap-2 md:flex-row md:items-stretch"
                >
                  <AnimatePresence initial={false} mode="popLayout">
                    {nodes.map((node, i) => {
                      const style = KIND_STYLE[node.kind];
                      const lit = i === activeNode;
                      return (
                        <motion.li
                          key={node.id}
                          layout
                          initial={{ opacity: 0, scale: 0.85 }}
                          animate={{ opacity: 1, scale: 1 }}
                          exit={{ opacity: 0, scale: 0.85 }}
                          transition={{ duration: 0.25 }}
                          className="flex items-center gap-2 md:min-w-0 md:flex-1"
                        >
                          <div
                            className={`relative h-full w-full min-w-0 rounded-xl border px-3 py-2.5 transition-shadow duration-300 ${style.ring} ${lit ? style.glow : ""}`}
                          >
                            <div className={`text-sm font-semibold ${style.text}`}>
                              {node.label}
                              {node.badge && (
                                <span className="ml-1.5 rounded bg-white px-1 py-0.5 text-[9px] uppercase text-zinc-600 shadow-[0_1px_2px_rgba(17,17,19,0.08)]">
                                  {node.badge}
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] leading-snug text-zinc-600">
                              {node.detail}
                            </div>
                          </div>
                          {i < nodes.length - 1 && (
                            <ArrowRight
                              className="hidden h-4 w-4 shrink-0 text-zinc-300 md:block"
                              aria-hidden="true"
                            />
                          )}
                        </motion.li>
                      );
                    })}
                  </AnimatePresence>
                </ol>
              </LayoutGroup>

              <div className="flex items-center gap-2 text-xs text-zinc-500">
                <History className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="border-b border-dashed border-line-strong pb-0.5">
                  Every result is also saved to History, on this Mac only.
                </span>
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  key={sample.id}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.25 }}
                  className="grid gap-3 sm:grid-cols-2"
                >
                  <div className="rounded-xl border border-line bg-zinc-50 p-4">
                    <div className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-zinc-400">
                      You say
                    </div>
                    <p className="text-sm italic text-zinc-600">“{sample.input}”</p>
                  </div>
                  <div className="rounded-xl border border-accent/20 bg-accent-soft/70 p-4">
                    <div className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-accent">
                      {isVoice ? "You hear" : "You get"}
                    </div>
                    <p className="whitespace-pre-line text-sm text-ink">{sample.output}</p>
                  </div>
                </motion.div>
              </AnimatePresence>
            </div>
          </div>

          <div className="flex justify-center gap-1.5" aria-hidden="true">
            {PIPELINE_PRESETS.map((p, i) => (
              <span
                key={p.id}
                className={`h-1.5 w-1.5 rounded-full transition-[transform,background-color] duration-300 ${
                  i === board.index ? "scale-125 bg-ink" : "bg-zinc-300"
                }`}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
