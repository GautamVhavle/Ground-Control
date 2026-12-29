/**
 * Persistent header and footer chrome that frames every pitch deck slide.
 */
import { motion } from "framer-motion";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { asset } from "./assets";
import { PRESENTER } from "./presenter";

interface DeckHeaderProps {
  /** Section label of the active slide. */
  section: string;
}

/** Top bar: product identity on the left, active section on the right. */
export function DeckHeader({ section }: DeckHeaderProps) {
  return (
    <header className="relative z-20 flex h-[74px] shrink-0 items-center justify-between border-b border-white/[0.05] px-14">
      <div className="flex items-center gap-3.5">
        <img
          src={asset("logo.png")}
          alt=""
          className="h-[30px] w-[30px] rounded-lg shadow-lg shadow-black/40"
        />
        <p className="font-serif text-[21px] leading-none tracking-[-0.01em] text-white/90">
          BLIMIT<span className="italic">LESS</span>
        </p>
        <span className="h-4 w-px bg-white/10" />
        <p className="font-mono text-[10px] leading-none tracking-[0.26em] text-white/25 uppercase">
          local-first voice and transcription
        </p>
      </div>

      <div className="flex items-center gap-3">
        <span className="h-1.5 w-1.5 rounded-full bg-[#3B82F6] shadow-[0_0_10px_#3B82F6]" />
        <span className="font-mono text-[11px] uppercase tracking-[0.28em] text-white/35">
          {section}
        </span>
      </div>
    </header>
  );
}

interface DeckFooterProps {
  index: number;
  total: number;
  onPrevious: () => void;
  onNext: () => void;
  onSelect: (index: number) => void;
}

/**
 * Bottom bar: Ground Control mark and slide progress on the far left, presenter and
 * open-source attribution on the right.
 */
export function DeckFooter({ index, total, onPrevious, onNext, onSelect }: DeckFooterProps) {
  return (
    <footer className="relative z-20 flex h-[66px] shrink-0 items-center justify-between border-t border-white/[0.05] px-14">
      {/* Left cluster - Ground Control mark + progress */}
      <div className="flex items-center gap-5">
        <img
          src={asset("logo.png")}
          alt="Ground Control"
          className="h-[26px] w-[26px] rounded-lg shadow-lg shadow-black/40"
        />

        <span className="h-6 w-px bg-white/[0.08]" />

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-[5px]">
            {Array.from({ length: total }, (_, slide) => {
              const isActive = slide === index;
              const isPast = slide < index;
              return (
                <button
                  key={slide}
                  type="button"
                  onClick={() => onSelect(slide)}
                  aria-label={`Go to slide ${slide + 1}`}
                  aria-current={isActive ? "true" : undefined}
                  className="group py-2 focus-visible:outline-none"
                >
                  <span
                    className={[
                      "block h-[3px] rounded-full transition-all duration-300 group-focus-visible:ring-2 group-focus-visible:ring-[#3B82F6]",
                      isActive
                        ? "w-7 bg-[#3B82F6] shadow-[0_0_10px_rgba(59,130,246,0.6)]"
                        : isPast
                          ? "w-[10px] bg-white/30 group-hover:bg-white/50"
                          : "w-[10px] bg-white/[0.12] group-hover:bg-white/30",
                    ].join(" ")}
                  />
                </button>
              );
            })}
          </div>

          <p className="font-mono text-[11px] tabular-nums tracking-[0.18em] text-white/40">
            <span className="text-white/80">{String(index + 1).padStart(2, "0")}</span>
            <span className="text-white/20"> / {String(total).padStart(2, "0")}</span>
          </p>
        </div>

        <div className="flex items-center gap-1">
          <NavButton label="Previous slide" onClick={onPrevious} disabled={index === 0}>
            <ChevronLeft className="h-3.5 w-3.5" />
          </NavButton>
          <NavButton label="Next slide" onClick={onNext} disabled={index === total - 1}>
            <ChevronRight className="h-3.5 w-3.5" />
          </NavButton>
        </div>
      </div>

      {/* Right cluster - event + presenter */}
      <div className="flex items-center gap-4">
        <span className="rounded-full border border-[#009999]/30 bg-[#009999]/[0.08] px-3 py-1 font-mono text-[10px] leading-none tracking-[0.22em] text-[#4dd0d0] uppercase">
          {PRESENTER.event}
        </span>
        <span className="h-5 w-px bg-white/[0.08]" />
        <p className="text-[13.5px] leading-none font-medium text-white/80">{PRESENTER.name}</p>
        <span className="h-4 w-px bg-white/10" />
        <p className="font-mono text-[9.5px] leading-none tracking-[0.2em] text-white/30 uppercase">
          {PRESENTER.org}
        </p>
      </div>
    </footer>
  );
}

function NavButton({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled: boolean;
  children: React.ReactNode;
}) {
  return (
    <motion.button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      whileTap={disabled ? undefined : { scale: 0.92 }}
      className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/[0.07] text-white/40 transition-colors hover:border-white/20 hover:text-white/80 focus-visible:ring-2 focus-visible:ring-[#3B82F6] focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-25 disabled:hover:border-white/[0.07] disabled:hover:text-white/40"
    >
      {children}
    </motion.button>
  );
}
