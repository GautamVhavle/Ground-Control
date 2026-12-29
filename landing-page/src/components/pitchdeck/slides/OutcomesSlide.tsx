/**
 * Outcomes: the same moments without and with Ground Control.
 */
import { ArrowRight } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { DECK_CARD } from "../tokens";
import { DAY_AT_WORK } from "../../../lib/useCases";
import { SPEED_CLAIM } from "../../../lib/messaging";

/** Slide 8: without and with Ground Control, per moment, plus the headline speed-up. */
export function OutcomesSlide() {
  return (
    <SlideLayout
      kicker="Outcomes"
      accent="mint"
      title={
        <>
          Same day. <span className="font-serif italic">Time given back.</span>
        </>
      }
      subtitle={`Speaking is ${SPEED_CLAIM.multiplier}× faster than typing (about ${SPEED_CLAIM.speakingWPM} against ${SPEED_CLAIM.typingWPM} words per minute), and the gains show up in every part of the day.`}
    >
      <div className="grid w-full grid-cols-[1fr_1fr] gap-x-4 gap-y-3">
        <div className="flex items-center gap-2 px-1 font-mono text-[11px] tracking-[0.28em] text-white/35 uppercase">
          Without Ground Control
        </div>
        <div
          className="flex items-center gap-2 px-1 font-mono text-[11px] tracking-[0.28em] uppercase"
          style={{ color: "#34d399" }}
        >
          With Ground Control
        </div>
        {DAY_AT_WORK.map((m) => (
          <SlideItem key={m.id} className="col-span-2">
            <div className="grid grid-cols-[1fr_auto_1fr] items-stretch gap-3">
              <div className={`${DECK_CARD} flex items-center gap-4 px-5 py-3`}>
                <span className="font-mono text-[14px] text-white/35">{m.time}</span>
                <p className="text-[13px] leading-snug text-white/50">{m.bottleneck}</p>
              </div>
              <ArrowRight className="my-auto h-5 w-5 text-white/25" aria-hidden="true" />
              <div
                className="flex items-center rounded-2xl border px-5 py-3"
                style={{ background: "#34d3990d", borderColor: "#34d39933" }}
              >
                <p className="text-[14px] leading-snug font-medium text-white/90">{m.outcome}</p>
              </div>
            </div>
          </SlideItem>
        ))}
      </div>
    </SlideLayout>
  );
}
