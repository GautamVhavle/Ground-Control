/**
 * Slide registry: the ordered running order of the pitch deck.
 */
import type { ComponentType } from "react";
import { TitleSlide } from "./slides/TitleSlide";
import { ProblemSlide } from "./slides/ProblemSlide";
import { DictateSlide } from "./slides/DictateSlide";
import { ModesSlide } from "./slides/ModesSlide";
import { ShapeWordsSlide } from "./slides/ShapeWordsSlide";
import { VoiceSlide } from "./slides/VoiceSlide";
import { UseCasesSlide } from "./slides/UseCasesSlide";
import { OutcomesSlide } from "./slides/OutcomesSlide";
import { PrivateSlide } from "./slides/PrivateSlide";
import { UnderTheHoodSlide } from "./slides/UnderTheHoodSlide";
import { ThankYouSlide } from "./slides/ThankYouSlide";

export interface DeckSlide {
  /** Stable identifier, also used for animation keys. */
  id: string;
  /** Section label rendered in the deck header. */
  section: string;
  /** Slide body component. */
  Component: ComponentType;
}

/** Ordered slides shown at `/pitchdeck`. */
export const SLIDES: DeckSlide[] = [
  { id: "title", section: "Introduction", Component: TitleSlide },
  { id: "problem", section: "The Problem", Component: ProblemSlide },
  { id: "dictate", section: "Dictate", Component: DictateSlide },
  { id: "modes", section: "Modes", Component: ModesSlide },
  { id: "shape-words", section: "Shape the Words", Component: ShapeWordsSlide },
  { id: "voice", section: "Voice", Component: VoiceSlide },
  { id: "use-cases", section: "Use Cases", Component: UseCasesSlide },
  { id: "outcomes", section: "Outcomes", Component: OutcomesSlide },
  { id: "private", section: "Local and Private", Component: PrivateSlide },
  { id: "under-the-hood", section: "Under the Hood", Component: UnderTheHoodSlide },
  { id: "thank-you", section: "Thank You", Component: ThankYouSlide },
];