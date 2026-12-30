/**
 * Onboarding wizard - shown on first launch before the main UI.
 *
 * Steps:
 *   0. Welcome           - animated logo + tagline intro.
 *   1. Microphone        - choose the input device.
 *   2. Model selection   - pick a speech model; only the chosen one is downloaded.
 *   3. Test transcription- hold the hotkey and speak to verify the pipeline.
 *
 * On completion the wizard calls PATCH /api/settings to set
 * `general.onboarding_completed = true`, then navigates to the Dashboard.
 */

import { useState, useCallback, useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  AlertTriangle,
  AudioWaveform,
  CheckCircle,
  ChevronRight,
  ClipboardCopy,
  Loader2,
  Mic,
  Radio,
  Sparkles,
  Star,
} from "lucide-react";

import {
  cancelDownload,
  downloadModel,
  fetchAudioDevices,
  fetchDownloads,
  fetchModels,
  fetchSettings,
  patchSettings,
  postSpeechLoad,
} from "@/services/http";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/spinner";
import { Progress } from "@/components/ui/progress";
import { LOGO_SRC } from "@/lib/assets";
import { useRecordingStore } from "@/stores/recording";
import { formatHotkeyLabel, isMacOS } from "@/lib/platform";
import { MacPermissionsCard } from "@/components/settings/MacPermissionsCard";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { HttpError, type DownloadJobResponse, type ModelInfoResponse, type WebSocketMessage } from "@/types/api";
import { ACTIVE_DOWNLOAD_STATES, summarizeModelDownloads } from "@/lib/modelDownloads";

// ---------------------------------------------------------------------------
// Step metadata  (step 0 is the welcome screen - not shown in progress bar)
// ---------------------------------------------------------------------------

const STEPS = [
  { id: 1, label: "Microphone", icon: Mic },
  { id: 2, label: "Speech Model", icon: AudioWaveform },
  { id: 3, label: "Test", icon: AudioWaveform },
] as const;

// ---------------------------------------------------------------------------
// Step 0 - Welcome screen
// ---------------------------------------------------------------------------

