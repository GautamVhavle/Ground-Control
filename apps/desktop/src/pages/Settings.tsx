/**
 * Settings page - tabbed configuration interface for all app preferences.
 */

import { useCallback, useState, useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import { fetchSettings, patchSettings, updateHotkey, deleteHotkey } from "@/services/http";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { LanguagePicker } from "@/components/LanguagePicker";
import { LanguageSupportWarning } from "@/components/speech/LanguageSupportWarning";
import { useSpeechStatus } from "@/hooks/useSpeechStatus";
import { useAppVersion } from "@/hooks/useAppVersion";
import { UpdateCard } from "@/components/updates/UpdateCard";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { RotateCcw, PictureInPicture2, Mic2, BrainCircuit, ChartNoAxesColumn, Code2 } from "lucide-react";
import { invoke } from "@tauri-apps/api/core";
import { MacPermissionsCard } from "@/components/settings/MacPermissionsCard";
import { isMacOS, keyDisplayLabel } from "@/lib/platform";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";
import type { SettingsPatch } from "@/types/api";

interface SettingRowProps {
  label: string;
  description?: string;
  children: React.ReactNode;
}

function SettingRow({ label, description, children }: SettingRowProps) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div className="flex-1">
        <p className="text-sm font-medium text-foreground">{label}</p>
        {description && <p className="text-xs text-muted-foreground">{description}</p>}
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

function SettingsSection({
  title,
  children,
  className,
}: {
  title: string;
  children: React.ReactNode;
  className?: string;
}): React.JSX.Element {
  return (
    <section className={className}>
      <h2 className="mb-2 px-1 text-[11px] font-semibold uppercase tracking-[0.11em] text-muted-foreground">
        {title}
      </h2>
      {children}
    </section>
  );
}

function keyboardEventToCombination(e: KeyboardEvent, allowBareOption = false): string | null {
  const parts: string[] = [];
  if (e.ctrlKey) parts.push("ctrl");
  if (e.altKey) parts.push("alt");
  if (e.shiftKey) parts.push("shift");
  if (e.metaKey) parts.push("win");

  const key = e.key.toLowerCase();
  if (["control", "shift", "alt", "meta"].includes(key)) {
    // On macOS, holding Option alone is a first-class press-and-hold binding.
    if (
      allowBareOption &&
      key === "alt" &&
      !e.ctrlKey &&
      !e.shiftKey &&
      !e.metaKey
    ) {
      return "alt";
    }
    return null;
  }

  if (parts.length === 0) return null;

  const normalizedKey = key === " " ? "space" : key;
  parts.push(normalizedKey);
  return parts.join("+");
}

interface HotkeyRecorderProps {
  action: string;
  currentCombination: string | null;
  backendUrl: string;
  onUpdated: () => void;
}

function HotkeyRecorder({
  action,
  currentCombination,
  backendUrl,
  onUpdated,
}: HotkeyRecorderProps) {
  const [recording, setRecording] = useState(false);
  const [pendingKeys, setPendingKeys] = useState<string | null>(null);
  // Use a ref so the keydown handler always sees the current recording state
  // without needing to be re-registered. Avoids stale closure issues in the
  // Tauri production webview.
  const recordingRef = useRef(false);
  const inputRef = useRef<HTMLButtonElement>(null);

  const saveMutation = useMutation({
    mutationFn: (combination: string) => updateHotkey(action, combination, backendUrl),
    onSuccess: () => {
      setPendingKeys(null);
      notify.success("Hotkey updated");
      onUpdated();
    },
    onError: (err: Error) => {
      setPendingKeys(null);
      notify.error("Failed to update hotkey", err.message);
    },
  });

  const removeMutation = useMutation({
    mutationFn: () => deleteHotkey(action, backendUrl),
    onSuccess: () => {
      setPendingKeys(null);
      notify.info("Hotkey removed");
      onUpdated();
    },
    onError: (err: Error) => notify.error("Failed to remove hotkey", err.message),
  });

  // Keep ref in sync with state
  useEffect(() => {
    recordingRef.current = recording;
  }, [recording]);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent): void {
      if (!recordingRef.current) return;
      e.preventDefault();
      e.stopPropagation();

      if (e.key === "Escape") {
        recordingRef.current = false;
        setRecording(false);
        setPendingKeys(null);
        return;
      }

      const combo = keyboardEventToCombination(e, action === "record" && isMacOS());
      if (combo) {
        recordingRef.current = false;
        setRecording(false);
        setPendingKeys(combo);
        saveMutation.mutate(combo);
      }
    }

    window.addEventListener("keydown", handleKeyDown, true);
    return () => window.removeEventListener("keydown", handleKeyDown, true);
    // saveMutation intentionally omitted - mutate is stable across renders
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const displayValue = pendingKeys ?? currentCombination;
  const displayParts = displayValue ? displayValue.split("+").map((k) => keyDisplayLabel(k)) : null;

  return (
    <div className="flex items-center gap-2">
      <Button
        ref={inputRef}
        variant={recording ? "default" : "outline"}
        size="sm"
        className={`font-mono ${recording ? "animate-pulse" : ""}`}
        onClick={() => {
          const next = !recording;
          recordingRef.current = next;
          setRecording(next);
          if (next) setPendingKeys(null);
        }}
        aria-label={`${recording ? "Cancel recording" : "Record"} ${action} hotkey`}
      >
        {recording ? "Press keys…" : displayParts ? displayParts.join(" + ") : "Not set"}
      </Button>
      {recording && (
        <span className="text-xs text-muted-foreground">
          {isMacOS()
            ? action === "record"
              ? "Option alone, or Cmd/Option/Shift + key"
              : "Cmd/Option/Shift + key"
            : "Ctrl/Alt/Shift + key"}
        </span>
      )}
      {currentCombination && !recording && (
        <Button
          variant="ghost"
          size="sm"
          className="text-destructive hover:text-destructive"
          onClick={() => removeMutation.mutate()}
          disabled={removeMutation.isPending}
          aria-label={`Remove ${action} hotkey`}
        >
          Remove
        </Button>
      )}
    </div>
  );
}

