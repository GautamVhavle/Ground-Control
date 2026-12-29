/**
 * VoiceAgentSettingsDialog - personality, voice, memory and playback settings for
 * the Ground Control Voice Agent.
 *
 * Edits are kept in a local draft and only sent to the backend on Save. Closing
 * with unsaved changes asks for confirmation.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  AudioLines,
  BrainCircuit,
  MessagesSquare,
  RefreshCw,
  RotateCcw,
  Speaker,
  Trash2,
} from "lucide-react";
import { useId, useState } from "react";
import type * as React from "react";

import { describeError } from "@/components/voice-agent/agentFormat";
import { VoicePicker } from "@/components/voice-agent/VoicePicker";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import {
  fetchAgentStatus,
  fetchAudioOutputDevices,
  fetchSettings,
  fetchVoices,
  patchSettings,
  resetConversation,
} from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import {
  HttpError,
  type AnswerLength,
  type AudioOutputDeviceInfo,
  type VoiceAgentSettings,
} from "@/types/api";

/** Props of {@link VoiceAgentSettingsDialog}. */
export interface VoiceAgentSettingsDialogProps {
  /** Whether the dialog is shown. */
  open: boolean;
  /** Called when the dialog wants to open or close (after any unsaved-changes prompt). */
  onOpenChange: (open: boolean) => void;
}

const MAX_PROMPT_CHARS = 8000;
const SAME_AS_AUDIO_OUTPUT = "__same_as_audio_output__";
const FOCUS_RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent";

const IDLE_RESET_OPTIONS: { minutes: number; label: string }[] = [
  { minutes: 0, label: "Never" },
  { minutes: 5, label: "5 minutes" },
  { minutes: 15, label: "15 minutes" },
  { minutes: 30, label: "30 minutes" },
  { minutes: 60, label: "1 hour" },
  { minutes: 240, label: "4 hours" },
];

const ANSWER_LENGTHS: { value: AnswerLength; label: string; hint: string }[] = [
  { value: "short", label: "Short", hint: "A sentence or two" },
  { value: "balanced", label: "Balanced", hint: "A short paragraph" },
  { value: "detailed", label: "Detailed", hint: "Thorough answers" },
];

function sameSettings(a: VoiceAgentSettings, b: VoiceAgentSettings): boolean {
  return (Object.keys(a) as (keyof VoiceAgentSettings)[]).every((key) => a[key] === b[key]);
}

// ---------------------------------------------------------------------------
// Small building blocks
// ---------------------------------------------------------------------------

interface SectionProps {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  children: React.ReactNode;
}

function Section({ icon: Icon, title, children }: SectionProps): React.JSX.Element {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4">
      <h3
        id={headingId}
        className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-widest text-agent-violet"
      >
        <Icon className="h-3.5 w-3.5" aria-hidden="true" />
        {title}
      </h3>
      {children}
    </section>
  );
}

interface RangeFieldProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  display: string;
  hint?: string;
  onChange: (value: number) => void;
}

function RangeField({
  label,
  value,
  min,
  max,
  step,
  display,
  hint,
  onChange,
}: RangeFieldProps): React.JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-medium text-foreground">{label}</span>
        <output className="font-mono text-sm tabular-nums text-agent-cyan">{display}</output>
      </div>
      <input
        type="range"
        aria-label={label}
        aria-valuetext={display}
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className={cn("h-11 w-full cursor-pointer bg-transparent accent-accent", FOCUS_RING)}
      />
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

interface SwitchRowProps {
  label: string;
  description?: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
}

function SwitchRow({
  label,
  description,
  checked,
  onCheckedChange,
}: SwitchRowProps): React.JSX.Element {
  const id = useId();
  return (
    <div className="flex min-h-11 items-center justify-between gap-4">
      <div className="flex flex-col gap-0.5">
        <Label htmlFor={id} className="cursor-pointer leading-snug">
          {label}
        </Label>
        {description && <p className="text-xs text-muted-foreground">{description}</p>}
      </div>
      <Switch
        id={id}
        checked={checked}
        onCheckedChange={onCheckedChange}
        className={FOCUS_RING}
      />
    </div>
  );
}

interface AnswerLengthControlProps {
  value: AnswerLength;
  onChange: (value: AnswerLength) => void;
}

