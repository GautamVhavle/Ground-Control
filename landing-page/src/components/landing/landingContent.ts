import { LINKS } from "../../lib/constants";
import { PIPELINE_PRESETS } from "../../lib/pipelines";
import type { PipelineConfig } from "../../lib/pipelines";

/** Release action used by every Mac download CTA on the homepage. */
export const MAC_RELEASE_URL = `${LINKS.releases}/latest`;

export const HERO_EXAMPLE = {
  spoken: "Can we meet Thursday … sorry, Friday at four?",
  result: "Can we meet Friday at four?",
  changedWord: "Friday",
} as const;

function presetConfig(id: string): PipelineConfig {
  const preset = PIPELINE_PRESETS.find((item) => item.id === id);
  if (!preset) throw new Error(`Missing pipeline preset: ${id}`);
  return { ...preset.config };
}

export const OUTPUT_LANGUAGES = { en: "English", de: "German", es: "Spanish", fr: "French" };
export type OutputLanguage = keyof typeof OUTPUT_LANGUAGES;
export type WritingMode = "plain" | "polish" | "professional" | "friendly" | "custom";

export interface WritingExample {
  label: string;
  config: PipelineConfig;
  result: Record<OutputLanguage, string>;
}

/** Illustrative homepage outputs. Kept separate from the shared pipeline library. */
export const WRITING_EXAMPLES: Record<WritingMode, WritingExample> = {
  plain: {
    label: "Plain",
    config: presetConfig("dictate"),
    result: {
      en: HERO_EXAMPLE.spoken,
      de: "Können wir uns am Donnerstag … sorry, am Freitag um vier treffen?",
      es: "¿Podemos vernos el jueves … perdón, el viernes a las cuatro?",
      fr: "On peut se voir jeudi … pardon, vendredi à quatre heures ?",
    },
  },
  polish: {
    label: "Polish",
    config: presetConfig("cleanup"),
    result: {
      en: HERO_EXAMPLE.result,
      de: "Können wir uns am Freitag um vier treffen?",
      es: "¿Podemos vernos el viernes a las cuatro?",
      fr: "Peut-on se voir vendredi à quatre heures ?",
    },
  },
  professional: {
    label: "Professional",
    config: presetConfig("tone"),
    result: {
      en: "Could we meet on Friday at four?",
      de: "Wäre ein Treffen am Freitag um vier für Sie möglich?",
      es: "¿Podríamos reunirnos el viernes a las cuatro?",
      fr: "Pourrions-nous nous rencontrer vendredi à quatre heures ?",
    },
  },
  friendly: {
    label: "Friendly",
    config: presetConfig("tone"),
    result: {
      en: "Would Friday at four work for you?",
      de: "Passt dir Freitag um vier?",
      es: "¿Te viene bien el viernes a las cuatro?",
      fr: "Vendredi à quatre heures, ça te va ?",
    },
  },
  custom: {
    label: "Custom",
    config: presetConfig("tone"),
    result: {
      en: "Meeting request · Friday at four",
      de: "Terminanfrage · Freitag um vier",
      es: "Solicitud de reunión · Viernes a las cuatro",
      fr: "Demande de rendez-vous · Vendredi à quatre heures",
    },
  },
};

export type DestinationId = "email" | "chat" | "notes";

export interface DestinationExample {
  id: DestinationId;
  label: string;
  chrome: string;
  text: string;
}

export const DESTINATIONS: readonly DestinationExample[] = [
  {
    id: "email",
    label: "Email",
    chrome: "Reply · Project review",
    text: "I’ve attached the revised agenda.",
  },
  {
    id: "chat",
    label: "Chat",
    chrome: "Chat · Design team",
    text: "I’ll join in five minutes.",
  },
  {
    id: "notes",
    label: "Notes",
    chrome: "Notes · Project review",
    text: "Bring the prototype to Friday’s review.",
  },
];

export const VOICE_EXAMPLE = {
  source: "Review: Friday at four. Bring the prototype.",
  firstQuestion: "When’s the review?",
  firstAnswer: "Friday at four.",
  followUpQuestion: "What should I bring?",
  followUpAnswer: "Bring the prototype.",
} as const;

export const ASK_EXAMPLES = {
  Email: {
    title: "Copied email",
    source: "We’ve moved the review to Friday at four. Can you make it?",
    question: "How can I say yes in one sentence?",
    answer: "I’ll be there on Friday at four for the review.",
  },
  Screenshot: {
    title: "Calendar screenshot",
    source: "Design review · Friday, 4:00 PM · Room 3B",
    question: "Where should I tell the team to meet?",
    answer: "Meet in room 3B for the design review.",
  },
  PDF: {
    title: "Review brief.pdf",
    source:
      "Each designer should bring a working prototype and a backup, plus a printed feedback form.",
    question: "What do I need to bring?",
    answer: "Bring two prototypes and a printed feedback form.",
  },
} as const;

export const FAQ_ITEMS = [
  {
    question: "Will it run on my Mac?",
    answer:
      "You need an Apple silicon Mac running macOS 12 or later and a microphone. Some optional models have additional requirements.",
  },
  {
    question: "What does it cost?",
    answer:
      "Ground Control is free and open source under the MIT license. A cloud provider you choose may charge separately.",
  },
  {
    question: "What do I need to download?",
    answer:
      "Setup downloads a speech model, usually Phonon 2.5 English. Add a local AI model for offline polish, or use a configured AI provider and the Kokoro voice pack for spoken answers.",
  },
  {
    question: "Which permissions does it need?",
    answer:
      "Microphone captures your voice. Accessibility enables shortcuts and pasting; Screen Recording is optional for screenshot context.",
  },
  {
    question: "Can I dictate in another language?",
    answer:
      "The default speech model is English. Choose a compact TinyASR pack or a multilingual Whisper model for other languages; translating the result requires an AI model.",
  },
  {
    question: "Can I find an earlier dictation?",
    answer:
      "Search History on your Mac to copy or delete a transcript. Star the ones you reuse to find them in Favorites.",
  },
] as const;