/** Props for {@link UpdatesGroup}. */
interface UpdatesGroupProps {
  /** Installed application version. */
  installedVersion: string | null;
  /** Whether the installed version is still loading. */
  versionLoading: boolean;
  autoCheck: boolean;
  onAutoCheckChange: (enabled: boolean) => void;
}

/** Displays the installed version with production update controls. */
function UpdatesGroup({
  installedVersion,
  versionLoading,
  autoCheck,
  onAutoCheckChange,
}: UpdatesGroupProps) {
  return (
    <div className="mt-6">
      <UpdateCard
        installedVersion={installedVersion}
        versionLoading={versionLoading}
        autoCheck={autoCheck}
        onAutoCheckChange={onAutoCheckChange}
      />
    </div>
  );
}

/** Settings page - all app preferences across organized tabs. */
export function Settings() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();

  const { data: settings, isLoading } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });

  const { data: speechStatus } = useSpeechStatus();
  const { version: appVersion, isLoading: versionLoading } = useAppVersion();

  const mutation = useMutation({
    mutationFn: (patch: SettingsPatch) => patchSettings(patch, backendUrl),
    onSuccess: (updated, patch) => {
      queryClient.setQueryData(["settings", backendUrl], updated);
      // language_supported is computed server-side from the configured language.
      if (patch.speech?.language !== undefined) {
        void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
      }
    },
    onError: (err: Error) => notify.error("Failed to save setting", err.message),
  });

  const patch = useCallback((p: SettingsPatch) => mutation.mutate(p), [mutation]);

  const restartOnboarding = useMutation({
    mutationFn: () => patchSettings({ general: { onboarding_completed: false } }, backendUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] });
      navigate("onboarding");
    },
    onError: (err: Error) => notify.error("Failed to restart setup", err.message),
  });

  const restartOverlay = useMutation({
    mutationFn: () => invoke<void>("reopen_overlay"),
    onError: (err: Error) => notify.error("Failed to reopen overlay", err.message),
  });

  if (isLoading || !settings) {
    return (
      <PageShell>
        <PageHeader title="Settings" description="Application preferences" />
        <div className="flex items-center gap-3 py-8">
          <Spinner size={20} />
          <p className="text-sm text-muted-foreground">Loading settings...</p>
        </div>
      </PageShell>
    );
  }

  return (
    <PageShell>
      <PageHeader
        title="Settings"
        description={
          <span className="flex items-center gap-2 text-[13px] text-muted-foreground">
            <span>Application preferences</span>
            <span aria-hidden>·</span>
            {versionLoading ? (
              <span
                aria-hidden
                className="h-3 w-12 rounded bg-muted/60 motion-safe:animate-pulse"
              />
            ) : (
              <span
                className="font-mono text-xs"
                aria-label={appVersion ? `Application version ${appVersion}` : "Application version"}
              >
                {appVersion ? `v${appVersion}` : "v-"}
              </span>
            )}
          </span>
        }
        actions={
          mutation.isPending ? (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <Spinner size={12} />
              Saving...
            </div>
          ) : undefined
        }
      />

      <Tabs defaultValue="general">
        <TabsList className="h-9 w-full justify-start rounded-[10px] border border-white/[0.065] bg-white/[0.035] p-1">
          <TabsTrigger value="general">General</TabsTrigger>
          <TabsTrigger value="speech">Dictation</TabsTrigger>
          <TabsTrigger value="llm">AI</TabsTrigger>
          <TabsTrigger value="clipboard">Paste</TabsTrigger>
          <TabsTrigger value="advanced">Advanced</TabsTrigger>
        </TabsList>

        {/* General */}
        <TabsContent value="general">
          <MacPermissionsCard />
          <SettingsSection title="Application" className="mt-4">
          <Card>
            <CardContent className="divide-y divide-border px-4 py-0">
              <SettingRow
                label="Start on login"
                description={
                  isMacOS()
                    ? "Launch Ground Control when you log in to your Mac"
                    : "Launch Ground Control when Windows starts"
                }
              >
                <Switch
                  checked={settings.general.start_on_login}
                  onCheckedChange={(v) => patch({ general: { start_on_login: v } })}
                  aria-label="Start on login"
                />
              </SettingRow>
              <SettingRow
                label="Start minimized"
                description={
                  isMacOS()
                    ? "Launch to the menu bar instead of opening the window"
                    : "Launch to system tray instead of opening the window"
                }
              >
                <Switch
                  checked={settings.general.start_minimized}
                  onCheckedChange={(v) => patch({ general: { start_minimized: v } })}
                  aria-label="Start minimized"
                />
              </SettingRow>
            </CardContent>
          </Card>
          </SettingsSection>

          <SettingsSection title="Dictation shortcuts" className="mt-4">
          <Card>
            <CardContent className="divide-y divide-border px-4 py-0">
              <SettingRow
                label="Record hotkey"
                description={
                  isMacOS()
                    ? "Hold Option to dictate, or record another shortcut"
                    : "Hold the shortcut to record, release to transcribe"
                }
              >
                <HotkeyRecorder
                  action="record"
                  currentCombination={settings.hotkeys.record_combination}
                  backendUrl={backendUrl}
                  onUpdated={() =>
                    void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] })
                  }
                />
              </SettingRow>
              <SettingRow label="Cancel hotkey" description="Global shortcut to cancel recording">
                <HotkeyRecorder
                  action="cancel"
                  currentCombination={settings.hotkeys.cancel_combination ?? null}
                  backendUrl={backendUrl}
                  onUpdated={() =>
                    void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] })
                  }
                />
              </SettingRow>

              <SettingRow
                label="Floating indicator"
                description="Restore the floating recording indicator if it has been closed or moved off-screen"
              >
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => restartOverlay.mutate()}
                  disabled={restartOverlay.isPending}
                  className="gap-1.5 border-border text-muted-foreground hover:text-foreground"
                  aria-label="Reopen floating overlay"
                >
                  {restartOverlay.isPending ? (
                    <Spinner size={14} />
                  ) : (
                    <PictureInPicture2 className="h-3.5 w-3.5" aria-hidden />
                  )}
                  Reopen Overlay
                </Button>
              </SettingRow>

              <SettingRow
                label="Setup wizard"
                description="Re-run the first-launch setup guide to change your microphone or model"
              >
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => restartOnboarding.mutate()}
                  disabled={restartOnboarding.isPending}
                  className="gap-1.5 border-border text-muted-foreground hover:text-foreground"
                  aria-label="Restart setup wizard"
                >
                  {restartOnboarding.isPending ? (
                    <Spinner size={14} />
                  ) : (
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden />
                  )}
                  Restart Setup Wizard
                </Button>
              </SettingRow>
            </CardContent>
          </Card>
          </SettingsSection>
          <UpdatesGroup
            installedVersion={appVersion}
            versionLoading={versionLoading}
            autoCheck={settings.updates.auto_check}
            onAutoCheckChange={(enabled) => patch({ updates: { auto_check: enabled } })}
          />
        </TabsContent>

        {/* Speech */}
        <TabsContent value="speech">
          <Card>
            <CardContent className="divide-y divide-border px-4 py-0">
              <div>
                <SettingRow label="Language" description="Language for transcription">
                  <LanguagePicker
                    value={settings.speech.language}
                    onSelect={(code) => patch({ speech: { language: code } })}
                  />
                </SettingRow>
                <LanguageSupportWarning status={speechStatus} className="pb-3" />
              </div>
              <SettingRow
                label="Voice activity detection"
                description="Skip silent segments to improve accuracy"
              >
                <Switch
                  checked={settings.speech.vad_enabled}
                  onCheckedChange={(v) => patch({ speech: { vad_enabled: v } })}
                  aria-label="Enable VAD"
                />
              </SettingRow>
              <SettingRow
                label="VAD sensitivity"
                description="Probability threshold for voice detection (0–1)"
              >
                <Input
                  type="number"
                  min={0}
                  max={1}
                  step={0.05}
                  defaultValue={settings.speech.vad_sensitivity}
                  onBlur={(e) => {
                    const v = parseFloat(e.currentTarget.value);
                    if (!isNaN(v) && v !== settings.speech.vad_sensitivity) {
                      patch({ speech: { vad_sensitivity: v } });
                    }
                  }}
                  className="w-24"
                  aria-label="VAD sensitivity"
                />
              </SettingRow>
              <SettingRow
                label="Microphone & audio"
                description="Input device, gain, sample rate and live level"
              >
                <Button
                  variant="outline"
                  size="sm"
                  className="rounded-lg"
                  onClick={() => navigate("audio")}
                >
                  <Mic2 className="h-3.5 w-3.5" aria-hidden />
                  Audio
                </Button>
              </SettingRow>
            </CardContent>
          </Card>
        </TabsContent>

        {/* LLM */}
        <TabsContent value="llm">
          <Card>
            <CardContent className="divide-y divide-border px-4 py-0">
              <SettingRow
                label="Enable LLM correction"
                description="Apply post-processing to transcripts using an LLM"
              >
                <Switch
                  checked={settings.llm.enabled}
                  onCheckedChange={(v) => patch({ llm: { enabled: v } })}
                  aria-label="Enable LLM"
                />
              </SettingRow>
              <SettingRow
                label="Temperature"
                description="Sampling temperature (0 = deterministic)"
              >
                <Input
                  type="number"
                  min={0}
                  max={2}
                  step={0.05}
                  defaultValue={settings.llm.temperature}
                  onBlur={(e) => {
                    const v = parseFloat(e.currentTarget.value);
                    if (!isNaN(v)) patch({ llm: { temperature: v } });
                  }}
                  className="w-24"
                  aria-label="LLM temperature"
                />
              </SettingRow>
              <SettingRow label="Max tokens" description="Maximum tokens in LLM response">
                <Input
                  type="number"
                  min={1}
                  max={8192}
                  step={1}
                  defaultValue={settings.llm.max_tokens}
                  onBlur={(e) => {
                    const v = parseInt(e.currentTarget.value, 10);
                    if (!isNaN(v)) patch({ llm: { max_tokens: v } });
                  }}
                  className="w-24"
                  aria-label="Max tokens"
                />
              </SettingRow>
            </CardContent>
          </Card>
          <div className="mt-3 flex items-center justify-between gap-4 px-1">
            <p className="text-[11px] text-muted-foreground">
              Connect a provider to use Ask AI, Voice Agent and translation.
            </p>
            <Button variant="outline" size="sm" className="rounded-lg" onClick={() => navigate("llms")}>
              <BrainCircuit className="h-3.5 w-3.5" aria-hidden />
              AI Providers
            </Button>
          </div>
        </TabsContent>

        {/* Clipboard */}
        <TabsContent value="clipboard">
          <Card>
            <CardContent className="divide-y divide-border px-4 py-0">
              <SettingRow
                label="Auto-copy"
                description="Copy transcription to clipboard automatically"
              >
                <Switch
                  checked={settings.clipboard.auto_copy}
                  onCheckedChange={(v) => patch({ clipboard: { auto_copy: v } })}
                  aria-label="Auto-copy"
                />
              </SettingRow>
              <SettingRow
                label="Auto-paste"
                description="Paste transcription into the active window"
              >
                <Switch
                  checked={settings.clipboard.auto_paste}
                  onCheckedChange={(v) => patch({ clipboard: { auto_paste: v } })}
                  aria-label="Auto-paste"
                />
              </SettingRow>
              <SettingRow
                label="Put my clipboard back"
                description="Restore whatever you copied before an auto-paste. Normal copy and paste stay untouched."
              >
                <Switch
                  checked={settings.clipboard.restore_clipboard ?? true}
                  onCheckedChange={(v) => patch({ clipboard: { restore_clipboard: v } })}
                  aria-label="Put my clipboard back"
                />
              </SettingRow>
              <SettingRow
                label="Paste delay (ms)"
                description="Wait before pasting to allow clipboard to settle"
              >
                <Input
                  type="number"
                  min={0}
                  max={5000}
                  step={50}
                  defaultValue={settings.clipboard.paste_delay_ms}
                  onBlur={(e) => {
                    const v = parseInt(e.currentTarget.value, 10);
                    if (!isNaN(v)) patch({ clipboard: { paste_delay_ms: v } });
                  }}
                  className="w-24"
                  aria-label="Paste delay"
                />
              </SettingRow>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Advanced */}
        <TabsContent value="advanced">
          <Card>
            <CardContent className="divide-y divide-border px-4 py-0">
              <SettingRow
                label="GPU acceleration"
                description="Use CUDA/GPU for inference when available"
              >
                <Switch
                  checked={settings.advanced.gpu_enabled}
                  onCheckedChange={(v) => patch({ advanced: { gpu_enabled: v } })}
                  aria-label="GPU acceleration"
                />
              </SettingRow>
              <SettingRow
                label="CPU threads"
                description="Number of threads for CPU inference (0 = auto)"
              >
                <Input
                  type="number"
                  min={0}
                  max={64}
                  step={1}
                  defaultValue={settings.advanced.cpu_threads}
                  onBlur={(e) => {
                    const v = parseInt(e.currentTarget.value, 10);
                    if (!isNaN(v)) patch({ advanced: { cpu_threads: v } });
                  }}
                  className="w-20"
                  aria-label="CPU threads"
                />
              </SettingRow>
              <SettingRow label="Log level" description="Minimum log level written to disk">
                <Select
                  value={settings.advanced.log_level}
                  onValueChange={(v) => patch({ advanced: { log_level: v } })}
                >
                  <SelectTrigger className="w-28" aria-label="Log level">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((level) => (
                      <SelectItem key={level} value={level}>
                        {level}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </SettingRow>
            </CardContent>
          </Card>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <Button variant="outline" size="sm" className="justify-start rounded-lg" onClick={() => navigate("productivity")}>
              <ChartNoAxesColumn className="h-3.5 w-3.5" aria-hidden />
              Productivity
            </Button>
            <Button variant="outline" size="sm" className="justify-start rounded-lg" onClick={() => navigate("developer")}>
              <Code2 className="h-3.5 w-3.5" aria-hidden />
              Developer diagnostics
            </Button>
          </div>
        </TabsContent>
      </Tabs>
    </PageShell>
  );
}