function WelcomeStep(): React.JSX.Element {
  return (
    <div className="flex flex-col items-center gap-5 px-4 py-8 text-center">
      <picture>
        <source media="(prefers-reduced-motion: reduce)" srcSet={LOGO_SRC} />
        <img
          src="/ground-control-logo-alive.gif"
          alt=""
          className="h-28 w-28 object-contain drop-shadow-[0_6px_18px_rgba(28,179,246,.35)]"
          draggable={false}
        />
      </picture>
      <h2 className="text-[28px] font-semibold tracking-tight">Welcome to Ground Control</h2>
      <p className="max-w-sm text-sm leading-6 text-muted-foreground">
        Hold your shortcut and speak. Ground Control turns English speech into text on your Mac.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Step 1 - Microphone selection
// ---------------------------------------------------------------------------

interface MicStepProps {
  readonly selectedDevice: string | null;
  readonly onSelect: (deviceId: string | null) => void;
  readonly baseUrl: string;
}

function MicStep({ selectedDevice, onSelect, baseUrl }: MicStepProps) {
  const {
    data: devices,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["audio-devices", baseUrl],
    queryFn: () => fetchAudioDevices(baseUrl),
  });

  if (isLoading) {
    return (
      <div className="flex h-9 items-center gap-2 text-sm text-muted-foreground">
        <Spinner size={16} />
        <span>Detecting audio devices…</span>
      </div>
    );
  }

  if (error || !devices) {
    return (
      <div className="flex items-center justify-between gap-2 text-sm text-destructive">
        Could not load audio devices. Check your microphone.
        <Button variant="ghost" onClick={() => void refetch()}>Retry</Button>
      </div>
    );
  }

  const deviceList = devices.devices;

  return (
    <div className="space-y-6">
      {deviceList.length === 0 ? (
        <div className="flex items-center justify-between gap-2 text-sm text-muted-foreground">
          No input devices found. Connect a microphone.
          <Button variant="ghost" onClick={() => void refetch()}>Refresh</Button>
        </div>
      ) : (
        <Select
          value={selectedDevice ?? "default"}
          onValueChange={(v) => onSelect(v === "default" ? null : v)}
        >
          <SelectTrigger className="w-full">
            <SelectValue placeholder="Choose a microphone…" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="default">System default</SelectItem>
            {deviceList.map((d) => (
              <SelectItem key={d.id} value={d.id}>
                {d.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}

    </div>
  );
}

// ---------------------------------------------------------------------------
// Step 2 - Model selection and download
// ---------------------------------------------------------------------------

/** Engines whose registry entries are speech-to-text models. */
const SPEECH_ENGINES: readonly string[] = ["whisper", "phonon"];

/** Poll interval while a model download is in flight. */
const MODEL_DOWNLOAD_POLL_MS = 1000;
const PREFERRED_ONBOARDING_MODEL_ID = "phonon-2.5-en";

/** Sorts lighter (smaller) models first. */
function bySizeAscending(a: ModelInfoResponse, b: ModelInfoResponse): number {
  return a.size_bytes - b.size_bytes;
}

/**
 * Pick the model to preselect: the default when compatible, else the first
 * compatible installed model, else the lightest compatible model.
 *
 * @param models - Registry entries.
 * @returns The chosen model, or undefined when none is compatible.
 */
function pickInitialModel(models: readonly ModelInfoResponse[]): ModelInfoResponse | undefined {
  const compatible = models
    .filter((model) => SPEECH_ENGINES.includes(model.engine))
    .filter((model) => model.compatibility?.level !== "unsupported")
    .sort(bySizeAscending);
  return (
    compatible.find((model) => model.id === PREFERRED_ONBOARDING_MODEL_ID) ??
    compatible.find((model) => model.is_default) ??
    compatible.find((model) => model.is_installed) ??
    compatible[0]
  );
}

/** Readiness reported to the wizard so Continue waits for the download. */
interface ModelStepState {
  readonly ready: boolean;
  readonly busy: boolean;
}

interface ModelStepProps {
  readonly selectedModelId: string | null;
  readonly onSelect: (modelId: string) => void;
  readonly onStateChange: (state: ModelStepState) => void;
  readonly baseUrl: string;
}

function ModelStep({ selectedModelId, onSelect, onStateChange, baseUrl }: ModelStepProps) {
  const [showOtherModels, setShowOtherModels] = useState(false);
  const queryClient = useQueryClient();
  const { data: models, isLoading: modelsLoading, error: modelsError } = useQuery({
    queryKey: ["models", baseUrl],
    queryFn: () => fetchModels(baseUrl),
  });
  const { data: downloads = [] } = useQuery({
    queryKey: ["downloads", baseUrl],
    queryFn: () => fetchDownloads(baseUrl),
    refetchInterval: MODEL_DOWNLOAD_POLL_MS,
  });

  const {
    mutate: triggerDownload,
    isPending: isDownloadPending,
    variables: downloadVariables,
  } = useMutation({
    mutationFn: (modelId: string) => downloadModel(modelId, baseUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["downloads", baseUrl] });
    },
    onError: (err: Error) => {
      void queryClient.invalidateQueries({ queryKey: ["downloads", baseUrl] });
      notify.error("Could not download model", err.message);
    },
  });

  const handleWsMessage = useCallback(
    (msg: WebSocketMessage) => {
      if (msg.type === "download_complete") {
        void queryClient.invalidateQueries({ queryKey: ["downloads", baseUrl] });
        void queryClient.invalidateQueries({ queryKey: ["models", baseUrl] });
      } else if (msg.type === "download_error") {
        void queryClient.invalidateQueries({ queryKey: ["downloads", baseUrl] });
        const error = (msg.payload as { error?: string }).error ?? "Unknown error";
        notify.error("Model download failed", error);
      }
    },
    [queryClient, baseUrl],
  );
  // The onboarding step must react to download completion, not only transcription.
  useWebSocketMessages("*", handleWsMessage);

  const requestedRef = useRef<Set<string>>(new Set());
  const initializedRef = useRef(false);

  const cancelOtherDownloads = useCallback(
    (keepModelId: string) => {
      const cached =
        queryClient.getQueryData<DownloadJobResponse[]>(["downloads", baseUrl]) ?? downloads;
      for (const job of cached) {
        if (
          job.model_id &&
          job.model_id !== keepModelId &&
          ACTIVE_DOWNLOAD_STATES.includes(job.state)
        ) {
          void cancelDownload(job.id, baseUrl).catch(() => undefined);
        }
      }
    },
    [queryClient, baseUrl, downloads],
  );

  const startDownload = useCallback(
    (model: ModelInfoResponse, force: boolean) => {
      if (model.is_installed || model.compatibility?.level === "unsupported") return;
      const alreadyActive = downloads.some(
        (job) => job.model_id === model.id && ACTIVE_DOWNLOAD_STATES.includes(job.state),
      );
      if (alreadyActive) return;
      if (!force && requestedRef.current.has(model.id)) return;
      requestedRef.current.add(model.id);
      triggerDownload(model.id, {
        onError: () => {
          // Allow clicking the card again to retry.
          requestedRef.current.delete(model.id);
        },
      });
    },
    [downloads, triggerDownload],
  );

  const selectModel = useCallback(
    (model: ModelInfoResponse, forceDownload: boolean) => {
      onSelect(model.id);
      cancelOtherDownloads(model.id);
      startDownload(model, forceDownload);
    },
    [onSelect, cancelOtherDownloads, startDownload],
  );

  // Preselect and download the default (or lightest compatible) model once.
  useEffect(() => {
    if (!models || initializedRef.current) return;
    initializedRef.current = true;
    const pick = pickInitialModel(models);
    if (!pick) return;
    if (pick.id !== selectedModelId) onSelect(pick.id);
    startDownload(pick, false);
  }, [models, selectedModelId, onSelect, startDownload]);

  const selectedModel = models?.find((model) => model.id === selectedModelId);
  const selectedDownload = downloads.find((job) => job.model_id === selectedModelId);
  const selectedSummary = selectedModel
    ? summarizeModelDownloads(downloads, selectedModel.id, selectedModel.size_bytes)
    : null;
  const selectedBusy =
    selectedSummary?.active === true ||
    (isDownloadPending && downloadVariables === selectedModelId);

  useEffect(() => {
    if (!selectedModel) return;
    onStateChange({ ready: selectedModel.is_installed, busy: selectedBusy });
  }, [selectedModel, selectedBusy, onStateChange]);

  useEffect(() => {
    if (!selectedModel || selectedModel.is_installed || selectedDownload?.state !== "completed") {
      return;
    }
    void queryClient.invalidateQueries({ queryKey: ["models", baseUrl] });
    void queryClient.invalidateQueries({ queryKey: ["downloads", baseUrl] });
  }, [baseUrl, queryClient, selectedDownload?.state, selectedModel]);

  if (modelsLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <Spinner className="h-6 w-6 text-accent" />
        <span className="ml-3 text-muted-foreground">Loading available models…</span>
      </div>
    );
  }

  if (modelsError || !models) {
    return (
      <div className="py-8 text-center text-sm text-destructive">
        Could not load model catalogue. Check your backend connection.
      </div>
    );
  }

  const speechModels = models
    .filter((model) => SPEECH_ENGINES.includes(model.engine))
    .sort(bySizeAscending);
  const primaryModel = pickInitialModel(speechModels);
  const otherModels = speechModels.filter((model) => model.id !== primaryModel?.id);
  const renderModelCard = (model: ModelInfoResponse) => {
    const summary = summarizeModelDownloads(downloads, model.id, model.size_bytes);
    const isThisDownloading =
      summary.active || (isDownloadPending && downloadVariables === model.id);
    return (
      <ModelCard
        key={model.id}
        model={model}
        isSelected={selectedModelId === model.id}
        isRecommended={model.id === PREFERRED_ONBOARDING_MODEL_ID || model.tags.includes("recommended")}
        isDownloading={isThisDownloading}
        progress={summary.progress}
        downloadedBytes={summary.downloadedBytes}
        totalBytes={summary.totalBytes}
        downloadError={summary.error}
        onSelect={() => selectModel(model, true)}
      />
    );
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Choose a speech model. Start with Phonon 2.5 English. It downloads from the official
        source, verifies its files, and loads before you continue. You can switch later in Models.
      </p>

      {primaryModel && <div className="space-y-2">{renderModelCard(primaryModel)}</div>}

      {otherModels.length > 0 && (
        <div className="space-y-3">
          <button
            type="button"
            className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            aria-expanded={showOtherModels || selectedModelId !== primaryModel?.id}
            onClick={() => setShowOtherModels((open) => !open)}
          >
            <ChevronRight
              className={`h-3.5 w-3.5 transition-transform ${showOtherModels || selectedModelId !== primaryModel?.id ? "rotate-90" : ""}`}
            />
            Choose a different speech model
          </button>
          {(showOtherModels || selectedModelId !== primaryModel?.id) && (
            <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
              {otherModels.map(renderModelCard)}
            </div>
          )}
        </div>
      )}

      <p className="text-[11px] leading-5 text-muted-foreground">
        Kokoro voice, Local Polish, and other optional models are downloaded later only when you
        choose them. The installer contains no speech or voice model weights.
      </p>
    </div>
  );
}

interface ModelCardProps {
  readonly model: ModelInfoResponse;
  readonly isSelected: boolean;
  readonly isRecommended: boolean;
  readonly isDownloading: boolean;
  readonly progress: number;
  readonly downloadedBytes: number;
  readonly totalBytes: number;
  readonly downloadError: string | null;
  readonly onSelect: () => void;
}

function ModelCard({
  model,
  isSelected,
  isRecommended,
  isDownloading,
  progress,
  downloadedBytes,
  totalBytes,
  downloadError,
  onSelect,
}: ModelCardProps) {
  const isInstalled = model.is_installed;
  const compatibility = model.compatibility;
  const isUnsupported = compatibility?.level === "unsupported";
  const isLimited = compatibility?.level === "limited";
  const sizeMb = model.size_bytes > 0 ? `${Math.round(model.size_bytes / 1_048_576)} MB` : null;
  const isFailed = !isInstalled && !isDownloading && downloadError !== null;

  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={isUnsupported}
      className={[
        "w-full rounded-lg border p-3 text-left transition-colors",
        "focus-visible:ring-2 focus-visible:ring-accent outline-none",
        isUnsupported
          ? "border-border bg-surface opacity-50 cursor-not-allowed"
          : isSelected
            ? "border-accent bg-accent/10"
            : "border-border bg-surface hover:border-accent/60 hover:bg-surface/60",
      ].join(" ")}
      aria-pressed={isUnsupported ? undefined : isSelected}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <p className="font-medium text-foreground text-sm truncate">{model.name}</p>
            {isRecommended && (
              <span className="inline-flex items-center gap-1 rounded-full bg-accent/15 px-2 py-0.5 text-[10px] font-semibold text-accent">
                <Star className="h-2.5 w-2.5" aria-hidden />
                Recommended
              </span>
            )}
            {isLimited && (
              <Badge variant="warning" className="text-[10px]">
                <AlertTriangle className="mr-1 h-2.5 w-2.5" aria-hidden />
                Limited
              </Badge>
            )}
          </div>
          {model.description && (
            <p className="mt-0.5 text-xs text-muted-foreground line-clamp-1">{model.description}</p>
          )}
          {isUnsupported && (
            <p className="mt-1 text-[11px] text-destructive">
              {compatibility.summary}
              {compatibility.reasons.length > 0 ? ` · ${compatibility.reasons[0]}` : ""}
            </p>
          )}
        </div>

        <div className="flex flex-col items-end gap-1 shrink-0">
          {sizeMb && <span className="text-[11px] text-muted-foreground">{sizeMb}</span>}
          {isUnsupported ? (
            <Badge variant="destructive" className="text-xs">
              Not compatible
            </Badge>
          ) : isDownloading ? (
            <Badge variant="secondary" className="flex items-center gap-1 text-xs">
              <Spinner size={10} />
              Downloading {Math.round(progress)}%
            </Badge>
          ) : isFailed ? (
            <Badge variant="destructive" className="text-xs">
              Download failed
            </Badge>
          ) : isInstalled ? (
            isSelected ? (
              <Badge variant="default" className="text-xs bg-accent text-white">
                <CheckCircle className="mr-1 h-3 w-3" />
                Selected and verified
              </Badge>
            ) : (
              <Badge variant="secondary" className="text-xs">
                Downloaded and verified
              </Badge>
            )
          ) : (
            <Badge variant="outline" className="text-xs">
              Not downloaded
            </Badge>
          )}
        </div>
      </div>

      {isDownloading && (
        <div className="mt-2 space-y-1">
          <Progress value={progress} aria-label={`${model.name} download progress`} />
          <p className="text-[11px] text-muted-foreground">
            {Math.round(downloadedBytes / 1_048_576)} MB of {Math.round(totalBytes / 1_048_576)} MB
            downloaded
          </p>
        </div>
      )}
      {isFailed && isSelected && (
        <p className="mt-2 text-[11px] text-destructive">
          Download failed{downloadError ? `: ${downloadError}` : ""} - click to retry.
        </p>
      )}
    </button>
  );
}

// ---------------------------------------------------------------------------
// Step 3 - Test transcription
// ---------------------------------------------------------------------------

interface TestStepProps {
  readonly hotkey: string | null;
}

function TestStep({ hotkey }: TestStepProps) {
  const [transcript, setTranscript] = useState("");
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const toggleRecording = useRecordingStore((s) => s.toggle);
  const pending = useRecordingStore((s) => s.pending);
  const isRecording = useRecordingStore((s) => s.isRecording);
  const isProcessing = useRecordingStore((s) => s.isProcessing);
  const recordingState = isRecording ? "recording" : isProcessing ? "processing" : "idle";

  const handleWsMessage = useCallback((msg: WebSocketMessage) => {
    if (msg.type === "transcription_result") {
      const payload = msg.payload as { text?: string };
      if (payload.text) setTranscript(payload.text);
    }
  }, []);

  useWebSocketMessages("transcription_result", handleWsMessage);

  const handleCopy = useCallback(() => {
    if (!transcript) return;
    void navigator.clipboard.writeText(transcript).then(() => {
      notify.success("Copied", "Transcript copied to clipboard");
    }).catch(() => notify.error("Could not copy the transcript"));
  }, [transcript]);

  const stateLabel =
    recordingState === "recording"
      ? "Recording…"
      : recordingState === "processing"
        ? "Processing…"
        : transcript
          ? "Transcription complete"
          : "Waiting for input";

  const stateDot =
    recordingState === "recording"
      ? "bg-red-500 animate-pulse"
      : recordingState === "processing"
        ? "bg-yellow-400 animate-pulse"
        : "bg-border";

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        {hotkey ? "Hold the shortcut, speak, then release." : "Use the microphone button to start and stop recording."}
      </p>

      {/* Hotkey + status */}
      <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-4 py-3">
        <div className="flex items-center gap-3">
          <div className={`h-2 w-2 rounded-full shrink-0 ${stateDot}`} />
          <span className="text-sm text-muted-foreground">{stateLabel}</span>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" disabled={pending || recordingState === "processing"} onClick={() => {
            void toggleRecording(backendUrl).catch((err: unknown) => notify.error("Recording failed", String(err)));
          }}>
            <Mic className="h-3.5 w-3.5" />
            {recordingState === "recording" ? "Stop" : "Record"}
          </Button>
          <kbd className="rounded border border-border bg-background px-2 py-0.5 font-mono text-xs text-foreground">
            {hotkey ? formatHotkeyLabel(hotkey) : "No shortcut"}
          </kbd>
        </div>
      </div>

      {/* Live transcript box */}
      <div className="relative">
        <textarea
          readOnly
          value={transcript}
          placeholder={
            recordingState === "processing"
              ? "Processing…"
              : recordingState === "recording"
                ? "Listening…"
                : "Your transcription will appear here"
          }
          className="min-h-[110px] w-full resize-none rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground placeholder:text-muted-foreground/60 focus:outline-none focus:ring-2 focus:ring-accent"
          aria-label="Transcription output"
          aria-live="polite"
        />
        {transcript && (
          <button
            type="button"
            onClick={handleCopy}
            className="absolute right-2 top-2 rounded p-1 text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            aria-label="Copy transcription"
          >
            <ClipboardCopy className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {/* Floating indicator explanation */}
      <div className="flex items-start gap-3 rounded-lg border border-border bg-surface px-3 py-3">
        <Radio className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p className="text-xs text-muted-foreground leading-relaxed">
          A <span className="text-foreground font-medium">floating indicator</span> sits in the
          corner of your screen at all times.{" "}
          A green ring shows recording. A blue arc shows transcription in progress.
          You can reposition or reopen it from Settings.
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onboarding wizard root
// ---------------------------------------------------------------------------

/** Full-screen first-run onboarding wizard. */
export function Onboarding() {
  // step 0 = welcome, steps 1-3 = microphone / model / test
  const [step, setStep] = useState(0);
  const [selectedDevice, setSelectedDevice] = useState<string | null>(null);
  const [selectedModelId, setSelectedModelId] = useState<string | null>(null);
  const [modelReady, setModelReady] = useState(false);
  const [modelBusy, setModelBusy] = useState(false);

  const handleSelectModel = useCallback((modelId: string) => {
    setSelectedModelId(modelId);
    setModelReady(false);
  }, []);

  const handleModelStateChange = useCallback((state: ModelStepState) => {
    setModelReady(state.ready);
    setModelBusy(state.busy);
  }, []);

  const baseUrl = useConnectionStore((s) => s.backendUrl);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();

  const { data: settings } = useQuery({
    queryKey: ["settings", baseUrl],
    queryFn: () => fetchSettings(baseUrl),
  });

  const hotkey =
    settings ? settings.hotkeys.record_combination : (isMacOS() ? "alt" : "ctrl+space");

  const saveMicDevice = useMutation({
    mutationFn: () => patchSettings({ audio: { device_id: selectedDevice ?? null } }, baseUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings", baseUrl] });
    },
  });

  const completeOnboarding = useMutation({
    mutationFn: () => patchSettings({ general: { onboarding_completed: true } }, baseUrl),
    onSuccess: () => {
      // Optimistically update the cached settings so app.tsx's guard sees
      // onboarding_completed = true immediately - before any refetch lands.
      // This is the only reliable way to avoid the redirect race.
      queryClient.setQueriesData<Awaited<ReturnType<typeof fetchSettings>>>(
        { queryKey: ["settings"] },
        (old) => {
          if (!old) return old;
          return { ...old, general: { ...old.general, onboarding_completed: true } };
        },
      );
      // Invalidate in the background; navigation is handled by handleNext.
      void queryClient.invalidateQueries({ queryKey: ["settings", baseUrl] });
    },
    onError: (err: Error) => {
      notify.error("Onboarding failed", `Failed to complete onboarding: ${err.message}`);
    },
  });

  const advance = useCallback((toStep: number) => {
    setStep(toStep);
  }, []);

  const loadModel = useMutation({
    mutationFn: (modelId: string) => postSpeechLoad({ model_id: modelId }, baseUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
    },
    onError: (err: Error) => {
      void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
      // The backend loads the default model at startup; 409 means that load is still running.
      if (err instanceof HttpError && err.status === 409) {
        notify.info("Speech model is already loading", "It will be ready shortly.");
        return;
      }
      // Non-fatal - user can still proceed to the test step; the error is surfaced.
      notify.error("Could not load model", err.message);
    },
  });

  const handleNext = useCallback(async () => {
    if (step === 0) {
      advance(1);
    } else if (step === 1) {
      try {
        await saveMicDevice.mutateAsync();
      } catch (err) {
        notify.error("Could not save microphone", String(err));
        return;
      }
      advance(2);
    } else if (step === 2) {
      // Mark onboarding complete immediately before starting the model load.
      // This ensures the DB flag is set even if the user closes the app during
      // the load (which can take 30-60 seconds for larger models). The backend
      // also sets this flag on successful load as a belt-and-suspenders guard.
      completeOnboarding.mutate();
      // Load the selected model so the pipeline is ready on the test step.
      // Non-fatal: onError shows a toast but we still advance to the test step.
      if (selectedModelId) {
        await loadModel.mutateAsync(selectedModelId).catch(() => undefined);
      }
      advance(3);
    } else {
      navigate("dashboard");
    }
  }, [step, advance, saveMicDevice, loadModel, selectedModelId, completeOnboarding, navigate]);

  const handleBack = useCallback(() => {
    if (step === 2) {
      setModelReady(false);
      setModelBusy(false);
    }
    if (step > 0) advance(step - 1);
  }, [step, advance]);

  // Step 2: can advance once the chosen model finished downloading.
  const canAdvance = (): boolean => step !== 2 || (selectedModelId !== null && modelReady);

  const isWelcome = step === 0;
  const isBusy =
    saveMicDevice.isPending ||
    completeOnboarding.isPending ||
    loadModel.isPending ||
    (step === 2 && modelBusy);
  const nextLabel =
    step === 2 && modelBusy
      ? "Downloading model…"
      : loadModel.isPending
        ? "Loading model…"
        : step === 3
          ? "Get Started"
          : step === 0
            ? "Let's Go"
            : "Next";

  // Progress bar: steps 1-3 map to 33 / 66 / 100 %
  const progressPct = step === 0 ? 0 : Math.round((step / 3) * 100);

  return (
    <div className="flex h-screen w-screen overflow-y-auto glass-shell p-5">
      <div className="m-auto w-full max-w-xl">

        {/* Step indicators - hidden on welcome */}
        {!isWelcome && (
            <div className="mb-3">
              {/* Progress bar */}
              <div className="mb-3 h-1 w-full rounded-full bg-border overflow-hidden">
                <div className="h-full rounded-full bg-[#0A84FF] transition-[width]" style={{ width: `${progressPct}%` }} />
              </div>

              {/* Step pill row */}
              <div className="flex items-center justify-center gap-2">
                {STEPS.map(({ id, label, icon: Icon }) => {
                  const done = step > id;
                  const active = step === id;
                  return (
                    <div key={id} className="flex items-center gap-2">
                      <div className="flex items-center gap-1.5">
                        <div
                          className={[
                            "flex h-6 w-6 items-center justify-center rounded-full border text-[10px] font-semibold transition-all duration-300",
                            done
                              ? "border-accent bg-accent text-white"
                              : active
                                ? "border-accent text-accent bg-accent/10"
                                : "border-border text-muted-foreground",
                          ].join(" ")}
                          aria-current={active ? "step" : undefined}
                        >
                          {done ? <CheckCircle className="h-3.5 w-3.5" /> : <Icon className="h-3 w-3" />}
                        </div>
                        <span
                          className={[
                            "text-xs transition-colors duration-200",
                            active ? "text-foreground font-medium" : "text-muted-foreground",
                          ].join(" ")}
                        >
                          {label}
                        </span>
                      </div>
                      {id < (STEPS[STEPS.length - 1]?.id ?? -1) && (
                        <div className={["h-px w-6 transition-colors duration-300", done ? "bg-accent" : "bg-border"].join(" ")} />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

        {/* Card */}
        <Card className="glass-panel rounded-[22px]">
          {!isWelcome && (
            <CardHeader className="pb-3 pt-4">
              <CardTitle className="flex items-center gap-2 text-base">
                {(() => {
                  const s = STEPS.find((s) => s.id === step);
                  if (!s) return null;
                  const { icon: Icon, label } = s;
                  return (
                    <>
                      <Icon className="h-4 w-4 text-accent" aria-hidden />
                      {label}
                    </>
                  );
                })()}
              </CardTitle>
              <CardDescription>
                {step === 1 && "Select an input device and review access."}
                {step === 2 && "Download a speech-to-text model"}
                {step === 3 && "Test your shortcut"}
              </CardDescription>
            </CardHeader>
          )}

          <CardContent className={isWelcome ? "pt-6" : "pb-4"}>
            <div key={step}>
                {step === 0 && <WelcomeStep />}
                {step === 1 && (
                  <>
                    <MicStep
                      selectedDevice={selectedDevice}
                      onSelect={setSelectedDevice}
                      baseUrl={baseUrl}
                    />
                    <div className="mt-3">
                      <MacPermissionsCard compact />
                    </div>
                  </>
                )}
                {step === 2 && (
                  <ModelStep
                    selectedModelId={selectedModelId}
                    onSelect={handleSelectModel}
                    onStateChange={handleModelStateChange}
                    baseUrl={baseUrl}
                  />
                )}
                {step === 3 && <TestStep hotkey={hotkey} />}
            </div>
          </CardContent>
        </Card>

        {/* Navigation */}
        <div className="mt-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            {step > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={handleBack}
                disabled={isBusy}
                className="text-muted-foreground"
                aria-label="Go back"
              >
                Back
              </Button>
            )}
            {/* Skip - only on setup steps, not welcome or test */}
            {step > 0 && step < 3 && (
              <button
                type="button"
                onClick={() => completeOnboarding.mutate(undefined, { onSuccess: () => navigate("dashboard") })}
                disabled={isBusy}
                className="text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50"
              >
                Skip setup
              </button>
            )}
          </div>

          <Button
            onClick={() => { void handleNext(); }}
            disabled={!canAdvance() || isBusy}
            className="min-w-32 gap-1 rounded-xl bg-[#0A84FF] text-[#0B1203] hover:bg-[#409CFF]"
            aria-label={step === 3 ? "Finish onboarding" : "Continue"}
          >
            {isBusy ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                {(step === 2 && modelBusy) || loadModel.isPending ? (
                  <span className="ml-1.5">{nextLabel}</span>
                ) : null}
              </>
            ) : (
              <>
                {step === 0 && <Sparkles className="h-4 w-4" aria-hidden />}
                {nextLabel}
                {step > 0 && <ChevronRight className="h-4 w-4" aria-hidden />}
              </>
            )}
          </Button>
        </div>

        {/* Step counter */}
        {!isWelcome && (
          <p className="mt-3 hidden text-center text-[11px] text-muted-foreground [@media(min-height:750px)]:block">
            Step {step} of {STEPS.length}
          </p>
        )}
      </div>
    </div>
  );
}

