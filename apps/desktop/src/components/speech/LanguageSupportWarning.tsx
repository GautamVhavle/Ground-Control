/**
 * Inline notice shown when the configured transcription language is not supported
 * by the loaded speech model.
 */

import { AlertTriangle } from "lucide-react";

import { getLanguageName } from "@/lib/languages";
import { cn } from "@/lib/utils";
import type { SpeechEngineStatus } from "@/types/api";

/** Props for {@link LanguageSupportWarning}. */
export interface LanguageSupportWarningProps {
  /** Speech status; the warning renders only when `language_supported` is exactly false. */
  status: SpeechEngineStatus | undefined;
  /** Extra classes for the wrapper. */
  className?: string;
}

/**
 * Build the warning text from the loaded model's data.
 *
 * @param status - Speech engine status.
 * @returns A sentence naming the model and the languages it supports.
 */
function buildWarningText(status: SpeechEngineStatus): string {
  const model = status.display_name ?? status.model_id ?? "The loaded model";
  const codes = status.languages ?? [];
  const languages =
    codes.length > 0
      ? new Intl.ListFormat("en", { style: "long", type: "conjunction" }).format(
          codes.map(getLanguageName),
        )
      : "a limited set of languages";
  return `${model} transcribes ${languages} only. Choose Whisper for other languages.`;
}

/**
 * Non-blocking warning for an unsupported language/model combination.
 *
 * @param props - {@link LanguageSupportWarningProps}.
 * @returns The warning element, or null when the language is supported.
 */
export function LanguageSupportWarning({
  status,
  className,
}: LanguageSupportWarningProps): React.JSX.Element | null {
  if (status?.language_supported !== false) return null;

  return (
    <p
      role="status"
      className={cn("flex items-start gap-1.5 text-xs text-yellow-400", className)}
    >
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <span>{buildWarningText(status)}</span>
    </p>
  );
}
