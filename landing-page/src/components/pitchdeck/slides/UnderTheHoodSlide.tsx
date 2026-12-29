/**
 * Under the hood: a short architecture overview, not a stack dump.
 */
import { ArrowRight, Download, Layers, Monitor, Server, Volume2, Waves, type LucideIcon } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { DECK_CARD } from "../tokens";

interface ProcessNode {
  Icon: LucideIcon;
  color: string;
  name: string;
  role: string;
}

const PROCESSES: readonly ProcessNode[] = [
  { Icon: Monitor, color: "#FFC131", name: "Desktop shell", role: "Tauri 2 and React 19. The window you see." },
  { Icon: Server, color: "#3776AB", name: "Engine", role: "Python and FastAPI. Hotkeys, audio, history, AI." },
  { Icon: Waves, color: "#00ff88", name: "Speech worker", role: "Phonon 2.5 turns your voice into text." },
  { Icon: Volume2, color: "#ff6b35", name: "Voice worker", role: "Kokoro speaks the answer back." },
];

interface Principle {
  Icon: LucideIcon;
  color: string;
  title: string;
  body: string;
}

const PRINCIPLES: readonly Principle[] = [
  {
    Icon: Server,
    color: "#00d4ff",
    title: "Local only",
    body: "Processes talk over 127.0.0.1. A crashed worker restarts without closing the app.",
  },
  {
    Icon: Layers,
    color: "#f472b6",
    title: "Swappable parts",
    body: "Speech, AI and voice sit behind clear interfaces, so each can change on its own.",
  },
  {
    Icon: Download,
    color: "#f59e0b",
    title: "One installer",
    body: "One native Apple silicon app. No Python, Node or Rust for the user. Windows support is coming soon.",
  },
];

/** Slide 10: how the pieces fit together, in four boxes and three promises. */
export function UnderTheHoodSlide() {
  return (
    <SlideLayout
      kicker="Under the Hood"
      accent="ice"
      title={
        <>
          Four small parts, <span className="font-serif italic">one calm app</span>.
        </>
      }
      subtitle="Each job runs in its own process, so a heavy model never slows the window down."
    >
      <div className="flex w-full flex-col gap-5">
        <ol className="flex items-stretch gap-3">
          {PROCESSES.map(({ Icon, color, name, role }, i) => (
            <li key={name} className="flex flex-1 items-center gap-3">
              <SlideItem className="h-full flex-1">
                <div className={`${DECK_CARD} relative flex h-full flex-col p-5`}>
                  <span
                    className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border"
                    style={{ background: `${color}12`, borderColor: `${color}30` }}
                  >
                    <Icon className="h-5 w-5" style={{ color }} aria-hidden="true" />
                  </span>
                  <h3 className="mb-1 text-[18px] font-semibold text-white/90">{name}</h3>
                  <p className="text-[13px] leading-snug text-white/45">{role}</p>
                </div>
              </SlideItem>
              {i < PROCESSES.length - 1 ? (
                <ArrowRight className="h-4 w-4 shrink-0 text-white/25" aria-hidden="true" />
              ) : null}
            </li>
          ))}
        </ol>

        <div className="grid grid-cols-3 gap-4">
          {PRINCIPLES.map(({ Icon, color, title, body }) => (
            <SlideItem key={title}>
              <div className={`${DECK_CARD} flex items-start gap-4 p-5`}>
                <Icon className="mt-0.5 h-5 w-5 shrink-0" style={{ color }} aria-hidden="true" />
                <div>
                  <h3 className="mb-1 text-[16px] font-semibold text-white/90">{title}</h3>
                  <p className="text-[13px] leading-snug text-white/45">{body}</p>
                </div>
              </div>
            </SlideItem>
          ))}
        </div>
      </div>
    </SlideLayout>
  );
}
