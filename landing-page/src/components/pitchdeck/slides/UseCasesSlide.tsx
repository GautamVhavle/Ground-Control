/**
 * Use cases: who benefits, grouped by audience, with the mode used.
 */
import { Briefcase, Code2, Users, type LucideIcon } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { DECK_CARD } from "../tokens";
import { DAY_AT_WORK, type Audience } from "../../../lib/useCases";

interface AudienceColumn {
  audience: Audience;
  heading: string;
  blurb: string;
  color: string;
  Icon: LucideIcon;
}

const COLUMNS: readonly AudienceColumn[] = [
  {
    audience: "Everyone",
    heading: "Every desk",
    blurb: "Email, chat and notes in your own words.",
    color: "#00d4ff",
    Icon: Users,
  },
  {
    audience: "Leadership",
    heading: "Leadership",
    blurb: "Decisions and summaries without the typing.",
    color: "#f59e0b",
    Icon: Briefcase,
  },
  {
    audience: "Engineering",
    heading: "Engineering",
    blurb: "Stay in the flow while the app handles the words.",
    color: "#a78bfa",
    Icon: Code2,
  },
];

/** Slide 7: the same app, three kinds of people. */
export function UseCasesSlide() {
  return (
    <SlideLayout
      kicker="Use Cases"
      accent="amber"
      title={
        <>
          One tool for <span className="font-serif italic">everyone</span> who writes.
        </>
      }
      subtitle="From the first email of the day to the last commit, a different mode fits each moment."
    >
      <div className="grid w-full grid-cols-3 gap-4">
        {COLUMNS.map(({ audience, heading, blurb, color, Icon }) => {
          const moments = DAY_AT_WORK.filter((m) => m.audience === audience);
          return (
            <SlideItem key={audience} className="h-full">
              <div className={`${DECK_CARD} relative flex h-full flex-col p-6`}>
                <div
                  className="pointer-events-none absolute -top-12 -right-12 h-32 w-32 rounded-full blur-3xl"
                  style={{ background: `${color}1a` }}
                />
                <div className="mb-5 flex items-center gap-3">
                  <span
                    className="flex h-11 w-11 items-center justify-center rounded-xl border"
                    style={{ background: `${color}12`, borderColor: `${color}30` }}
                  >
                    <Icon className="h-5 w-5" style={{ color }} aria-hidden="true" />
                  </span>
                  <div>
                    <h3 className="text-[21px] font-semibold text-white/90">{heading}</h3>
                    <p className="text-[13px] text-white/40">{blurb}</p>
                  </div>
                </div>
                <ul className="flex flex-col gap-3">
                  {moments.map((m) => (
                    <li
                      key={m.id}
                      className="rounded-xl border border-white/[0.06] bg-black/25 p-4"
                    >
                      <div className="mb-1.5 flex items-center justify-between gap-2">
                        <span className="text-[15px] font-medium text-white/85">{m.title}</span>
                        <span
                          className="shrink-0 rounded-full border px-2.5 py-0.5 font-mono text-[10px] tracking-[0.14em] uppercase"
                          style={{
                            color,
                            borderColor: `${color}40`,
                            background: `${color}12`,
                          }}
                        >
                          {m.mode}
                        </span>
                      </div>
                      <p className="text-[13px] leading-snug text-white/45">{m.withApp}</p>
                    </li>
                  ))}
                </ul>
              </div>
            </SlideItem>
          );
        })}
      </div>
    </SlideLayout>
  );
}
