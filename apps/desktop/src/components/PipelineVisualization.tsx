/**
 * PipelineVisualization - minimal horizontal pipeline showing only the
 * currently active processing steps for each transcription.
 *
 * Only enabled steps are rendered. The diagram is centred and uses full width.
 * No animations - static, clean, professional.
 */

import { Mic, FileText, Layers, Languages, ClipboardCopy, type LucideIcon } from "lucide-react";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface PipelineVisualizationProps {
  /** Whether the LLM transformation feature is enabled. */
  transformEnabled: boolean;
  /** Display name of the currently active transformation mode (e.g. "Professional"). */
  transformName: string | undefined;
  /** Emoji of the currently active transformation mode. */
  transformEmoji: string | undefined;
  /** Whether translation is enabled. */
  translateEnabled: boolean;
  /** Display label of the selected target language (e.g. "German"). */
  translateLanguageLabel: string | undefined;
  /** Called when the user clicks a disabled translation step. */
  onGoToTranslation: () => void;
  /** Called when the user clicks the disabled transformation step. */
  onGoToTransformations: () => void;
}

// ---------------------------------------------------------------------------
// Internal types
// ---------------------------------------------------------------------------

interface PipelineStep {
  /** Unique key. */
  id: string;
  /** Top label. */
  label: string;
  icon: LucideIcon;
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

/** A thin arrow connector between steps. */
function Arrow() {
  return (
    <div className="flex shrink-0 items-center px-1" aria-hidden="true">
      <svg width="20" height="12" viewBox="0 0 20 12" fill="none" className="text-border/60">
        <line x1="0" y1="6" x2="14" y2="6" stroke="currentColor" strokeWidth="1.5" />
        <path
          d="M10 2L16 6L10 10"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}

/** A single step pill in the pipeline. */
function PipelineStepNode({ step }: { step: PipelineStep }) {
  const Icon = step.icon;
  return (
    <div className="flex flex-col items-center gap-1.5 rounded-xl border border-accent/30 bg-accent/5 px-4 py-3 min-w-[80px]">
      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent/10 text-accent">
        <Icon className="h-4 w-4" />
      </div>
      <span className="text-xs font-medium text-foreground leading-tight">{step.label}</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

/**
 * Minimal horizontal pipeline - shows only active steps, centred, no animations.
 *
 * Disabled features are simply omitted from the flow so the pipeline always
 * reads as a clean, complete path from Speech to Output.
 */
export function PipelineVisualization({
  transformEnabled,
  translateEnabled,
}: PipelineVisualizationProps) {
  // Build the ordered list of active steps only.
  const steps: PipelineStep[] = [
    { id: "speech", label: "Speech", icon: Mic },
    { id: "transcribe", label: "Transcribe", icon: FileText },
  ];

  // Transform step - only when enabled.
  if (transformEnabled) {
    steps.push({ id: "transform", label: "Transform", icon: Layers });
  }

  // Translate step - only when enabled.
  if (translateEnabled) {
    steps.push({
      id: "translate",
      label: "Translate",
      icon: Languages,
    });
  }

  steps.push({ id: "output", label: "Output", icon: ClipboardCopy });

  return (
    <div className="flex flex-col items-center gap-3 w-full">
      {/* Pipeline row - centred, wraps gracefully */}
      <div
        className="flex flex-wrap items-center justify-center gap-0"
        role="img"
        aria-label="Processing pipeline visualization"
      >
        {steps.map((step, i) => (
          <div key={step.id} className="flex items-center">
            <PipelineStepNode step={step} />
            {i < steps.length - 1 && <Arrow />}
          </div>
        ))}
      </div>
    </div>
  );
}