function AnswerLengthControl({ value, onChange }: AnswerLengthControlProps): React.JSX.Element {
  const labelId = useId();

  function handleKeyDown(event: React.KeyboardEvent<HTMLButtonElement>, index: number): void {
    let nextIndex: number;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      nextIndex = (index + 1) % ANSWER_LENGTHS.length;
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      nextIndex = (index - 1 + ANSWER_LENGTHS.length) % ANSWER_LENGTHS.length;
    } else {
      return;
    }
    event.preventDefault();
    const next = ANSWER_LENGTHS[nextIndex];
    if (!next) return;
    onChange(next.value);
    const group = event.currentTarget.parentElement;
    const target = group?.querySelectorAll<HTMLButtonElement>('[role="radio"]')[nextIndex];
    target?.focus();
  }

  return (
    <div className="flex flex-col gap-2">
      <span id={labelId} className="text-sm font-medium text-foreground">
        Answer length
      </span>
      <div
        role="radiogroup"
        aria-labelledby={labelId}
        className="grid grid-cols-3 gap-1 rounded-xl border border-border bg-background/50 p-1"
      >
        {ANSWER_LENGTHS.map((option, index) => {
          const checked = option.value === value;
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={checked}
              tabIndex={checked ? 0 : -1}
              onClick={() => onChange(option.value)}
              onKeyDown={(e) => handleKeyDown(e, index)}
              className={cn(
                "flex min-h-11 flex-col items-center justify-center rounded-lg px-2 py-1.5 text-sm transition-opacity",
                checked
                  ? "bg-gradient-to-br from-accent/30 to-agent-violet/30 font-semibold text-foreground"
                  : "text-muted-foreground opacity-80 hover:opacity-100",
                FOCUS_RING,
              )}
            >
              {option.label}
              <span className="text-xs font-normal text-muted-foreground">{option.hint}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function SettingsSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-label="Loading Voice Agent settings" className="flex flex-col gap-4 py-2">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="flex flex-col gap-2">
          <div className="h-3 w-28 animate-pulse rounded bg-muted" />
          <div className="h-16 animate-pulse rounded-lg bg-muted/70" />
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Dialog
// ---------------------------------------------------------------------------

/** Dialog for editing the `voice_agent` settings section. */
export function VoiceAgentSettingsDialog({
  open,
  onOpenChange,
}: VoiceAgentSettingsDialogProps): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();

  const settingsQuery = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
    enabled: open,
  });
  const voicesQuery = useQuery({
    queryKey: ["agent-voices", backendUrl],
    queryFn: () => fetchVoices(backendUrl),
    enabled: open,
  });
  const statusQuery = useQuery({
    queryKey: ["agent-status", backendUrl],
    queryFn: () => fetchAgentStatus(backendUrl),
    enabled: open,
  });
  const devicesQuery = useQuery({
    queryKey: ["audio-output-devices", backendUrl],
    queryFn: () => fetchAudioOutputDevices(backendUrl),
    enabled: open,
  });

  /** Local edits; null means "no edits yet - show the saved settings". */
  const [draft, setDraft] = useState<VoiceAgentSettings | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const saved = settingsQuery.data?.voice_agent;
  const form = draft ?? saved ?? null;
  const dirty = draft !== null && saved !== undefined && !sameSettings(draft, saved);

  function update(patch: Partial<VoiceAgentSettings>): void {
    if (!form) return;
    setDraft({ ...form, ...patch });
    setSaveError(null);
  }

  function close(): void {
    setDraft(null);
    setSaveError(null);
    onOpenChange(false);
  }

  function requestClose(): void {
    if (dirty && !window.confirm("Discard your unsaved Voice Agent changes?")) return;
    close();
  }

  const saveMutation = useMutation({
    mutationFn: (values: VoiceAgentSettings) =>
      patchSettings({ voice_agent: values }, backendUrl),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
      notify.success("Voice Agent settings saved");
      close();
    },
    onError: (error) => {
      setSaveError(
        error instanceof HttpError && error.status === 422
          ? error.message
          : `Couldn't save settings: ${describeError(error)}`,
      );
    },
  });

  const clearMutation = useMutation({
    mutationFn: () => resetConversation(backendUrl),
    onSuccess: () => notify.success("Conversation cleared", "The Voice Agent starts fresh."),
    onError: (error) => notify.error("Couldn't clear the conversation", describeError(error)),
  });

  const defaultPrompt = statusQuery.data?.default_system_prompt;
  const devices: AudioOutputDeviceInfo[] = devicesQuery.data?.devices ?? [];
  const idleOptions =
    form && !IDLE_RESET_OPTIONS.some((o) => o.minutes === form.idle_reset_minutes)
      ? [
          ...IDLE_RESET_OPTIONS,
          { minutes: form.idle_reset_minutes, label: `${form.idle_reset_minutes} minutes` },
        ]
      : IDLE_RESET_OPTIONS;
  const unknownDevice =
    form?.output_device_id != null &&
    devicesQuery.isSuccess &&
    !devices.some((d) => d.id === form.output_device_id);

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) onOpenChange(true);
        else requestClose();
      }}
    >
      <DialogContent className="max-w-2xl gap-0 overflow-hidden p-0">
        <DialogHeader className="relative border-b border-border px-6 pb-4 pt-6">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-agent-aurora" />
          <DialogTitle className="relative">Voice Agent settings</DialogTitle>
          <DialogDescription className="relative">
            Shape how the agent sounds, what it remembers and how it plays back.
          </DialogDescription>
        </DialogHeader>

        <div className="max-h-[65vh] overflow-y-auto px-6 py-5">
          {settingsQuery.isPending ? (
            <SettingsSkeleton />
          ) : settingsQuery.isError || !form ? (
            <div
              role="alert"
              className="flex flex-col items-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6 text-center"
            >
              <AlertTriangle className="h-6 w-6 text-destructive" aria-hidden="true" />
              <p className="text-sm text-foreground">Couldn't load the Voice Agent settings.</p>
              <p className="text-xs text-muted-foreground">
                {describeError(settingsQuery.error)}
              </p>
              <Button
                variant="outline"
                onClick={() => void settingsQuery.refetch()}
                className={cn("h-11", FOCUS_RING)}
              >
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                Retry
              </Button>
            </div>
          ) : (
            <div className="flex flex-col gap-8">
              {/* ── Personality ─────────────────────────────────────────── */}
              <Section icon={BrainCircuit} title="Personality">
                <div className="flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label htmlFor="voice-agent-system-prompt">System prompt</Label>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        if (defaultPrompt !== undefined) update({ system_prompt: defaultPrompt });
                      }}
                      disabled={defaultPrompt === undefined}
                      className={cn("h-11 text-muted-foreground hover:text-foreground", FOCUS_RING)}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      Reset to default
                    </Button>
                  </div>
                  <Textarea
                    id="voice-agent-system-prompt"
                    value={form.system_prompt}
                    maxLength={MAX_PROMPT_CHARS}
                    rows={6}
                    onChange={(e) => update({ system_prompt: e.target.value })}
                    aria-describedby="voice-agent-system-prompt-count"
                    className={cn("resize-y bg-background/50 font-mono text-xs leading-relaxed", FOCUS_RING)}
                  />
                  <p
                    id="voice-agent-system-prompt-count"
                    className={cn(
                      "self-end font-mono text-xs tabular-nums",
                      form.system_prompt.length >= MAX_PROMPT_CHARS
                        ? "text-agent-amber"
                        : "text-muted-foreground",
                    )}
                  >
                    {`${form.system_prompt.length}/${MAX_PROMPT_CHARS}`}
                  </p>
                </div>
              </Section>

              {/* ── Voice ───────────────────────────────────────────────── */}
              <Section icon={AudioLines} title="Voice">
                {voicesQuery.isPending ? (
                  <div
                    role="status"
                    aria-label="Loading voices"
                    className="h-64 animate-pulse rounded-lg bg-muted/70"
                  />
                ) : voicesQuery.isError ? (
                  <div className="flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-2">
                    <p className="text-sm text-foreground">Couldn't load the voices.</p>
                    <Button
                      variant="outline"
                      onClick={() => void voicesQuery.refetch()}
                      className={cn("h-11", FOCUS_RING)}
                    >
                      Retry voices
                    </Button>
                  </div>
                ) : (
                  <VoicePicker
                    voices={voicesQuery.data}
                    value={form.voice}
                    speed={form.speed}
                    onChange={(voice) => update({ voice })}
                  />
                )}
                <RangeField
                  label="Speaking speed"
                  min={0.5}
                  max={2}
                  step={0.05}
                  value={form.speed}
                  display={`${form.speed.toFixed(2)}×`}
                  onChange={(speed) => update({ speed })}
                />
                <AnswerLengthControl
                  value={form.answer_length}
                  onChange={(answer_length) => update({ answer_length })}
                />
              </Section>

              {/* ── Memory & context ────────────────────────────────────── */}
              <Section icon={MessagesSquare} title="Memory & context">
                <RangeField
                  label="Memory"
                  min={1}
                  max={10}
                  step={1}
                  value={form.memory_turns}
                  display={`${form.memory_turns}`}
                  hint={`Remembers the last ${form.memory_turns} ${form.memory_turns === 1 ? "exchange" : "exchanges"} (default 5)`}
                  onChange={(memory_turns) => update({ memory_turns })}
                />
                <div className="flex flex-col gap-2">
                  <Label htmlFor="voice-agent-idle-reset">Start a new conversation after</Label>
                  <Select
                    value={String(form.idle_reset_minutes)}
                    onValueChange={(v) => update({ idle_reset_minutes: Number(v) })}
                  >
                    <SelectTrigger
                      id="voice-agent-idle-reset"
                      className={cn("h-11 bg-background/50", FOCUS_RING)}
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {idleOptions.map((o) => (
                        <SelectItem key={o.minutes} value={String(o.minutes)}>
                          {o.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <SwitchRow
                  label="Use copied text, screenshots and documents"
                  description="Your clipboard is attached to the question as context."
                  checked={form.include_clipboard_context}
                  onCheckedChange={(v) => update({ include_clipboard_context: v })}
                />
                <SwitchRow
                  label="Remember the last screenshot for follow-ups"
                  checked={form.remember_last_image}
                  onCheckedChange={(v) => update({ remember_last_image: v })}
                />
                <SwitchRow
                  label="Stop speaking when I press the hotkey"
                  checked={form.interrupt_on_hotkey}
                  onCheckedChange={(v) => update({ interrupt_on_hotkey: v })}
                />
                <Button
                  variant="outline"
                  onClick={() => clearMutation.mutate()}
                  disabled={clearMutation.isPending}
                  className={cn("h-11 self-start", FOCUS_RING)}
                >
                  {clearMutation.isPending ? (
                    <Spinner size={14} aria-hidden="true" />
                  ) : (
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  )}
                  Clear conversation now
                </Button>
              </Section>

              {/* ── Playback ────────────────────────────────────────────── */}
              <Section icon={Speaker} title="Playback">
                <div className="flex flex-col gap-2">
                  <Label htmlFor="voice-agent-output-device">Output device</Label>
                  <Select
                    value={form.output_device_id ?? SAME_AS_AUDIO_OUTPUT}
                    onValueChange={(v) =>
                      update({ output_device_id: v === SAME_AS_AUDIO_OUTPUT ? null : v })
                    }
                  >
                    <SelectTrigger
                      id="voice-agent-output-device"
                      className={cn("h-11 bg-background/50", FOCUS_RING)}
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value={SAME_AS_AUDIO_OUTPUT}>Same as audio output</SelectItem>
                      {devices.map((d) => (
                        <SelectItem key={d.id} value={d.id}>
                          {d.is_default ? `${d.name} (system default)` : d.name}
                        </SelectItem>
                      ))}
                      {unknownDevice && form.output_device_id !== null && (
                        <SelectItem value={form.output_device_id}>Unavailable device</SelectItem>
                      )}
                    </SelectContent>
                  </Select>
                  {devicesQuery.isError && (
                    <p className="text-xs text-destructive">
                      Couldn't list output devices. The agent will use your audio output.
                    </p>
                  )}
                </div>
                <RangeField
                  label="Volume"
                  min={0}
                  max={100}
                  step={1}
                  value={Math.round(form.volume * 100)}
                  display={`${Math.round(form.volume * 100)}%`}
                  onChange={(pct) => update({ volume: pct / 100 })}
                />
                <SwitchRow
                  label="Show live captions"
                  description="Show the answer as text while it is spoken."
                  checked={form.show_captions}
                  onCheckedChange={(v) => update({ show_captions: v })}
                />
              </Section>
            </div>
          )}
        </div>

        <DialogFooter className="flex-col gap-3 border-t border-border bg-background/40 px-6 py-4 sm:flex-row sm:items-center sm:space-x-0">
          <div className="min-h-5 flex-1">
            {saveError !== null && (
              <p role="alert" className="flex items-start gap-1.5 text-sm text-destructive">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                {saveError}
              </p>
            )}
            {saveError === null && dirty && (
              <p className="text-xs text-muted-foreground">You have unsaved changes.</p>
            )}
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={requestClose} className={cn("h-11", FOCUS_RING)}>
              Cancel
            </Button>
            <Button
              onClick={() => {
                if (form) saveMutation.mutate(form);
              }}
              disabled={!dirty || saveMutation.isPending}
              aria-busy={saveMutation.isPending}
              className={cn(
                "h-11 min-w-24 bg-gradient-to-r from-accent to-agent-violet text-foreground hover:opacity-90",
                FOCUS_RING,
              )}
            >
              {saveMutation.isPending && (
                <Spinner size={14} className="text-foreground" aria-hidden="true" />
              )}
              Save
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
