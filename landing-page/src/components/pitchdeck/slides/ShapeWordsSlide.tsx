/**
 * Shape the words: built-in transformations, custom modes and translation.
 */
import { ArrowDown, Languages, PenLine } from "lucide-react";
import { SlideItem, SlideLayout } from "../SlideLayout";
import { DECK_CARD } from "../tokens";
import { TRANSFORMATIONS_FEATURE, TRANSLATION_FEATURE } from "../../../lib/messaging";

/** Slide 5: how spoken words are cleaned up, restyled or translated. */
export function ShapeWordsSlide() {
  return (
    <SlideLayout
      kicker="Shape the Words"
      accent="violet"
      title={
        <>
          Say it messy. <span className="font-serif italic">Send it polished.</span>
        </>
      }
      subtitle="Pick a mode and your local or remote AI tidies, restyles or translates what you said before it lands."
    >
      <div className="flex w-full flex-col gap-4">
        <div className="grid grid-cols-4 gap-4">
          {TRANSFORMATIONS_FEATURE.builtIn.map((mode) => (
            <SlideItem key={mode.id} className="h-full">
              <div className={`${DECK_CARD} relative flex h-full flex-col p-5`}>
                <div
                  className="pointer-events-none absolute -top-10 -right-10 h-28 w-28 rounded-full blur-3xl"
                  style={{ background: `${mode.color}1f` }}
                />
                <div className="mb-3 flex items-center gap-3">
                  <span
                    className="flex h-10 w-10 items-center justify-center rounded-xl border text-[20px]"
                    style={{ background: `${mode.color}12`, borderColor: `${mode.color}30` }}
                    aria-hidden="true"
                  >
                    {mode.emoji}
                  </span>
                  <h3 className="text-[19px] font-semibold text-white/90">
                    {mode.name.replace(` ${mode.emoji}`, "")}
                  </h3>
                </div>
                <p className="mb-4 min-h-[40px] text-[13px] leading-snug text-white/45">
                  {mode.description}
                </p>
                <p className="rounded-lg border border-white/[0.06] bg-black/30 px-3 py-2.5 text-[13px] leading-snug text-white/40 italic">
                  {mode.example.input}
                </p>
                <ArrowDown
                  className="mx-auto my-2 h-4 w-4"
                  style={{ color: mode.color }}
                  aria-hidden="true"
                />
                <p
                  className="rounded-lg border px-3 py-2.5 text-[13px] leading-snug text-white/90"
                  style={{ background: `${mode.color}0f`, borderColor: `${mode.color}33` }}
                >
                  {mode.example.output}
                </p>
              </div>
            </SlideItem>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-4">
          <SlideItem>
            <div className={`${DECK_CARD} flex items-center gap-4 p-5`}>
              <span
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border"
                style={{ background: "#f472b612", borderColor: "#f472b630" }}
              >
                <PenLine className="h-5 w-5" style={{ color: "#f472b6" }} aria-hidden="true" />
              </span>
              <div>
                <h3 className="text-[17px] font-semibold text-white/90">Write your own mode</h3>
                <p className="text-[13px] leading-snug text-white/45">
                  {TRANSFORMATIONS_FEATURE.custom.description}
                </p>
              </div>
            </div>
          </SlideItem>
          <SlideItem>
            <div className={`${DECK_CARD} flex items-center gap-4 p-5`}>
              <span
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border"
                style={{ background: "#00d4ff12", borderColor: "#00d4ff30" }}
              >
                <Languages className="h-5 w-5" style={{ color: "#00d4ff" }} aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <h3 className="text-[17px] font-semibold text-white/90">
                  Translate on the way out
                </h3>
                <p className="text-[13px] leading-snug text-white/45">
                  <span className="text-white/60">{TRANSLATION_FEATURE.example.inputLanguage}:</span>{" "}
                  {TRANSLATION_FEATURE.example.content}{" "}
                  <span className="text-white/30">to</span>{" "}
                  <span className="text-white/60">{TRANSLATION_FEATURE.example.selectedLanguage}:</span>{" "}
                  <span className="text-white/85">{TRANSLATION_FEATURE.example.output}</span>
                </p>
              </div>
            </div>
          </SlideItem>
        </div>
      </div>
    </SlideLayout>
  );
}
