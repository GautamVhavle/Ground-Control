/**
 * Local and private: what stays on the Mac, which models ship in the box,
 * and how the optional AI is connected.
 */
import { Ban, Bot, HardDrive, Mic, ShieldCheck, type LucideIcon } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { DECK_CARD } from "../tokens";
import { LLM_PROVIDERS, WHISPER_MODELS } from "../../../lib/constants";
import { PRIVACY_PROMISE } from "../../../lib/messaging";

interface Guarantee {
  Icon: LucideIcon;
  color: string;
  title: string;
  body: string;
}

const GUARANTEES: readonly Guarantee[] = [
  {
    Icon: Mic,
    color: "#00ff88",
    title: "Speech stays here",
    body: "Recognition and the spoken voice run on your Mac. Audio is never uploaded.",
  },
  {
    Icon: HardDrive,
    color: "#00d4ff",
    title: "History stays here",
    body: "Transcripts and settings live in one local file in your AppData folder.",
  },
  {
    Icon: Ban,
    color: "#f472b6",
    title: "No telemetry. Ever.",
    body: "No analytics, no tracking, no accounts. Works with the network unplugged.",
  },
];

/** Slide 9: the privacy story, kept honest about the optional AI. */
export function PrivateSlide() {
  return (
    <SlideLayout
      kicker="Local and Private"
      accent="mint"
      title={
        <>
          Your voice <span className="font-serif italic">never leaves your Mac</span>.
        </>
      }
      subtitle={PRIVACY_PROMISE}
    >
      <div className="grid w-full grid-cols-[1fr_1fr] gap-4">
        <div className="flex flex-col gap-4">
          {GUARANTEES.map(({ Icon, color, title, body }) => (
            <SlideItem key={title}>
              <div className={`${DECK_CARD} flex items-center gap-4 p-5`}>
                <span
                  className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border"
                  style={{ background: `${color}12`, borderColor: `${color}30` }}
                >
                  <Icon className="h-6 w-6" style={{ color }} aria-hidden="true" />
                </span>
                <div>
                  <h3 className="text-[18px] font-semibold text-white/90">{title}</h3>
                  <p className="text-[13px] leading-snug text-white/45">{body}</p>
                </div>
              </div>
            </SlideItem>
          ))}
        </div>

        <div className="flex flex-col gap-4">
          <SlideItem>
            <div className={`${DECK_CARD} p-5`}>
              <div className="mb-3 flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-[#34d399]" aria-hidden="true" />
                <span className="font-mono text-[11px] tracking-[0.24em] text-white/45 uppercase">
                  Recommended speech models, downloaded on demand
                </span>
              </div>
              <div className="grid grid-cols-4 gap-2">
                {WHISPER_MODELS.map((m) => (
                  <div
                    key={m.name}
                    className="rounded-xl border border-white/[0.06] bg-black/25 px-3 py-2.5"
                  >
                    <div className="text-[14px] font-semibold text-white/85">{m.name}</div>
                    <div className="font-mono text-[11px] text-white/40">{m.size}</div>
                    <div className="mt-1 text-[11px] text-[#34d399]/80">{m.speed}</div>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-[12px] leading-snug text-white/40">
                Downloaded on demand after onboarding with verified checksums. The installer
                contains no model weights.
              </p>
            </div>
          </SlideItem>

          <SlideItem>
            <div className={`${DECK_CARD} p-5`}>
              <div className="mb-3 flex items-center gap-2">
                <Bot className="h-4 w-4 text-[#a78bfa]" aria-hidden="true" />
                <span className="font-mono text-[11px] tracking-[0.24em] text-white/45 uppercase">
                  AI is optional, off by default
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {LLM_PROVIDERS.map((p) => (
                  <span
                    key={p.name}
                    className="rounded-full border border-white/[0.08] bg-white/[0.03] px-3 py-1.5 text-[12px] text-white/70"
                  >
                    {p.name}
                    <span className="ml-1.5 text-white/30">{p.type}</span>
                  </span>
                ))}
              </div>
              <p className="mt-3 text-[12px] leading-snug text-white/40">
                Pick a model on your Mac to keep everything local, or point to your own endpoint.
              </p>
            </div>
          </SlideItem>
        </div>
      </div>
    </SlideLayout>
  );
}
