/** Compact transcription-language selector that follows the loaded speech model. */

import { SPEECH_LANGUAGE_CODES, getLanguageName } from "@/lib/languages";
import { cn } from "@/lib/utils";

interface LanguagePickerProps {
  value: string;
  onSelect: (code: string) => void;
  /** Languages supported by the active model. Omit to show the full speech list. */
  languages?: readonly string[] | null;
  /** Show the Auto-detect option for engines that can detect the spoken language. */
  allowAuto?: boolean;
  compact?: boolean;
  className?: string;
  ariaLabel?: string;
}

export function LanguagePicker({
  value,
  onSelect,
  languages,
  allowAuto = false,
  compact = false,
  className,
  ariaLabel = "Transcription language",
}: LanguagePickerProps): React.JSX.Element {
  const codes = new Set(languages && languages.length > 0 ? languages : SPEECH_LANGUAGE_CODES);
  if (value && value !== "auto") codes.add(value);
  if (value === "auto") codes.add("auto");
  if (allowAuto) codes.add("auto");
  const options = [...codes].sort((a, b) => {
    if (a === "auto") return -1;
    if (b === "auto") return 1;
    return getLanguageName(a).localeCompare(getLanguageName(b));
  });

  return (
    <select
      value={value}
      onChange={(event) => onSelect(event.currentTarget.value)}
      aria-label={ariaLabel}
      className={cn(
        "rounded-md border border-white/[0.09] bg-[#191a1f] text-zinc-200 outline-none transition-colors hover:border-white/[0.16] focus:ring-2 focus:ring-[#0A84FF]/50",
        compact ? "h-7 max-w-40 px-2 text-[11px]" : "h-9 w-48 px-2.5 text-xs",
        className,
      )}
    >
      {options.map((code) => (
        <option key={code} value={code}>
          {code === "auto" ? "Auto-detect" : getLanguageName(code)}
        </option>
      ))}
    </select>
  );
}
