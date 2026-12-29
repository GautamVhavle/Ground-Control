/**
 * Closing slide - thank you and presenter attribution.
 */
import { motion } from "framer-motion";
import { asset } from "../assets";
import { PRESENTER } from "../presenter";

const rise = {
  hidden: { opacity: 0, y: 22 },
  visible: { opacity: 1, y: 0 },
};

/** Final slide: thank you. */
export function ThankYouSlide() {
  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{ visible: { transition: { staggerChildren: 0.1, delayChildren: 0.12 } } }}
      className="relative flex h-full w-full flex-col items-center justify-center px-14"
    >
      {/* Ambient wash */}
      <div className="pointer-events-none absolute top-1/2 left-1/2 h-[560px] w-[1000px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#3B82F6]/[0.06] blur-[170px]" />
      <div className="pointer-events-none absolute bottom-[10%] left-[16%] h-[280px] w-[380px] rounded-full bg-[#009999]/[0.06] blur-[150px]" />

      <motion.img
        variants={rise}
        src={asset("logo.png")}
        alt=""
        className="relative h-16 w-16 rounded-2xl shadow-2xl shadow-black/50"
      />

      <motion.h2
        variants={rise}
        className="relative mt-9 bg-gradient-to-r from-white via-white/95 to-white/70 bg-clip-text text-center font-serif text-[104px] leading-none tracking-[-0.03em] text-transparent italic"
      >
        Thank you
      </motion.h2>

      <motion.div variants={rise} className="relative mt-8 flex items-center gap-4">
        <span className="h-px w-20 bg-gradient-to-r from-transparent to-white/15" />
        <span className="font-mono text-[12px] tracking-[0.34em] text-white/35 uppercase">
          questions welcome
        </span>
        <span className="h-px w-20 bg-gradient-to-l from-transparent to-white/15" />
      </motion.div>

      <motion.p
        variants={rise}
        className="relative mt-8 max-w-2xl text-center text-[17px] leading-relaxed font-light text-white/45"
      >
        Ground Control: speak instead of type, and talk to your computer when you need an answer.
        Local-first for macOS, so your voice stays on your own machine.
      </motion.p>

      <motion.div
        variants={rise}
        className="relative mt-12 flex items-center gap-7 rounded-2xl border border-white/[0.07] bg-white/[0.02] px-9 py-5"
      >
        <img src={asset("logo.png")} alt="Ground Control" className="h-7 w-7 rounded-lg" />
        <span className="h-8 w-px bg-white/10" />
        <p className="text-[17px] leading-none font-medium text-white/85">{PRESENTER.name}</p>
        <span className="h-5 w-px bg-white/10" />
        <p className="font-mono text-[10px] leading-none tracking-[0.22em] text-white/30 uppercase">
          {PRESENTER.org}
        </p>
        <span className="h-8 w-px bg-white/10" />
        <p className="text-[15px] leading-none text-[#4dd0d0]">{PRESENTER.event}</p>
      </motion.div>
    </motion.div>
  );
}
