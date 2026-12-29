/** Compact Settings-style row for a dictation transformation. */

import {
  BriefcaseBusiness,
  Coffee,
  Eye,
  MessageCircle,
  PenLine,
  Pin,
  SquareTerminal,
  Star,
  Trash2,
  WandSparkles,
  type LucideIcon,
} from "lucide-react";

import type { LLMMode } from "@/types/api";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface ModeCardProps {
  mode: LLMMode;
  onActivate: (mode: LLMMode) => void;
  onToggleFavourite: (mode: LLMMode) => void;
  onTogglePin: (mode: LLMMode) => void;
  onDelete?: (mode: LLMMode) => void;
  onEdit?: (mode: LLMMode) => void;
  onView?: (mode: LLMMode) => void;
  isLoading?: boolean;
}

const ICONS: Record<string, LucideIcon> = {
  default: WandSparkles,
  professional: BriefcaseBusiness,
  friendly: MessageCircle,
  casual: Coffee,
  technical: SquareTerminal,
};

const DESCRIPTIONS: Record<string, string> = {
  default: "Clean punctuation, remove filler words and repair obvious slips.",
  professional: "Formal, concise and ready for work.",
  friendly: "Warm and approachable without changing the facts.",
  casual: "Relaxed, natural wording with contractions.",
  technical: "Keeps terminology exact and tightens the phrasing.",
};

function truncate(text: string, maxLen: number): string {
  return text.length > maxLen ? `${text.slice(0, maxLen)}…` : text;
}

function promptPreview(template: string): string {
  return truncate(
    template
      .replace(/\{text\}/g, "…")
      .replace(/\{instruction\}/g, "…")
      .trim(),
    150,
  );
}

export function ModeCard({
  mode,
  onActivate,
  onToggleFavourite,
  onTogglePin,
  onDelete,
  onEdit,
  onView,
  isLoading = false,
}: ModeCardProps): React.JSX.Element {
  const Icon = ICONS[mode.id] ?? PenLine;

  return (
    <div
      className={cn("settings-row group", mode.is_active && "bg-[#0A84FF]/[0.055]")}
      data-active={mode.is_active ? "true" : "false"}
    >
      <button
        type="button"
        disabled={isLoading}
        onClick={() => onActivate(mode)}
        aria-pressed={mode.is_active}
        aria-label={`Activate ${mode.name} mode`}
        className="flex min-w-0 flex-1 items-center gap-3 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-60"
      >
        <span className="settings-icon" data-tone={mode.is_active ? "accent" : undefined} aria-hidden>
          <Icon className="h-[15px] w-[15px]" strokeWidth={1.8} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2">
            <span className="settings-title">{mode.name}</span>
            {mode.is_active && (
              <span className="inline-flex items-center gap-1 text-[10px] font-medium text-[#64b5ff]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#0A84FF]" aria-hidden />
                Active
              </span>
            )}
            {mode.is_pinned && !mode.is_active && (
              <span className="rounded bg-white/[0.055] px-1.5 py-0.5 text-[9px] font-medium text-zinc-500">
                Dashboard
              </span>
            )}
          </span>
          <span className="settings-description line-clamp-2 block max-w-[620px]">
            {DESCRIPTIONS[mode.id] ?? promptPreview(mode.prompt_template)}
          </span>
        </span>
      </button>

      <div className="flex shrink-0 items-center gap-0.5">
        <Button
          variant="ghost"
          size="icon"
          className={cn(
            "h-7 w-7 rounded-md",
            mode.is_favourite ? "text-[#FFD60A]" : "text-zinc-500 opacity-0 group-hover:opacity-100 focus-visible:opacity-100",
          )}
          onClick={() => onToggleFavourite(mode)}
          disabled={isLoading}
          aria-label={mode.is_favourite ? "Remove from favourites" : "Add to favourites"}
          title={mode.is_favourite ? "Remove from favourites" : "Add to favourites"}
        >
          <Star className={cn("h-3.5 w-3.5", mode.is_favourite && "fill-current")} />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className={cn(
            "h-7 w-7 rounded-md",
            mode.is_pinned
              ? "text-zinc-500 group-hover:text-[#64b5ff]"
              : "text-zinc-500 opacity-0 group-hover:opacity-100 focus-visible:opacity-100",
          )}
          onClick={() => onTogglePin(mode)}
          disabled={isLoading}
          aria-label={mode.is_pinned ? "Unpin from Dashboard" : "Pin to Dashboard"}
          title={mode.is_pinned ? "Unpin from Dashboard" : "Pin to Dashboard"}
        >
          <Pin className={cn("h-3.5 w-3.5", mode.is_pinned && "fill-current")} />
        </Button>
        {mode.is_builtin && onView && (
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 rounded-md text-zinc-500"
            onClick={() => onView(mode)}
            disabled={isLoading}
            aria-label={`View ${mode.name} prompt`}
            title="View prompt"
          >
            <Eye className="h-3.5 w-3.5" />
          </Button>
        )}
        {!mode.is_builtin && onEdit && (
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 rounded-md text-zinc-500"
            onClick={() => onEdit(mode)}
            disabled={isLoading}
            aria-label={`Edit ${mode.name}`}
            title="Edit mode"
          >
            <PenLine className="h-3.5 w-3.5" />
          </Button>
        )}
        {!mode.is_builtin && onDelete && (
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 rounded-md text-zinc-500 hover:text-destructive"
            onClick={() => onDelete(mode)}
            disabled={isLoading}
            aria-label={`Delete ${mode.name}`}
            title="Delete mode"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        )}
      </div>
    </div>
  );
}
