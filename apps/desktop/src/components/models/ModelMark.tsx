import { Cpu, Mic, Sparkles, Volume2 } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { cn } from "@/lib/utils";

interface ModelLogoSpec {
  src: string;
  provider: string;
  imageClass: string;
  tileStyle: CSSProperties;
}

const MODEL_LOGOS: Readonly<Record<string, ModelLogoSpec>> = {
  phonon: {
    src: "/models/fermion-research.svg",
    provider: "Fermion Research",
    imageClass: "h-5 w-auto",
    tileStyle: { backgroundColor: "#f5f5f7", borderColor: "rgba(255,255,255,0.18)" },
  },
  tinyasr: {
    src: "/models/telegram.svg",
    provider: "Telegram",
    imageClass: "h-7 w-7",
    tileStyle: { backgroundColor: "rgba(255,255,255,0.04)" },
  },
  whisper: {
    src: "/models/openai-whisper.svg",
    provider: "OpenAI Whisper",
    imageClass: "h-5 w-5",
    tileStyle: { backgroundColor: "#f5f5f7", borderColor: "rgba(255,255,255,0.18)" },
  },
};

const FALLBACK_ICONS: Readonly<Record<string, ReactNode>> = {
  correction: <Sparkles className="h-4 w-4" aria-hidden="true" />,
  llama_cpp: <Cpu className="h-4 w-4" aria-hidden="true" />,
  voice: <Volume2 className="h-4 w-4" aria-hidden="true" />,
};

export function ModelMark({
  engine,
  size = "md",
  active = false,
}: {
  engine: string;
  size?: "sm" | "md";
  active?: boolean;
}): React.JSX.Element {
  const logo = MODEL_LOGOS[engine];
  const dimension = size === "sm" ? "h-7 w-7 rounded-[8px]" : "h-8 w-8 rounded-[9px]";
  if (logo) {
    return (
      <span
        className={cn(
          "grid shrink-0 place-items-center overflow-hidden border",
          dimension,
          active ? "border-[#0A84FF]/35" : "border-white/[0.08]",
        )}
        style={logo.tileStyle}
        aria-hidden="true"
      >
        <img
          src={logo.src}
          alt=""
          data-model-logo={logo.provider}
          className={cn(logo.imageClass, "object-contain")}
          draggable={false}
        />
      </span>
    );
  }
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center border border-white/[0.07] bg-white/[0.055] text-zinc-400",
        dimension,
        active && "bg-[#0A84FF] text-white",
      )}
      aria-hidden="true"
    >
      {FALLBACK_ICONS[engine] ?? <Mic className="h-4 w-4" aria-hidden="true" />}
    </span>
  );
}
