/**
 * Problem framing: a day at work and where the time quietly disappears.
 */
import { SlideItem, SlideLayout } from "../SlideLayout";
import { DECK_CARD } from "../tokens";
import { DAY_AT_WORK, type Audience } from "../../../lib/useCases";

const AUDIENCE_COLOR: Record<Audience, string> = {
  Everyone: "#00d4ff",
  Leadership: "#f59e0b",
  Engineering: "#a78bfa",
};

/** Slide 2: the bottlenecks of a typical working day. */
export function ProblemSlide() {
  return (
    <SlideLayout
      kicker="The Problem"
      accent="ember"
      title={
        <>
          A normal day, <span className="font-serif italic">full of typing</span>.
        </>
      }
      subtitle="Emails, notes, tickets, reports. Most of the day is words, and our fingers are the slowest part."
    >
      <div className="grid w-full grid-cols-3 gap-4">
        {DAY_AT_WORK.map((moment) => {
          const color = AUDIENCE_COLOR[moment.audience];
          return (
            <SlideItem key={moment.id} className="h-full">
              <div className={`${DECK_CARD} relative flex h-full min-h-[222px] flex-col p-6`}>
                <div
                  className="pointer-events-none absolute -top-10 -right-10 h-28 w-28 rounded-full blur-3xl"
                  style={{ background: `${color}1a` }}
                />
                <div className="mb-4 flex items-center justify-between">
                  <span className="font-mono text-[22px] tracking-wider text-white/85">
                    {moment.time}
                  </span>
                  <span
                    className="rounded-full border px-2.5 py-1 font-mono text-[10px] tracking-[0.18em] uppercase"
                    style={{ color, borderColor: `${color}40`, background: `${color}12` }}
                  >
                    {moment.audience}
                  </span>
                </div>
                <h3 className="mb-2.5 text-[20px] font-semibold text-white/90">{moment.title}</h3>
                <p className="text-[14px] leading-relaxed text-white/50">{moment.bottleneck}</p>
              </div>
            </SlideItem>
          );
        })}
      </div>
    </SlideLayout>
  );
}
