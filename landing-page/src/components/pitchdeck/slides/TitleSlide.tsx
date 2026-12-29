/**
 * Opening slide - product identity, positioning, and headline metrics.
 */
import { motion } from "framer-motion";
import { Mic, ShieldCheck, Volume2 } from "lucide-react";
import { asset } from "../assets";
import { PRESENTER } from "../presenter";

const HEADLINE_STATS = [
  { icon: Mic, value: "3×", label: "Faster than typing", color: "#3B82F6" },
  { icon: ShieldCheck, value: "100%", label: "Speech on your Mac", color: "#00d4ff" },
  { icon: Volume2, value: "NEW", label: "It talks back", color: "#ff6b35" },
];

const rise = {
  hidden: { opacity: 0, y: 24 },
  visible: { opacity: 1, y: 0 },
};

/** Slide 1: title card. */
export function TitleSlide() {
  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{ visible: { transition: { staggerChildren: 0.09, delayChildren: 0.1 } } }}
      className="relative flex h-full w-full flex-col items-center justify-center px-14"
    >
      {/* Ambient wash */}
      <div className="pointer-events-none absolute top-[6%] left-1/2 h-[520px] w-[900px] -translate-x-1/2 rounded-full bg-[#3B82F6]/[0.07] blur-[160px]" />
      <div className="pointer-events-none absolute right-[12%] bottom-[8%] h-[320px] w-[420px] rounded-full bg-[#00d4ff]/[0.05] blur-[140px]" />

      <motion.img
        variants={rise}
        src={asset("logo.png")}
        alt=""
        className="relative h-[86px] w-[86px] rounded-[22px] shadow-2xl shadow-black/50"
      />

      <motion.h1
        variants={rise}
        className="relative mt-7 text-center leading-[0.86] tracking-[-0.03em]"
      >
        <span className="block font-serif text-[62px] text-white/85">BLIMIT</span>
        <span className="block bg-gradient-to-r from-white via-white/90 to-white/45 bg-clip-text font-serif text-[120px] italic text-transparent">
          LESS
        </span>
      </motion.h1>

      <motion.div variants={rise} className="relative mt-6 flex items-center gap-4">
        <span className="h-px w-16 bg-gradient-to-r from-transparent to-white/15" />
        <span className="font-mono text-[12px] tracking-[0.36em] text-white/35 uppercase">
          local-first voice and transcription
        </span>
        <span className="h-px w-16 bg-gradient-to-l from-transparent to-white/15" />
      </motion.div>

      <motion.p
        variants={rise}
        className="relative mt-6 max-w-3xl text-center text-[19px] leading-relaxed font-light text-white/55"
      >
        Press a hotkey and speak. Your words appear, polished, in any app. Ask a question and it
        answers out loud. <span className="text-white/85">Speech, voice and history never leave your Mac.</span>
      </motion.p>

      <motion.div variants={rise} className="relative mt-10 flex items-center gap-10">
        {HEADLINE_STATS.map(({ icon: Icon, value, label, color }) => (
          <div key={label} className="flex items-center gap-3">
            <div
              className="flex h-10 w-10 items-center justify-center rounded-xl border"
              style={{ background: `${color}12`, borderColor: `${color}30`, color }}
            >
              <Icon className="h-4 w-4" />
            </div>
            <div className="leading-none">
              <p className="font-serif text-[26px] text-white/90">{value}</p>
              <p className="mt-1 font-mono text-[10px] tracking-[0.2em] text-white/30 uppercase">
                {label}
              </p>
            </div>
          </div>
        ))}
      </motion.div>

      <motion.div
        variants={rise}
        className="relative mt-11 flex items-center gap-4 rounded-full border border-white/[0.07] bg-white/[0.02] px-6 py-2.5"
      >
        <span className="text-[13px] text-white/70">{PRESENTER.name}</span>
        <span className="h-3.5 w-px bg-white/10" />
        <span className="font-mono text-[10px] tracking-[0.2em] text-white/30 uppercase">
          {PRESENTER.org}
        </span>
        <span className="h-3.5 w-px bg-white/10" />
        <span className="font-mono text-[10px] tracking-[0.2em] text-[#4dd0d0] uppercase">
          {PRESENTER.event}
        </span>
      </motion.div>
    </motion.div>
  );
}
