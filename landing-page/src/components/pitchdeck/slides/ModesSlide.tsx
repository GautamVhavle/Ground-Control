/**
 * Modes: one shortcut, every pipeline the app can run, cycling on its own.
 */
import { useEffect, useState } from "react";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { ArrowRight } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { ACCENTS, DECK_CARD } from "../tokens";
import { useStoryboard } from "../../demo/useStoryboard";
import { PIPELINE_PRESETS, buildPipeline } from "../../../lib/pipelines";
import type { NodeKind } from "../../../lib/pipelines";

const STEPS = PIPELINE_PRESETS.map(() => ({ duration: 4800 }));

const KIND_COLOR: Record<NodeKind, string> = {
  input: ACCENTS.ice,
  context: "#e4e4e7",
  speech: "#00ff88",
  ai: ACCENTS.violet,
  voice: ACCENTS.ember,
  output: ACCENTS.blue,
};

/** Slide 4: every valid pipeline, animated while nobody is touching it. */
export function ModesSlide() {
  const { ref, index, reduced, jumpTo } = useStoryboard<HTMLDivElement>(STEPS, {
    amount: 0.2,
    pauseOnInteraction: false,
  });
  const preset = PIPELINE_PRESETS[index];
  const nodes = buildPipeline(preset.config);
  const outputLines = preset.output.split("\n");

  const [pulse, setPulse] = useState(0);
  useEffect(() => {
    if (reduced) return;
    const id = window.setInterval(() => setPulse((p) => p + 1), 600);
    return () => window.clearInterval(id);
  }, [reduced]);
  const active = reduced ? -1 : pulse % (nodes.length + 1);

  const status = [
    { label: "AI", value: preset.config.ai === "off" ? "Off" : preset.config.ai, on: preset.config.ai !== "off" },
    { label: "Translate", value: preset.config.translate ? "On" : "Off", on: preset.config.translate },
    { label: "Auto-paste", value: preset.config.autoPaste ? "On" : "Copy only", on: preset.config.autoPaste },
    { label: "Whisper boost", value: preset.config.whisper ? "On" : "Off", on: preset.config.whisper },
  ];

  return (
    <SlideLayout
      kicker="Modes"
      accent="violet"
      title={
        <>
          One shortcut. <span className="font-serif italic">Many ways to work.</span>
        </>
      }
      subtitle="Plain dictation, polished writing, translation, quick answers or a spoken conversation. Switch a mode on and the pipeline reshapes itself."
    >
      <div ref={ref} className="flex w-full flex-col gap-5">
        <SlideItem>
          <div role="tablist" aria-label="Pipeline presets" className="flex flex-wrap justify-center gap-2">
            {PIPELINE_PRESETS.map((p, i) => {
              const selected = i === index;
              return (
                <button
                  key={p.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => jumpTo(i)}
                  className={`inline-flex items-center gap-2 rounded-full border px-4 py-1.5 text-[14px] transition-colors focus-visible:ring-2 focus-visible:ring-[#3B82F6] focus-visible:outline-none ${
                    selected
                      ? "border-white/25 bg-white/[0.09] text-white"
                      : "border-white/[0.06] text-white/45"
                  }`}
                >
                  {p.name}
                  {p.isNew && (
                    <span
                      className="rounded-full px-1.5 py-0.5 text-[10px] font-semibold tracking-wider uppercase"
                      style={{ background: `${ACCENTS.ember}26`, color: ACCENTS.ember }}
                    >
                      New
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </SlideItem>

        <SlideItem>
          <div className={`${DECK_CARD} flex h-[150px] items-center justify-center px-6`}>
            <LayoutGroup>
              <ol className="flex items-center gap-3">
                <AnimatePresence mode="popLayout" initial={false}>
                  {nodes.map((node, i) => {
                    const color = KIND_COLOR[node.kind];
                    const lit = i === active;
                    return (
                      <motion.li
                        key={node.id}
                        layout={!reduced}
                        initial={{ opacity: 0, scale: reduced ? 1 : 0.85 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: reduced ? 1 : 0.85 }}
                        transition={{ duration: 0.22, ease: "easeOut" }}
                        className="flex items-center gap-3"
                      >
                        <div
                          className="w-[168px] rounded-xl border bg-black/30 px-3.5 py-3 transition-shadow duration-300"
                          style={{
                            borderColor: `${color}66`,
                            boxShadow: lit ? `0 0 30px -6px ${color}` : "none",
                          }}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[15px] font-semibold" style={{ color }}>
                              {node.label}
                            </span>
                            {node.badge && (
                              <span className="rounded-full bg-white/[0.08] px-1.5 py-0.5 text-[9px] tracking-wider text-white/60 uppercase">
                                {node.badge}
                              </span>
                            )}
                          </div>
                          <p className="mt-1 text-[11.5px] leading-snug text-white/45">{node.detail}</p>
                        </div>
                        {i < nodes.length - 1 && <ArrowRight className="h-4 w-4 shrink-0 text-white/25" />}
                      </motion.li>
                    );
                  })}
                </AnimatePresence>
              </ol>
            </LayoutGroup>
          </div>
        </SlideItem>

        <SlideItem>
          <div className="grid grid-cols-2 gap-5">
            <div className={`${DECK_CARD} h-[132px] p-5`}>
              <p className="mb-2 font-mono text-[11px] tracking-[0.25em] uppercase" style={{ color: ACCENTS.ice }}>
                You say
              </p>
              <motion.p
                key={`in-${preset.id}`}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="text-[17px] leading-snug text-white/75 italic"
              >
                “{preset.input}”
              </motion.p>
            </div>
            <div className={`${DECK_CARD} h-[132px] p-5`}>
              <p className="mb-2 font-mono text-[11px] tracking-[0.25em] uppercase" style={{ color: ACCENTS.blue }}>
                {preset.config.ai === "voice" ? "You hear" : "You get"}
              </p>
              <motion.div
                key={`out-${preset.id}`}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="space-y-0.5 text-[17px] leading-snug text-white/90"
              >
                {outputLines.map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </motion.div>
            </div>
          </div>
        </SlideItem>

        <SlideItem>
          <div className="flex flex-wrap justify-center gap-2.5">
            {status.map((s) => (
              <span
                key={s.label}
                className="inline-flex items-center gap-2 rounded-full border border-white/[0.07] bg-white/[0.02] px-3.5 py-1 text-[12.5px] text-white/50"
              >
                <span
                  className="h-1.5 w-1.5 rounded-full"
                  style={{ background: s.on ? "#34d399" : "rgba(255,255,255,0.2)" }}
                />
                {s.label}
                <span className="text-white/80">{s.value}</span>
              </span>
            ))}
          </div>
        </SlideItem>
      </div>
    </SlideLayout>
  );
}
