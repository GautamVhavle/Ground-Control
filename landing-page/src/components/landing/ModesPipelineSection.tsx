/**
 * Modes: a dark-glass pipeline workbench floating on the light page. Controls,
 * materials, switches, and voice indicators follow the native desktop app.
 */
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import {
  ArrowRight,
  Check,
  History,
  Languages,
  Layers,
  LockKeyhole,
  MessageSquareText,
  Mic,
  Pause,
  Play,
  Sparkles,
  Volume2,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import type { CSSProperties } from "react";

import { SectionHeader } from "../ui";
import { VoiceBars } from "../demo/VoiceBars";
import { useStoryboard } from "../demo/useStoryboard";
import { PIPELINE_PRESETS, buildPipeline, translationAllowed } from "../../lib/pipelines";
import type { AiMode, NodeKind, PipelineConfig, PipelinePreset } from "../../lib/pipelines";

const STEPS = PIPELINE_PRESETS.map(() => ({ duration: 5200 }));

const KIND_STYLE: Record<NodeKind, { accent: string; soft: string }> = {
  input: { accent: "#64a8ff", soft: "rgba(10,132,255,0.11)" },
  context: { accent: "#a8b0bd", soft: "rgba(168,176,189,0.08)" },
  speech: { accent: "#30d158", soft: "rgba(48,209,88,0.08)" },
  ai: { accent: "#8e9cff", soft: "rgba(104,121,255,0.10)" },
  voice: { accent: "#ffd60a", soft: "rgba(255,214,10,0.075)" },
  output: { accent: "#64d2ff", soft: "rgba(100,210,255,0.08)" },
};

const KIND_ICON: Record<NodeKind, LucideIcon> = {
  input: Mic,
  context: MessageSquareText,
  speech: Sparkles,
  ai: Layers,
  voice: Volume2,
  output: ArrowRight,
};

const AI_OPTIONS: readonly { value: AiMode; label: string; isNew?: boolean }[] = [
  { value: "off", label: "Off" },
  { value: "cleanup", label: "Default polish" },
  { value: "tone", label: "Tone" },
  { value: "ask", label: "Ask AI" },
  { value: "voice", label: "Voice Agent", isNew: true },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#409cff] focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e0f13]";

function sampleFor(config: PipelineConfig): PipelinePreset {
  const translate = config.translate && translationAllowed(config.ai);
  return (
    PIPELINE_PRESETS.find(
      (preset) =>
        preset.config.ai === config.ai &&
        (preset.config.translate && translationAllowed(preset.config.ai)) === translate,
    ) ??
    PIPELINE_PRESETS.find((preset) => preset.config.ai === config.ai) ??
    PIPELINE_PRESETS[0]
  );
}

function AppDots() {
  return (
    <span className="flex items-center gap-[7px]" aria-hidden="true">
      <span className="h-[9px] w-[9px] rounded-full bg-[#ff5f57]" />
      <span className="h-[9px] w-[9px] rounded-full bg-[#febc2e]" />
      <span className="h-[9px] w-[9px] rounded-full bg-[#28c840]" />
    </span>
  );
}

function Switch({
  label,
  hint,
  icon: Icon,
  checked,
  disabled = false,
  onChange,
}: {
  label: string;
  hint: string;
  icon: LucideIcon;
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
      className={`group flex min-h-[56px] w-full items-center gap-3 rounded-[13px] border border-white/[0.065] bg-white/[0.025] px-3 text-left transition-colors hover:border-white/[0.11] hover:bg-white/[0.04] disabled:cursor-not-allowed disabled:opacity-35 ${FOCUS_RING}`}
    >
      <span
        className={`grid h-8 w-8 shrink-0 place-items-center rounded-[9px] transition-colors ${
          checked ? "bg-[#0a84ff] text-white shadow-[0_8px_18px_-10px_rgba(10,132,255,0.9)]" : "bg-white/[0.055] text-zinc-500"
        }`}
      >
        <Icon className="h-[15px] w-[15px]" aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[12px] font-medium text-zinc-100">{label}</span>
        <span className="mt-0.5 block truncate text-[10px] text-zinc-500">{hint}</span>
      </span>
      <span
        className={`relative inline-flex h-6 w-10 shrink-0 items-center rounded-full border transition-colors ${
          checked ? "border-[#0a84ff]/70 bg-[#0a84ff]" : "border-white/[0.09] bg-black/25"
        }`}
        aria-hidden="true"
      >
        <motion.span
          className="h-[18px] w-[18px] rounded-full bg-white shadow-[0_2px_5px_rgba(0,0,0,0.34)]"
          animate={{ x: checked ? 18 : 2 }}
          transition={{ type: "spring", bounce: 0, duration: 0.32 }}
        />
      </span>
    </button>
  );
}

function Connector({ active, vertical = false }: { active: boolean; vertical?: boolean }) {
  if (vertical) {
    return (
      <span className="flex h-7 items-center justify-center md:hidden" aria-hidden="true">
        <span className="relative flex h-full w-4 items-center justify-center">
          <span className="h-full w-px bg-white/[0.08]" />
          <motion.span
            className="absolute h-2 w-2 rounded-full bg-[#409cff]"
            animate={{ y: active ? [-7, 7] : 0, opacity: active ? [0.2, 1, 0.2] : 0.25 }}
            transition={{ duration: 1.15, repeat: active ? Infinity : 0, ease: "easeInOut" }}
          />
        </span>
      </span>
    );
  }

  return (
    <span className="hidden w-8 shrink-0 items-center justify-center md:flex" aria-hidden="true">
      <span className="relative flex h-4 w-full items-center justify-center">
        <span className="h-px w-full bg-white/[0.08]" />
        <motion.span
          className="absolute h-2 w-2 rounded-full bg-[#409cff]"
          animate={{ x: active ? [-9, 9] : 0, opacity: active ? [0.2, 1, 0.2] : 0.25 }}
          transition={{ duration: 1.15, repeat: active ? Infinity : 0, ease: "easeInOut" }}
        />
      </span>
    </span>
  );
}

/** Modes section: preset auto-cycle, native switches, and a live signal route. */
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
    const id = window.setInterval(() => setPulse((value) => value + 1), 620);
    return () => window.clearInterval(id);
  }, [board.reduced]);
  const activeNode = board.reduced ? -1 : pulse % (nodes.length + 1);

  const update = (patch: Partial<PipelineConfig>) => {
    setCustom({ index: board.index, config: { ...config, ...patch } });
    board.jumpTo(board.index);
  };

  return (
    <section id="modes" className="relative overflow-hidden bg-paper py-20 sm:py-28">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-6 h-[34rem] w-[70rem] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgba(10,132,255,0.095),transparent)]"
      />

      <div className="relative mx-auto max-w-7xl px-5 sm:px-7">
        <SectionHeader
          index="02"
          label="Modes"
          meta="Live pipeline workbench"
          title={
            <>
              One shortcut.{" "}
              <span className="editorial-italic font-normal text-accent">Many ways</span> to work.
            </>
          }
          subtitle="Plain dictation, polished writing, translation, quick answers or a spoken conversation. Shape the route and watch the pipeline change with it."
        />

        <div ref={sceneRef} {...board.handlers} className="relative">
          <div
            aria-hidden="true"
            className="absolute -inset-x-10 bottom-[-4rem] top-16 rounded-[4rem] bg-[#0a84ff]/10 blur-[85px]"
          />

          <div className="relative overflow-hidden rounded-[2.1rem] border border-white/[0.09] bg-[#0e0f13] p-1.5 shadow-[0_52px_110px_-46px_rgba(15,23,42,0.78),0_28px_65px_-42px_rgba(10,132,255,0.44),inset_0_1px_0_rgba(255,255,255,0.06)] sm:rounded-[2.4rem] sm:p-2">
            <div className="overflow-hidden rounded-[1.65rem] border border-white/[0.055] bg-[#111318] sm:rounded-[1.9rem]">
              <div className="flex min-h-[68px] items-center gap-4 border-b border-white/[0.06] px-4 sm:px-6">
                <div className="hidden sm:block">
                  <AppDots />
                </div>
                <span className="hidden h-5 w-px bg-white/[0.07] sm:block" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <h3 className="truncate text-[14px] font-semibold tracking-[-0.02em] text-[#f5f5f7] sm:text-[15px]">
                      Pipeline Studio
                    </h3>
                    <span className="rounded-full border border-[#30d158]/20 bg-[#30d158]/[0.075] px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.12em] text-[#6ee58c]">
                      Live
                    </span>
                  </div>
                  <p className="mt-0.5 hidden text-[10px] text-zinc-500 sm:block">
                    Native voice routing · changes are reflected in real time
                  </p>
                </div>
                <div className="hidden items-center gap-2 lg:flex">
                  <span className="flex items-center gap-1.5 rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5 font-mono text-[8px] uppercase tracking-[0.1em] text-zinc-400">
                    <LockKeyhole className="h-3 w-3 text-[#64d2ff]" aria-hidden="true" />
                    On this Mac
                  </span>
                  <span className="rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5 font-mono text-[8px] uppercase tracking-[0.1em] text-zinc-500">
                    {nodes.length} stages
                  </span>
                </div>
                <button
                  type="button"
                  onClick={board.togglePlay}
                  aria-label={board.playing ? "Pause the tour" : "Play the tour"}
                  className={`grid h-10 w-10 shrink-0 place-items-center rounded-full border border-white/[0.08] bg-white/[0.04] text-zinc-300 transition-colors hover:bg-white/[0.075] hover:text-white ${FOCUS_RING}`}
                >
                  {board.playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                </button>
              </div>

              <div className="border-b border-white/[0.06] bg-white/[0.012]">
                <div
                  role="tablist"
                  aria-label="Pipeline presets"
                  className="flex gap-1.5 overflow-x-auto px-3 py-3 sm:flex-wrap sm:overflow-visible sm:px-5"
                  style={{ scrollbarWidth: "none" }}
                >
                  {PIPELINE_PRESETS.map((item, index) => {
                    const active = index === board.index && !isCustom;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => {
                          setCustom(null);
                          board.jumpTo(index);
                        }}
                        className={`relative inline-flex min-h-9 shrink-0 items-center gap-2 rounded-full border px-3.5 text-[11px] font-medium transition-colors ${FOCUS_RING} ${
                          active
                            ? "border-[#0a84ff]/40 bg-[#0a84ff]/15 text-[#d7ebff] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                            : "border-white/[0.07] bg-white/[0.018] text-zinc-500 hover:border-white/[0.12] hover:bg-white/[0.04] hover:text-zinc-200"
                        }`}
                      >
                        {active && (
                          <motion.span
                            layoutId="pipeline-preset"
                            className="absolute inset-0 rounded-full bg-[#0a84ff]/10"
                            transition={{ type: "spring", bounce: 0, duration: 0.34 }}
                          />
                        )}
                        <span className="relative">{item.name}</span>
                        {item.isNew && (
                          <span className="relative rounded-full bg-[#0a84ff] px-1.5 py-0.5 text-[7px] font-bold uppercase tracking-[0.08em] text-white">
                            New
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid lg:grid-cols-[292px_minmax(0,1fr)]">
                <aside className="border-b border-white/[0.06] bg-white/[0.018] p-4 sm:p-5 lg:border-b-0 lg:border-r">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-mono text-[8px] font-medium uppercase tracking-[0.16em] text-zinc-500">
                        Configure
                      </p>
                      <h4 className="mt-1 text-[13px] font-semibold tracking-[-0.015em] text-zinc-100">
                        Shape your route
                      </h4>
                    </div>
                    <span className="grid h-8 w-8 place-items-center rounded-[10px] border border-white/[0.07] bg-white/[0.03] text-zinc-500">
                      <Layers className="h-4 w-4" aria-hidden="true" />
                    </span>
                  </div>

                  <fieldset className="mt-5">
                    <legend className="mb-2 font-mono text-[8px] uppercase tracking-[0.15em] text-zinc-500">
                      AI step
                    </legend>
                    <div className="grid grid-cols-2 gap-1.5">
                      {AI_OPTIONS.map((option, index) => {
                        const active = config.ai === option.value;
                        return (
                          <button
                            key={option.value}
                            type="button"
                            aria-pressed={active}
                            onClick={() => update({ ai: option.value })}
                            className={`relative min-h-10 rounded-[10px] border px-2.5 text-[10px] font-medium transition-colors ${FOCUS_RING} ${
                              index === AI_OPTIONS.length - 1 ? "col-span-2" : ""
                            } ${
                              active
                                ? "border-[#0a84ff]/40 bg-[#0a84ff]/15 text-[#d7ebff] shadow-[inset_0_1px_0_rgba(255,255,255,0.07)]"
                                : "border-white/[0.06] bg-white/[0.022] text-zinc-500 hover:border-white/[0.11] hover:bg-white/[0.045] hover:text-zinc-200"
                            }`}
                          >
                            {option.label}
                            {option.isNew && <span className="ml-1.5 text-[7px] font-bold text-[#64b5ff]">NEW</span>}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>

                  <div className="mt-5 space-y-1.5 border-t border-white/[0.06] pt-4">
                    <Switch
                      label="Translate"
                      hint={canTranslate ? "Into 30+ languages" : "Unavailable for this route"}
                      icon={Languages}
                      checked={config.translate && canTranslate}
                      disabled={!canTranslate}
                      onChange={(value) => update({ translate: value })}
                    />
                    <Switch
                      label="Auto-paste"
                      hint={isVoice ? "Voice answers out loud" : "Off keeps a copy only"}
                      icon={MessageSquareText}
                      checked={config.autoPaste && !isVoice}
                      disabled={isVoice}
                      onChange={(value) => update({ autoPaste: value })}
                    />
                    <Switch
                      label="Whisper mode"
                      hint="Boosts quiet speech"
                      icon={Volume2}
                      checked={config.whisper}
                      onChange={(value) => update({ whisper: value })}
                    />
                  </div>

                  <div className="mt-4 flex items-start gap-2 rounded-[12px] border border-[#0a84ff]/15 bg-[#0a84ff]/[0.055] p-3">
                    <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#64b5ff]" aria-hidden="true" />
                    <p className="text-[10px] leading-4 text-zinc-400">
                      Every switch rewires the route immediately. Nothing is sent anywhere.
                    </p>
                  </div>
                </aside>

                <div className="relative min-w-0 overflow-hidden p-4 sm:p-6">
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 opacity-[0.55]"
                    style={{
                      backgroundImage:
                        "linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px)",
                      backgroundSize: "38px 38px",
                      maskImage: "linear-gradient(to bottom, black, transparent 85%)",
                    }}
                  />

                  <div className="relative flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="font-mono text-[8px] font-medium uppercase tracking-[0.16em] text-zinc-500">
                        {isCustom ? "Your pipeline" : "Selected route"}
                      </p>
                      <AnimatePresence mode="wait">
                        <motion.h4
                          key={sample.id}
                          initial={{ opacity: 0, y: 4 }}
                          animate={{ opacity: 1, y: 0 }}
                          exit={{ opacity: 0, y: -4 }}
                          transition={{ duration: 0.2 }}
                          className="mt-1 text-[18px] font-semibold tracking-[-0.025em] text-white sm:text-xl"
                        >
                          {isCustom ? "Custom route" : preset.name}
                        </motion.h4>
                      </AnimatePresence>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1 font-mono text-[8px] uppercase tracking-[0.12em] text-zinc-500">
                        {nodes.length} steps
                      </span>
                      <span className="flex items-center gap-1.5 rounded-full border border-[#30d158]/20 bg-[#30d158]/[0.07] px-2.5 py-1 font-mono text-[8px] uppercase tracking-[0.12em] text-[#6ee58c]">
                        <span className="h-1.5 w-1.5 rounded-full bg-[#30d158] shadow-[0_0_7px_rgba(48,209,88,0.7)]" />
                        Ready
                      </span>
                    </div>
                  </div>

                  <LayoutGroup>
                    <ol
                      aria-label="Pipeline steps"
                      className="relative mt-7 flex flex-col md:flex-row md:items-stretch"
                    >
                      <AnimatePresence initial={false} mode="popLayout">
                        {nodes.map((node, index) => {
                          const style = KIND_STYLE[node.kind];
                          const Icon = KIND_ICON[node.kind];
                          const lit = index === activeNode;
                          const nodeStyle = {
                            "--node-accent": style.accent,
                            borderColor: lit ? `${style.accent}66` : "rgba(255,255,255,0.075)",
                            background: lit
                              ? `linear-gradient(145deg, ${style.soft}, rgba(255,255,255,0.028))`
                              : "rgba(255,255,255,0.027)",
                            boxShadow: lit
                              ? `inset 0 1px 0 rgba(255,255,255,0.07), 0 0 0 1px ${style.accent}12, 0 16px 36px -28px ${style.accent}`
                              : "inset 0 1px 0 rgba(255,255,255,0.035)",
                          } as CSSProperties;

                          return (
                            <motion.li
                              key={node.id}
                              layout
                              initial={{ opacity: 0, scale: 0.94, y: 6 }}
                              animate={{ opacity: 1, scale: 1, y: 0 }}
                              exit={{ opacity: 0, scale: 0.94, y: -4 }}
                              transition={{ type: "spring", bounce: 0, duration: 0.4 }}
                              className="flex min-w-0 flex-col md:flex-1 md:flex-row md:items-stretch"
                            >
                              <div
                                className="relative flex min-h-[112px] w-full min-w-0 flex-1 flex-col justify-between overflow-hidden rounded-[15px] border p-3.5 transition-[border-color,background,box-shadow] duration-300"
                                style={nodeStyle}
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <span
                                    className="grid h-7 w-7 place-items-center rounded-[8px]"
                                    style={{ background: style.soft, color: style.accent }}
                                  >
                                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                                  </span>
                                  <span className="font-mono text-[8px] tracking-[0.12em] text-zinc-600">
                                    {String(index + 1).padStart(2, "0")}
                                  </span>
                                </div>
                                <div className="mt-4">
                                  <div className="flex items-center gap-1.5">
                                    <p
                                      className="text-[11px] font-semibold tracking-[-0.01em] sm:text-[12px]"
                                      style={{ color: lit ? "#ffffff" : "#e4e4e7" }}
                                    >
                                      {node.label}
                                    </p>
                                    {node.badge && (
                                      <span className="rounded bg-white/10 px-1 py-0.5 font-mono text-[7px] uppercase text-zinc-300">
                                        {node.badge}
                                      </span>
                                    )}
                                  </div>
                                  <p className="mt-1 text-[9px] leading-4 text-zinc-500">{node.detail}</p>
                                </div>
                                <motion.span
                                  aria-hidden="true"
                                  className="absolute inset-x-3 bottom-0 h-[2px] origin-left rounded-full"
                                  style={{ background: style.accent }}
                                  animate={{ scaleX: lit ? 1 : 0, opacity: lit ? 0.95 : 0 }}
                                  transition={{ duration: 0.32 }}
                                />
                              </div>
                              {index < nodes.length - 1 && (
                                <>
                                  <Connector active={lit} vertical />
                                  <Connector active={lit} />
                                </>
                              )}
                            </motion.li>
                          );
                        })}
                      </AnimatePresence>
                    </ol>
                  </LayoutGroup>

                  <div className="relative mt-7 border-t border-white/[0.06] pt-5">
                    <div className="mb-3 flex items-center justify-between gap-3">
                      <p className="font-mono text-[8px] font-medium uppercase tracking-[0.16em] text-zinc-500">
                        Signal preview
                      </p>
                      <span className="flex items-center gap-1.5 text-[9px] text-zinc-500">
                        <History className="h-3 w-3" aria-hidden="true" />
                        Saved to local history
                      </span>
                    </div>

                    <AnimatePresence mode="wait">
                      <motion.div
                        key={sample.id}
                        initial={{ opacity: 0, y: 7 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -5 }}
                        transition={{ type: "spring", bounce: 0, duration: 0.36 }}
                        className="grid gap-2.5 md:grid-cols-2"
                      >
                        <div className="relative overflow-hidden rounded-[15px] border border-white/[0.07] bg-black/20 p-4">
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-[8px] uppercase tracking-[0.15em] text-zinc-500">
                              You say
                            </span>
                            <VoiceBars
                              mode={config.ai === "ask" || config.ai === "voice" ? "recording" : "idle"}
                              level={0.55}
                              size={24}
                            />
                          </div>
                          <p className="mt-3 min-h-12 text-[12px] leading-5 text-zinc-400 sm:text-[13px]">
                            “{sample.input}”
                          </p>
                        </div>
                        <div className="relative overflow-hidden rounded-[15px] border border-[#0a84ff]/20 bg-[#0a84ff]/[0.065] p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.045)]">
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-[8px] uppercase tracking-[0.15em] text-[#64b5ff]">
                              {isVoice ? "You hear" : "You get"}
                            </span>
                            <span className="flex items-center gap-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-[#64b5ff]/70">
                              <Check className="h-3 w-3" aria-hidden="true" />
                              {isVoice ? "Kokoro" : config.autoPaste ? "Auto-paste" : "Copied"}
                            </span>
                          </div>
                          <p className="mt-3 min-h-12 whitespace-pre-line text-[12px] leading-5 text-[#eaf4ff] sm:text-[13px]">
                            {sample.output}
                          </p>
                        </div>
                      </motion.div>
                    </AnimatePresence>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="mt-6 flex items-center justify-center gap-1.5" aria-hidden="true">
            {PIPELINE_PRESETS.map((item, index) => (
              <span
                key={item.id}
                className={`h-1.5 rounded-full transition-all duration-300 ${
                  index === board.index ? "w-5 bg-accent" : "w-1.5 bg-zinc-300"
                }`}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
