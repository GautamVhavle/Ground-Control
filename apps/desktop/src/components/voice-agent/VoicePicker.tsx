/**
 * VoicePicker - searchable, language-grouped radio list of Voice Agent voices,
 * with an inline preview button on every row.
 */

import { Play, Search, X } from "lucide-react";
import { useId, useMemo, useRef, useState } from "react";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Spinner } from "@/components/ui/spinner";
import { useVoicePreview } from "@/hooks/useVoicePreview";
import { cn } from "@/lib/utils";
import type { VoiceInfo } from "@/types/api";

/** Props of {@link VoicePicker}. */
export interface VoicePickerProps {
  /** All selectable voices. */
  voices: VoiceInfo[];
  /** Id of the selected voice. */
  value: string;
  /** Speaking speed used for previews. */
  speed: number;
  /** Called with the id of the newly selected voice. */
  onChange: (voiceId: string) => void;
}

interface VoiceGroup {
  label: string;
  beta: boolean;
  voices: VoiceInfo[];
}

const FOCUS_RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent";

function isEnglish(label: string): boolean {
  return label.toLowerCase().includes("english");
}

/** Every search term must be a prefix of some word ("male" must not match "female"). */
function matches(voice: VoiceInfo, query: string): boolean {
  if (query === "") return true;
  const words =
    `${voice.display_name} ${voice.id} ${voice.language_label} ${voice.language_code} ${voice.gender}`
      .toLowerCase()
      .split(/[\s_()-]+/)
      .filter(Boolean);
  return query
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .every((term) => words.some((word) => word.startsWith(term)));
}

/** Group by language label: English groups first (in backend order), the rest alphabetically. */
function groupVoices(voices: VoiceInfo[]): VoiceGroup[] {
  const groups = new Map<string, VoiceGroup>();
  for (const voice of voices) {
    const group = groups.get(voice.language_label);
    if (group) {
      group.voices.push(voice);
      group.beta = group.beta || voice.beta;
    } else {
      groups.set(voice.language_label, {
        label: voice.language_label,
        beta: voice.beta,
        voices: [voice],
      });
    }
  }
  const all = [...groups.values()];
  const english = all.filter((g) => isEnglish(g.label));
  const others = all
    .filter((g) => !isEnglish(g.label))
    .sort((a, b) => a.label.localeCompare(b.label));
  return [...english, ...others];
}

function GenderIcon({ gender }: { gender: VoiceInfo["gender"] }): React.JSX.Element {
  return (
    <svg
      viewBox="0 0 24 24"
      className={cn("h-3.5 w-3.5 shrink-0", gender === "female" ? "text-agent-rose" : "text-agent-cyan")}
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      aria-hidden="true"
    >
      {gender === "female" ? (
        <>
          <circle cx="12" cy="9" r="5" />
          <path d="M12 14v8M9 19h6" />
        </>
      ) : (
        <>
          <circle cx="10" cy="14" r="5" />
          <path d="M13.5 10.5 20 4M15 4h5v5" />
        </>
      )}
    </svg>
  );
}

