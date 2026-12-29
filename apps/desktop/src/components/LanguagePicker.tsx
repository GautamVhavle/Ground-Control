/**
 * LanguagePicker - a simple two-option language selector for transcription.
 *
 * Supports English and German. Rendered as an inline select, no dialog needed.
 */

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface LanguagePickerProps {
  /** Currently selected language code: "en" or "de". */
  value: string;
  /** Called when the user selects a language. */
  onSelect: (code: string) => void;
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

/**
 * Renders a select with English and German as the two transcription language options.
 */
export function LanguagePicker({ value, onSelect }: LanguagePickerProps) {
  return (
    <Select value={value} onValueChange={onSelect} aria-label="Transcription language">
      <SelectTrigger className="w-36">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="en">English</SelectItem>
        <SelectItem value="de">German</SelectItem>
        <SelectItem value="hi">Hindi</SelectItem>
      </SelectContent>
    </Select>
  );
}

