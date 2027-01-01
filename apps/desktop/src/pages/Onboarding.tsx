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
import { ModelMark } from "@/components/models/ModelMark";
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
import {
  HttpError,
  type DownloadJobResponse,
  type ModelInfoResponse,
  type WebSocketMessage,
} from "@/types/api";
import { ACTIVE_DOWNLOAD_STATES, summarizeModelDownloads } from "@/lib/modelDownloads";
import {
  featuredTinyAsrPacks,
  formatLanguageSummary,
  groupModelsByProvider,
  isSpeechModel,
} from "@/lib/modelCatalog";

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
        <Button variant="ghost" onClick={() => void refetch()}>
          Retry
        </Button>
      </div>
    );
  }

  const deviceList = devices.devices;

  return (
    <div className="space-y-6">
      {deviceList.length === 0 ? (
        <div className="flex items-center justify-between gap-2 text-sm text-muted-foreground">
          No input devices found. Connect a microphone.
          <Button variant="ghost" onClick={() => void refetch()}>
            Refresh
          </Button>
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

/** Poll interval while a model download is in flight. */
const MODEL_DOWNLOAD_POLL_MS = 1000;
const PREFERRED_ONBOARDING_MODEL_ID = "phonon-2.5-en";
const TINYASR_PREVIEW_COUNT = 6;

const ENGINE_LABELS: Readonly<Record<string, string>> = {
  phonon: "Phonon",
  tinyasr: "TinyASR on CPU",
  whisper: "Whisper",
};

/** Sorts lighter (smaller) models first. */
function bySizeAscending(a: ModelInfoResponse, b: ModelInfoResponse): number {
  return a.size_bytes - b.size_bytes;
}

function formatModelSize(bytes: number): string {
  if (bytes <= 0) return "";
  const mb = bytes / 1_048_576;
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${Math.round(mb)} MB`;
}

function providerSummary(models: readonly ModelInfoResponse[]): string {
  const engines = [...new Set(models.map((model) => ENGINE_LABELS[model.engine] ?? model.engine))];
  const count = `${models.length} ${models.length === 1 ? "model" : "models"}`;
  return engines.length > 0 ? `${engines.join(" · ")} · ${count}` : count;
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
    .filter(isSpeechModel)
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
  const [showAllTinyAsr, setShowAllTinyAsr] = useState(false);
  const queryClient = useQueryClient();
  const {
    data: models,
    isLoading: modelsLoading,
    error: modelsError,
  } = useQuery({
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

  const speechModels = models.filter(isSpeechModel).sort(bySizeAscending);
  const primaryModel = pickInitialModel(speechModels);
  const otherModels = speechModels.filter((model) => model.id !== primaryModel?.id);
  const otherGroups = groupModelsByProvider(otherModels);
  const otherModelCount = otherModels.length;
  const renderModelCard = (model: ModelInfoResponse) => {
    const summary = summarizeModelDownloads(downloads, model.id, model.size_bytes);
    const isThisDownloading =
      summary.active || (isDownloadPending && downloadVariables === model.id);
    return (
      <ModelCard
        key={model.id}
        model={model}
        isSelected={selectedModelId === model.id}
        isRecommended={
          model.id === PREFERRED_ONBOARDING_MODEL_ID || model.tags.includes("recommended")
        }
        isDownloading={isThisDownloading}
        progress={summary.progress}
        downloadedBytes={summary.downloadedBytes}
        totalBytes={summary.totalBytes}
        downloadError={summary.error}
        onSelect={() => selectModel(model, true)}
      />
    );
  };
  const renderCompactRow = (model: ModelInfoResponse) => {
    const summary = summarizeModelDownloads(downloads, model.id, model.size_bytes);
    const isDownloading = summary.active || (isDownloadPending && downloadVariables === model.id);
    return (
      <CompactModelRow
        key={model.id}
        model={model}
        isSelected={selectedModelId === model.id}
        isDownloading={isDownloading}
        progress={summary.progress}
        downloadedBytes={summary.downloadedBytes}
        totalBytes={summary.totalBytes}
        downloadError={summary.error}
        onSelect={() => selectModel(model, true)}
      />
    );
  };

  return (
    <div className="space-y-5">
      <div className="space-y-1.5">
        <p className="text-sm leading-6 text-muted-foreground">
          Start with Phonon 2.5 English. It is the fastest setup and the only model downloaded
          automatically. You can choose another provider below or switch later in Models.
        </p>
      </div>

      {primaryModel && (
        <section aria-label="Default speech model" className="space-y-2">
          <div className="flex items-center justify-between px-1">
            <h3 className="section-label !mb-0">DEFAULT SPEECH MODEL</h3>
            <span className="text-[10px] font-medium text-[#64b5ff]">Selected automatically</span>
          </div>
          <div className="rounded-[16px] border border-[#0A84FF]/25 bg-[#0A84FF]/[0.055] p-1.5">
            {renderModelCard(primaryModel)}
          </div>
        </section>
      )}

      {otherModelCount > 0 && (
        <section
          aria-labelledby="other-speech-models-heading"
          className="overflow-hidden rounded-[16px] border border-white/[0.075] bg-white/[0.025]"
        >
          <div className="flex items-start justify-between gap-3 border-b border-white/[0.065] px-3.5 py-3">
            <div className="min-w-0">
              <h3
                id="other-speech-models-heading"
                className="text-[12.5px] font-semibold text-zinc-100"
              >
                Other providers and models
              </h3>
              <p className="mt-0.5 text-[10.5px] leading-4 text-zinc-500">
                Optional. Download only the model you want to use.
              </p>
            </div>
            <span className="shrink-0 rounded-full bg-white/[0.055] px-2 py-1 text-[10px] tabular-nums text-zinc-500">
              {otherModelCount} {otherModelCount === 1 ? "model" : "models"}
            </span>
          </div>

          <div>
            {otherGroups.map((group) => {
              const isTelegram = group.provider === "Telegram";
              const ordered = isTelegram ? featuredTinyAsrPacks(group.models) : group.models;
              const visible =
                isTelegram && !showAllTinyAsr ? ordered.slice(0, TINYASR_PREVIEW_COUNT) : ordered;
              const canExpand = isTelegram && group.models.length > TINYASR_PREVIEW_COUNT;
              return (
                <section
                  key={group.provider}
                  aria-label={`${group.provider} models`}
                  className="border-b border-white/[0.055] p-2.5 last:border-b-0"
                >
                  <div className="mb-2 flex items-center gap-2 px-1">
                    <ModelMark engine={group.models[0]?.engine ?? ""} size="sm" />
                    <div className="min-w-0 flex-1">
                      <h4 className="truncate text-[11.5px] font-semibold text-zinc-200">
                        {group.provider}
                      </h4>
                      <p className="truncate text-[9.5px] text-zinc-500">
                        {providerSummary(group.models)}
                      </p>
                    </div>
                  </div>
                  <div className="grid gap-1.5 sm:grid-cols-2">{visible.map(renderCompactRow)}</div>
                  {canExpand && (
                    <button
                      type="button"
                      onClick={() => setShowAllTinyAsr((open) => !open)}
                      className="mt-2 inline-flex items-center gap-1 rounded-md px-1 py-1 text-[10px] font-medium text-[#64b5ff] transition-colors hover:text-[#9cccff] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                      aria-expanded={showAllTinyAsr}
                    >
                      <ChevronRight
                        className={`h-3 w-3 transition-transform ${showAllTinyAsr ? "rotate-90" : ""}`}
                        aria-hidden="true"
                      />
                      {showAllTinyAsr
                        ? "Show fewer TinyASR packs"
                        : `Show all ${group.models.length} TinyASR packs`}
                    </button>
                  )}
                </section>
              );
            })}
          </div>
        </section>
      )}

      <div className="flex items-start gap-2.5 rounded-[12px] border border-white/[0.065] bg-white/[0.02] px-3 py-2.5">
        <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#64b5ff]" aria-hidden="true" />
        <p className="text-[10.5px] leading-4 text-zinc-500">
          Kokoro voice, Local Polish, and other optional models are downloaded later only when you
          choose them. The installer contains no speech or voice model weights.
        </p>
      </div>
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
  const isFailed = !isInstalled && !isDownloading && downloadError !== null;
  const languageSummary = formatLanguageSummary(model);
  const sizeLabel = formatModelSize(model.size_bytes);
  const metadata = [languageSummary, sizeLabel].filter(Boolean).join(" · ");

  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={isUnsupported}
      className={[
        "w-full rounded-[12px] border p-3 text-left transition-colors",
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
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <ModelMark engine={model.engine} size="md" active={isSelected} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <p className="truncate text-[13px] font-semibold text-foreground">{model.name}</p>
              {isRecommended && (
                <span className="inline-flex items-center gap-1 rounded-full bg-accent/15 px-2 py-0.5 text-[9.5px] font-semibold text-accent">
                  <Star className="h-2.5 w-2.5" aria-hidden />
                  Recommended
                </span>
              )}
              {isLimited && (
                <Badge variant="warning" className="text-[9.5px]">
                  <AlertTriangle className="mr-1 h-2.5 w-2.5" aria-hidden />
                  Limited
                </Badge>
              )}
            </div>
            {metadata && (
              <p className="mt-0.5 truncate text-[10.5px] text-muted-foreground">{metadata}</p>
            )}
            {model.description && (
              <p className="mt-1 line-clamp-2 text-[11px] leading-4 text-muted-foreground">
                {model.description}
              </p>
            )}
            {isUnsupported && (
              <p className="mt-1 text-[11px] text-destructive">
                {compatibility.summary}
                {compatibility.reasons.length > 0 ? ` · ${compatibility.reasons[0]}` : ""}
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-col items-end gap-1 shrink-0">
          {isUnsupported ? (
            <Badge variant="destructive" className="text-[10px]">
              Not compatible
            </Badge>
          ) : isDownloading ? (
            <Badge variant="secondary" className="flex items-center gap-1 text-[10px]">
              <Spinner size={10} />
              Downloading {Math.round(progress)}%
            </Badge>
          ) : isFailed ? (
            <Badge variant="destructive" className="text-[10px]">
              Download failed
            </Badge>
          ) : isInstalled ? (
            isSelected ? (
              <Badge variant="default" className="text-[10px] bg-accent text-white">
                <CheckCircle className="mr-1 h-3 w-3" />
                Selected and verified
              </Badge>
            ) : (
              <Badge variant="secondary" className="text-[10px]">
                Downloaded and verified
              </Badge>
            )
          ) : (
            <Badge variant="outline" className="text-[10px]">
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

interface CompactModelRowProps {
  readonly model: ModelInfoResponse;
  readonly isSelected: boolean;
  readonly isDownloading: boolean;
  readonly progress: number;
  readonly downloadedBytes: number;
  readonly totalBytes: number;
  readonly downloadError: string | null;
  readonly onSelect: () => void;
}

function CompactModelRow({
  model,
  isSelected,
  isDownloading,
  progress,
  downloadedBytes,
  totalBytes,
  downloadError,
  onSelect,
}: CompactModelRowProps) {
  const compatibility = model.compatibility;
  const isUnsupported = compatibility?.level === "unsupported";
  const isFailed = !model.is_installed && !isDownloading && downloadError !== null;
  const languageSummary = formatLanguageSummary(model);
  const sizeLabel = formatModelSize(model.size_bytes);
  const detail = [languageSummary, sizeLabel].filter(Boolean).join(" · ");
  const status = isUnsupported
    ? "Not compatible"
    : isDownloading
      ? `${Math.round(progress)}%`
      : isFailed
        ? "Retry"
        : model.is_installed
          ? isSelected
            ? "Selected"
            : "Ready"
          : "Download";

  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={isUnsupported}
      aria-pressed={isUnsupported ? undefined : isSelected}
      className={[
        "min-w-0 rounded-[10px] border px-2.5 py-2 text-left transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        isUnsupported
          ? "cursor-not-allowed border-border bg-surface opacity-45"
          : isSelected
            ? "border-accent/70 bg-accent/[0.09]"
            : "border-white/[0.065] bg-black/10 hover:border-accent/40 hover:bg-white/[0.035]",
      ].join(" ")}
    >
      <span className="flex min-w-0 items-start justify-between gap-2">
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[11px] font-medium text-zinc-200">{model.name}</span>
          {detail && (
            <span className="mt-0.5 block truncate text-[9.5px] text-zinc-500">{detail}</span>
          )}
        </span>
        <span
          className={[
            "shrink-0 rounded px-1.5 py-0.5 text-[9px] font-medium",
            isUnsupported
              ? "bg-[#FF453A]/10 text-[#ff6961]"
              : isDownloading || isSelected
                ? "bg-[#0A84FF]/15 text-[#64b5ff]"
                : isFailed
                  ? "bg-[#FF453A]/10 text-[#ff6961]"
                  : "bg-white/[0.055] text-zinc-400",
          ].join(" ")}
        >
          {isDownloading && <Spinner size={9} className="mr-1 inline-block" aria-hidden="true" />}
          {status}
        </span>
      </span>
      {isDownloading && (
        <span className="mt-1.5 block">
          <Progress
            value={progress}
            aria-label={`${model.name} download progress`}
            className="h-1"
          />
          <span className="mt-1 block text-[9px] text-zinc-500">
            {Math.round(downloadedBytes / 1_048_576)} MB of {Math.round(totalBytes / 1_048_576)} MB
          </span>
        </span>
      )}
      {isFailed && isSelected && (
        <span className="mt-1 block text-[9.5px] leading-4 text-[#ff6961]">
          {downloadError ? `Download failed: ${downloadError}` : "Download failed. Click to retry."}
        </span>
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
    void navigator.clipboard
      .writeText(transcript)
      .then(() => {
        notify.success("Copied", "Transcript copied to clipboard");
      })
      .catch(() => notify.error("Could not copy the transcript"));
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
        {hotkey
          ? "Hold the shortcut, speak, then release."
          : "Use the microphone button to start and stop recording."}
      </p>

      {/* Hotkey + status */}
      <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-4 py-3">
        <div className="flex items-center gap-3">
          <div className={`h-2 w-2 rounded-full shrink-0 ${stateDot}`} />
          <span className="text-sm text-muted-foreground">{stateLabel}</span>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            disabled={pending || recordingState === "processing"}
            onClick={() => {
              void toggleRecording(backendUrl).catch((err: unknown) =>
                notify.error("Recording failed", String(err)),
              );
            }}
          >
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
          corner of your screen at all times. A green ring shows recording. A blue arc shows
          transcription in progress. You can reposition or reopen it from Settings.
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

  const hotkey = settings ? settings.hotkeys.record_combination : isMacOS() ? "alt" : "ctrl+space";

  const saveMicDevice = useMutation({
    mutationFn: () => patchSettings({ audio: { device_id: selectedDevice } }, baseUrl),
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
      <div className="m-auto w-full max-w-2xl">
        {/* Step indicators - hidden on welcome */}
        {!isWelcome && (
          <div className="mb-3">
            {/* Progress bar */}
            <div className="mb-3 h-1 w-full rounded-full bg-border overflow-hidden">
              <div
                className="h-full rounded-full bg-[#0A84FF] transition-[width]"
                style={{ width: `${progressPct}%` }}
              />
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
                        {done ? (
                          <CheckCircle className="h-3.5 w-3.5" />
                        ) : (
                          <Icon className="h-3 w-3" />
                        )}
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
                      <div
                        className={[
                          "h-px w-6 transition-colors duration-300",
                          done ? "bg-accent" : "bg-border",
                        ].join(" ")}
                      />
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
                onClick={() =>
                  completeOnboarding.mutate(undefined, { onSuccess: () => navigate("dashboard") })
                }
                disabled={isBusy}
                className="text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50"
              >
                Skip setup
              </button>
            )}
          </div>

          <Button
            onClick={() => {
              void handleNext();
            }}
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