/** Searchable radio list for choosing the Voice Agent's voice. */
export function VoicePicker({ voices, value, speed, onChange }: VoicePickerProps): React.JSX.Element {
  const [query, setQuery] = useState("");
  const { preview, pendingVoice } = useVoicePreview();
  const radios = useRef(new Map<string, HTMLDivElement>());
  const baseId = useId();

  const trimmed = query.trim();
  const groups = useMemo(
    () => groupVoices(voices.filter((v) => matches(v, trimmed))),
    [voices, trimmed],
  );
  const flat = groups.flatMap((g) => g.voices);
  const tabStopId = flat.some((v) => v.id === value) ? value : flat[0]?.id;

  function select(id: string): void {
    onChange(id);
    radios.current.get(id)?.focus();
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLDivElement>, id: string): void {
    const index = flat.findIndex((v) => v.id === id);
    let next: VoiceInfo | undefined;
    switch (event.key) {
      case "ArrowDown":
      case "ArrowRight":
        next = flat[(index + 1) % flat.length];
        break;
      case "ArrowUp":
      case "ArrowLeft":
        next = flat[(index - 1 + flat.length) % flat.length];
        break;
      case "Home":
        next = flat[0];
        break;
      case "End":
        next = flat[flat.length - 1];
        break;
      case " ":
      case "Enter":
        event.preventDefault();
        onChange(id);
        return;
      default:
        return;
    }
    event.preventDefault();
    if (next) select(next.id);
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="relative">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search voices or languages"
          aria-label="Search voices"
          className={cn("h-11 bg-background/40 pl-9", FOCUS_RING)}
        />
      </div>

      <ScrollArea className="h-64 rounded-lg border border-border bg-background/40">
        {voices.length === 0 ? (
          <p className="p-6 text-center text-sm text-muted-foreground">
            No voices are available yet. Install the voice engine to choose a voice.
          </p>
        ) : flat.length === 0 ? (
          <div className="flex flex-col items-center gap-2 p-6 text-center">
            <p className="text-sm text-muted-foreground">{`No voices match “${trimmed}”.`}</p>
            <Button
              variant="ghost"
              onClick={() => setQuery("")}
              className={cn("h-11 text-accent", FOCUS_RING)}
            >
              <X className="h-4 w-4" aria-hidden="true" />
              Clear search
            </Button>
          </div>
        ) : (
          <div role="radiogroup" aria-label="Voice" className="flex flex-col gap-3 p-2">
            {groups.map((group, groupIndex) => {
              const headerId = `${baseId}-group-${groupIndex}`;
              return (
                <div key={group.label} role="group" aria-labelledby={headerId}>
                  <div
                    id={headerId}
                    className="flex items-center gap-2 px-2 pb-1 pt-1 font-mono text-xs uppercase tracking-wider text-muted-foreground"
                  >
                    {group.label}
                    {group.beta && (
                      <span className="rounded-full border border-agent-amber/40 bg-agent-amber/10 px-1.5 py-px text-xs normal-case tracking-normal text-agent-amber">
                        Beta
                      </span>
                    )}
                  </div>
                  <div className="flex flex-col gap-1">
                    {group.voices.map((voice) => {
                      const checked = voice.id === value;
                      const genderLabel = voice.gender === "female" ? "female" : "male";
                      return (
                        <div
                          key={voice.id}
                          className={cn(
                            "flex items-center gap-1 overflow-hidden rounded-lg border pr-1",
                            checked
                              ? "border-accent/50 bg-accent/10"
                              : "border-transparent hover:bg-muted/60",
                          )}
                        >
                          <div
                            ref={(el) => {
                              if (el) radios.current.set(voice.id, el);
                              else radios.current.delete(voice.id);
                            }}
                            role="radio"
                            aria-checked={checked}
                            aria-label={`${voice.display_name}, ${genderLabel}${voice.grade ? `, grade ${voice.grade}` : ""}`}
                            tabIndex={voice.id === tabStopId ? 0 : -1}
                            onClick={() => select(voice.id)}
                            onKeyDown={(e) => handleKeyDown(e, voice.id)}
                            className={cn(
                              "flex min-h-11 flex-1 cursor-pointer select-none items-center gap-3 rounded-md px-3",
                              FOCUS_RING,
                            )}
                          >
                            <span
                              aria-hidden="true"
                              className={cn(
                                "flex h-4 w-4 shrink-0 items-center justify-center rounded-full border",
                                checked ? "border-accent" : "border-muted-foreground/50",
                              )}
                            >
                              {checked && <span className="h-2 w-2 rounded-full bg-accent" />}
                            </span>
                            <span className="truncate text-sm text-foreground">
                              {voice.display_name}
                            </span>
                            <GenderIcon gender={voice.gender} />
                            {voice.grade && (
                              <span
                                aria-hidden="true"
                                className="rounded border border-border bg-muted px-1.5 font-mono text-xs text-muted-foreground"
                              >
                                {voice.grade}
                              </span>
                            )}
                          </div>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            onClick={() => preview(voice.id, speed)}
                            disabled={pendingVoice !== null}
                            aria-label={`Preview ${voice.display_name}`}
                            title={`Preview ${voice.display_name}`}
                            className={cn(
                              "h-10 w-10 shrink-0 rounded-lg text-muted-foreground hover:bg-white/[0.07] hover:text-agent-cyan",
                              FOCUS_RING,
                            )}
                          >
                            {pendingVoice === voice.id ? (
                              <Spinner size={14} aria-hidden="true" />
                            ) : (
                              <Play className="h-4 w-4" aria-hidden="true" />
                            )}
                          </Button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </ScrollArea>
    </div>
  );
}
