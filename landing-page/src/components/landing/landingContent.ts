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

export type WritingMode = "plain" | "polish" | "professional" | "german" | "professional-de";

export interface WritingExample {
  label: string;
  config: PipelineConfig;
  result: string;
  requirement: string;
  lang?: "de";
}

/** Illustrative homepage outputs. Kept separate from the shared pipeline library. */
export const WRITING_EXAMPLES: Record<WritingMode, WritingExample> = {
  plain: {
    label: "Plain",
    config: presetConfig("dictate"),
    result: HERO_EXAMPLE.spoken,
    requirement: "Speech model only",
  },
  polish: {
    label: "Polish",
    config: presetConfig("cleanup"),
    result: HERO_EXAMPLE.result,
    requirement: "Speech + AI model",
  },
  professional: {
    label: "Professional",
    config: presetConfig("tone"),
    result: "Could we meet on Friday at four?",
    requirement: "Speech + AI model",
  },
  german: {
    label: "German",
    config: presetConfig("polish-translate"),
    result: "Können wir uns am Freitag um vier treffen?",
    requirement: "Speech + AI model",
    lang: "de",
  },
  "professional-de": {
    label: "Professional in German",
    config: { ...presetConfig("tone"), translate: true },
    result: "Wäre ein Treffen am Freitag um vier für Sie möglich?",
    requirement: "Speech + AI model",
    lang: "de",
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
      "Setup downloads a speech model for dictation. Offline polish needs a local AI model; spoken answers need a configured AI model plus the Kokoro voice download.",
  },
  {
    question: "Which permissions does it need?",
    answer:
      "Microphone captures your voice. Accessibility enables shortcuts and pasting; Screen Recording is optional for screenshot context.",
  },
  {
    question: "Can I dictate in another language?",
    answer:
      "The default speech model is English. Choose a multilingual Whisper model for other languages; translating the result requires an AI model.",
  },
  {
    question: "Can I find an earlier dictation?",
    answer: "Search the history on your Mac to copy or delete an earlier transcript.",
  },
] as const;
