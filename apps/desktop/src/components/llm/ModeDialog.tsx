/**
 * ModeDialog - create or edit an LLM mode.
 *
 * Opens as a modal dialog. Used both for creating new custom modes and for
 * editing the name, emoji, or prompt of an existing (custom) mode.
 *
 * The {text} placeholder is always shown as a non-editable chip below the
 * textarea so the user understands it is required and will be injected
 * automatically.
 */

import { useEffect, useState } from "react";
import { Copy, Save } from "lucide-react";

import type { LLMMode } from "@/types/api";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Spinner } from "@/components/ui/spinner";

/** Props for ModeDialog. */
export interface ModeDialogProps {
  /** Whether the dialog is open. */
  open: boolean;
  /** Called when the dialog should close. */
  onClose: () => void;
  /**
   * When provided, the dialog is in "edit" mode and pre-fills fields from
   * this mode. When undefined, it is in "create" mode.
   */
  mode?: LLMMode;
  /** Called with the form values when the user submits. */
  onSave: (values: { name: string; emoji: string; prompt_template: string }) => void;
  /** Whether a save mutation is in flight. */
  isSaving?: boolean;
  /**
   * When true, shows a read-only view of the mode (for built-in modes).
   * A "Use as template" button lets the user copy it into a new custom mode.
   */
  readOnly?: boolean;
  /**
   * Called when the user clicks "Use as template" in read-only mode.
   * Receives the mode's values pre-filled for a new custom mode.
   */
  onUseAsTemplate?: (values: { name: string; emoji: string; prompt_template: string }) => void;
}

const PLACEHOLDER_TEXT = `Example:
Rewrite the following transcription in a {your style} tone.
Fix grammar and remove filler words.
Return ONLY the rewritten text.

{text}`;

/** Modal dialog for creating, editing, or viewing an LLM mode. */
export function ModeDialog({
  open,
  onClose,
  mode,
  onSave,
  isSaving = false,
  readOnly = false,
  onUseAsTemplate,
}: ModeDialogProps) {
  const isEdit = mode !== undefined && !readOnly;

  const [name, setName] = useState("");
  const [emoji, setEmoji] = useState("✨");
  const [promptTemplate, setPromptTemplate] = useState("");

  // Sync form state when the dialog opens or mode changes.
  useEffect(() => {
    if (open) {
      setName(mode?.name ?? "");
      setEmoji(mode?.emoji ?? "✨");
      setPromptTemplate(mode?.prompt_template ?? "");
    }
  }, [open, mode]);

  const hasText = promptTemplate.includes("{text}");
  const canSave = name.trim().length > 0 && emoji.trim().length > 0 && hasText && !isSaving;

  function handleSubmit(e: React.SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canSave) return;
    onSave({
      name: name.trim(),
      emoji: emoji.trim(),
      prompt_template: promptTemplate.trim(),
    });
  }

  function insertTextPlaceholder() {
    setPromptTemplate((prev) => (prev ? `${prev}\n\n{text}` : "{text}"));
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg gap-0 p-0">
        <DialogHeader className="border-b border-border px-6 py-4">
          <DialogTitle>
            {readOnly
              ? `${mode?.emoji ?? ""} ${mode?.name ?? ""}`
              : isEdit
                ? `Edit "${mode.name}"`
                : "New Custom Mode"}
          </DialogTitle>
          <DialogDescription>
            {readOnly
              ? "Built-in transformation - read-only. Use as a template to create your own."
              : isEdit
                ? "Update the name, emoji, or prompt for this mode."
                : "Define a new LLM processing mode. You can create up to 10 custom modes."}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit}>
          <div className="flex flex-col gap-5 px-6 py-5">
            {/* ── Name + Emoji row ───────────────────────────────────── */}
            <div className="flex gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="mode-emoji" className="text-sm">
                  Emoji
                </Label>
                <Input
                  id="mode-emoji"
                  value={emoji}
                  onChange={(e) => setEmoji(e.currentTarget.value.slice(0, 4))}
                  className="w-16 text-center text-xl"
                  aria-label="Mode emoji icon"
                  maxLength={4}
                  readOnly={readOnly}
                  disabled={readOnly}
                />
              </div>
              <div className="flex flex-1 flex-col gap-1.5">
                <Label htmlFor="mode-name" className="text-sm">
                  Name {!readOnly && <span className="text-destructive">*</span>}
                </Label>
                <Input
                  id="mode-name"
                  value={name}
                  onChange={(e) => setName(e.currentTarget.value.slice(0, 50))}
                  placeholder="e.g. Executive Summary"
                  aria-label="Mode name"
                  maxLength={50}
                  readOnly={readOnly}
                  disabled={readOnly}
                />
              </div>
            </div>

            {/* ── Prompt template ────────────────────────────────────── */}
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="mode-prompt" className="text-sm">
                  Prompt template <span className="text-destructive">*</span>
                </Label>
                {!hasText && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-6 px-2 text-xs text-accent"
                    onClick={insertTextPlaceholder}
                  >
                    + Insert {"{text}"}
                  </Button>
                )}
              </div>
              <Textarea
                id="mode-prompt"
                value={promptTemplate}
                onChange={(e) => !readOnly && setPromptTemplate(e.currentTarget.value)}
                rows={8}
                placeholder={readOnly ? "" : PLACEHOLDER_TEXT}
                aria-label="Prompt template"
                className="font-mono text-sm leading-relaxed"
                readOnly={readOnly}
              />
              {/* ── Placeholder status ───────────────────────────────── */}
              <div className="flex items-center gap-2">
                <span
                  className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-xs ${
                    hasText ? "bg-accent/15 text-accent" : "bg-destructive/15 text-destructive"
                  }`}
                >
                  {"{text}"}
                </span>
                <p className="text-xs text-muted-foreground">
                  {hasText
                    ? "Your transcription will be inserted at this position"
                    : "Add {text} to your prompt - it marks where your transcription will be inserted"}
                </p>
              </div>
            </div>

            {/* ── Live preview ───────────────────────────────────────── */}
            {promptTemplate.trim() && (
              <div className="flex flex-col gap-1.5">
                <Label className="text-xs text-muted-foreground">Preview with sample text</Label>
                <div className="max-h-24 overflow-auto rounded-md border border-border bg-background px-3 py-2 font-mono text-xs text-muted-foreground leading-relaxed">
                  {promptTemplate.replace("{text}", '"the meeting is on friday at three pm"')}
                </div>
              </div>
            )}
          </div>

          <DialogFooter className="border-t border-border px-6 py-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={isSaving}>
              {readOnly ? "Close" : "Cancel"}
            </Button>
            {readOnly ? (
              <Button
                type="button"
                onClick={() =>
                  onUseAsTemplate?.({ name, emoji, prompt_template: promptTemplate })
                }
              >
                <Copy className="mr-1.5 h-3.5 w-3.5" />
                Use as template
              </Button>
            ) : (
              <Button type="submit" disabled={!canSave}>
                {isSaving ? (
                  <Spinner size={14} className="mr-1.5" />
                ) : (
                  <Save className="mr-1.5 h-3.5 w-3.5" />
                )}
                {isEdit ? "Save changes" : "Create mode"}
              </Button>
            )}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

