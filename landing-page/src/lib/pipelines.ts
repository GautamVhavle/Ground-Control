/**
 * Pipeline model for the "Modes" section: turns a set of app switches into the
 * ordered steps Ground Control actually runs. Mirrors the desktop app's rules:
 * Ask AI and Voice need the AI switched on, and translation is skipped in both.
 */

/** What the AI step does, or "off" when no AI is used. */
export type AiMode = "off" | "cleanup" | "tone" | "ask" | "voice";

/** The switches a visitor can flip in the demo. */
export interface PipelineConfig {
  /** AI behaviour. */
  ai: AiMode;
  /** Translate the result into another language. Ignored for Ask AI and Voice. */
  translate: boolean;
  /** Paste into the active app (true) or only copy to the clipboard (false). */
  autoPaste: boolean;
  /** Boost quiet speech for open offices. */
  whisper: boolean;
}

/** Visual family of a step, used for colour. */
export type NodeKind = "input" | "context" | "speech" | "ai" | "voice" | "output";

/** One step on the pipeline canvas. */
export interface PipelineNode {
  /** Stable id, also used as the Framer Motion layout key. */
  id: string;
  /** Short label. */
  label: string;
  /** One-line plain-language explanation. */
  detail: string;
  /** Colour family. */
  kind: NodeKind;
  /** Optional badge such as "Boost". */
  badge?: string;
}

/** Whether translation applies with this AI mode. */
export function translationAllowed(ai: AiMode): boolean {
  return ai !== "ask" && ai !== "voice";
}

/**
 * Build the ordered pipeline for a configuration.
 * @param config Current switches.
 * @returns The steps from input to output.
 */
export function buildPipeline(config: PipelineConfig): PipelineNode[] {
  const { ai, autoPaste, whisper } = config;
  const translate = config.translate && translationAllowed(ai);
  const nodes: PipelineNode[] = [];

  if (ai === "ask" || ai === "voice") {
    nodes.push({
      id: "context",
      label: "Context",
      detail: "Selected text, a screenshot or a file",
      kind: "context",
    });
  }

  nodes.push({
    id: "mic",
    label: "Mic",
    detail: "You speak, silences are trimmed",
    kind: "input",
    ...(whisper ? { badge: "Boost" } : {}),
  });
  nodes.push({
    id: "transcribe",
    label: "Transcribe",
    detail: "Speech becomes text on your Mac",
    kind: "speech",
  });

  if (ai === "cleanup" && translate) {
    nodes.push({ id: "ai", label: "Polish + translate", detail: "One AI step does both", kind: "ai" });
  } else if (ai === "tone" && translate) {
    nodes.push({
      id: "ai",
      label: "Rewrite + translate",
      detail: "Your tone, in another language",
      kind: "ai",
    });
  } else if (ai === "cleanup") {
    nodes.push({ id: "ai", label: "Default polish", detail: "Model-backed cleanup that keeps your meaning", kind: "ai" });
  } else if (ai === "tone") {
    nodes.push({ id: "ai", label: "Rewrite", detail: "In the tone you picked", kind: "ai" });
  } else if (ai === "ask") {
    nodes.push({ id: "ai", label: "Ask AI", detail: "Answers using your context", kind: "ai" });
  } else if (ai === "voice") {
    nodes.push({ id: "ai", label: "Think", detail: "Streams an answer, remembers 5 turns", kind: "ai" });
    nodes.push({ id: "speak", label: "Speak", detail: "A natural voice, on your Mac", kind: "voice" });
  } else if (translate) {
    nodes.push({ id: "ai", label: "Translate", detail: "Into 30+ languages", kind: "ai" });
  }

  if (ai === "voice") {
    nodes.push({ id: "out", label: "Speakers", detail: "You hear the answer", kind: "output" });
  } else if (autoPaste) {
    nodes.push({ id: "out", label: "Paste", detail: "Typed where your cursor is", kind: "output" });
  } else {
    nodes.push({ id: "out", label: "Copy", detail: "Copied, press Cmd+V", kind: "output" });
  }

  return nodes;
}

/** A named, ready-made combination of switches shown in the auto-cycle. */
export interface PipelinePreset {
  /** Stable id. */
  id: string;
  /** Chip label. */
  name: string;
  /** Switches applied by the preset. */
  config: PipelineConfig;
  /** What you said. */
  input: string;
  /** What you get. */
  output: string;
  /** Marks the preset as new. */
  isNew?: boolean;
}

const BASE: PipelineConfig = { ai: "off", translate: false, autoPaste: true, whisper: false };

/** Every valid pipeline the app can run, in teaching order. */
export const PIPELINE_PRESETS: readonly PipelinePreset[] = [
  {
    id: "dictate",
    name: "Just dictate",
    config: BASE,
    input: "send the launch notes to the design team by thursday",
    output: "send the launch notes to the design team by thursday",
  },
  {
    id: "cleanup",
    name: "Default polish",
    config: { ...BASE, ai: "cleanup" },
    input: "so um the the build failed again because of uh the config",
    output: "The build failed again because of the config.",
  },
  {
    id: "tone",
    name: "Professional",
    config: { ...BASE, ai: "tone" },
    input: "tell them we cant ship friday its not ready",
    output: "We won't be able to ship on Friday, as it isn't ready yet.",
  },
  {
    id: "translate",
    name: "Translate",
    config: { ...BASE, translate: true },
    input: "The meeting starts at six tomorrow.",
    output: "Das Meeting beginnt morgen um sechs.",
  },
  {
    id: "polish-translate",
    name: "Polish + translate",
    config: { ...BASE, ai: "cleanup", translate: true },
    input: "um the meeting will uh start at six tomorrow",
    output: "Das Meeting beginnt morgen um 6 Uhr.",
  },
  {
    id: "ask",
    name: "Ask AI",
    config: { ...BASE, ai: "ask" },
    input: "summarise this email in three bullets",
    output: "• Budget approved\n• Kick-off on 12 May\n• Owner: Product team",
  },
  {
    id: "voice",
    name: "Voice",
    config: { ...BASE, ai: "voice" },
    input: "what does this error mean?",
    output: "It means the config file is missing a port. Add one and restart.",
    isNew: true,
  },
];
