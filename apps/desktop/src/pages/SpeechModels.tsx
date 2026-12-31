/** Download, load and remove speech, polish and voice models on demand. */

import { type CSSProperties, useCallback, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle,
  Cpu,
  Download,
  FolderOpen,
  HardDrive,
  Mic,
  Play,
  Sparkles,
  Square,
  Trash2,
  Upload,
  Volume2,
  XCircle,
} from "lucide-react";

import type {
  ModelInfoResponse,
  SpeechModelLoadedPayload,
  WebSocketMessage,
} from "@/types/api";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { useSpeechStatus } from "@/hooks/useSpeechStatus";
import {
  deleteModel,
  downloadModel,
  fetchAppleFoundationStatus,
  fetchCorrectionStatus,
  fetchDiskUsage,
  fetchDownloads,
  fetchEngines,
  fetchModels,
  importModel,
  patchSettings,
  postSpeechLoad,
  postSpeechUnload,
} from "@/services/http";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { LanguageSupportWarning } from "@/components/speech/LanguageSupportWarning";
import { cn } from "@/lib/utils";
import { summarizeModelDownloads } from "@/lib/modelDownloads";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

const SPEECH_ENGINES: readonly string[] = ["whisper", "phonon"];
const VOICE_ENGINES: readonly string[] = ["voice"];
const CORRECTION_ENGINES: readonly string[] = ["correction"];
const DOWNLOAD_POLL_MS = 1200;

interface ModelLogoSpec {
  src: string;
  provider: string;
  imageClass: string;
  tileStyle: CSSProperties;
}

const MODEL_LOGOS: Readonly<Record<string, ModelLogoSpec>> = {
  phonon: {
    src: "/models/fermion-research.svg",
    provider: "Fermion Research",
    imageClass: "h-5 w-auto",
    tileStyle: { backgroundColor: "#f5f5f7", borderColor: "rgba(255,255,255,0.18)" },
  },
  whisper: {
    src: "/models/openai-whisper.svg",
    provider: "OpenAI Whisper",
    imageClass: "h-6 w-6",
    tileStyle: {},
  },
};

function isEnglishOnly(model: ModelInfoResponse): boolean {
  return model.languages?.length === 1 && model.languages[0] === "en";
}

function BadgePill({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "green" | "blue" | "amber" | "red";
}): React.JSX.Element {
  const tones = {
    neutral: "bg-white/[0.055] text-zinc-400",
    green: "bg-[#30D158]/[0.11] text-[#30D158]",
    blue: "bg-[#0A84FF]/[0.12] text-[#64b5ff]",
    amber: "bg-[#FFD60A]/[0.1] text-[#FFD60A]",
    red: "bg-[#FF453A]/[0.11] text-[#ff6961]",
  };
  return (
    <span className={cn("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9.5px] font-medium", tones[tone])}>
      {children}
    </span>
  );
}

export function SpeechModels(): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();
  const [loadingModelId, setLoadingModelId] = useState<string | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [importEngine, setImportEngine] = useState("phonon");
  const [importPath, setImportPath] = useState("");
  const [importName, setImportName] = useState("");
  const [importId, setImportId] = useState("");

  const { data: models = [], isLoading: modelsLoading } = useQuery({
    queryKey: ["models", backendUrl],
    queryFn: () => fetchModels(backendUrl),
  });
  const { data: speechStatus, isLoading: statusLoading } = useSpeechStatus();
  const { data: engines = [] } = useQuery({
    queryKey: ["model-engines", backendUrl],
    queryFn: () => fetchEngines(backendUrl),
  });
  const { data: correctionStatus } = useQuery({
    queryKey: ["correction-status", backendUrl],
    queryFn: () => fetchCorrectionStatus(backendUrl),
  });
  const { data: appleStatus } = useQuery({
    queryKey: ["apple-foundation-status", backendUrl],
    queryFn: () => fetchAppleFoundationStatus(false, backendUrl),
    staleTime: 60_000,
  });
  const { data: diskUsage } = useQuery({
    queryKey: ["disk-usage", backendUrl],
    queryFn: () => fetchDiskUsage(backendUrl),
    refetchInterval: 30000,
  });
  const { data: downloads = [] } = useQuery({
    queryKey: ["downloads", backendUrl],
    queryFn: () => fetchDownloads(backendUrl),
    refetchInterval: DOWNLOAD_POLL_MS,
  });

  const speechModels = models.filter((model) => SPEECH_ENGINES.includes(model.engine));
  const voiceModels = models.filter((model) => VOICE_ENGINES.includes(model.engine));
  const llmModels = models.filter((model) => model.engine === "llama_cpp");
  const selectedImportEngine = engines.find((engine) => engine.id === importEngine);

  const invalidateModels = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["models", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["disk-usage", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["correction-status", backendUrl] });
  }, [queryClient, backendUrl]);

  const loadMutation = useMutation({
    mutationFn: (modelId: string) => postSpeechLoad({ model_id: modelId }, backendUrl),
    onMutate: (modelId) => setLoadingModelId(modelId),
    onSuccess: () => {
      setLoadingModelId(null);
      void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
    },
    onError: (err: Error) => {
      setLoadingModelId(null);
      void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
      notify.error("Failed to load model", err.message);
    },
  });

  const unloadMutation = useMutation({
    mutationFn: () => postSpeechUnload(backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["speech-status"] }),
    onError: (err: Error) => {
      void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
      notify.error("Failed to unload model", err.message);
    },
  });

  const downloadMutation = useMutation({
    mutationFn: (modelId: string) => downloadModel(modelId, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] }),
    onError: (err: Error) => {
      void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
      notify.error("Download failed", err.message);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (modelId: string) => deleteModel(modelId, backendUrl),
    onSuccess: () => {
      invalidateModels();
      void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
      notify.success("Model removed", "You can download it again any time");
    },
    onError: (err: Error) => notify.error("Failed to delete model", err.message),
  });

  const importMutation = useMutation({
    mutationFn: () =>
      importModel(
        {
          source_path: importPath.trim(),
          engine: importEngine,
          name: importName.trim() || null,
          model_id: importId.trim() || null,
        },
        backendUrl,
      ),
    onSuccess: (model) => {
      invalidateModels();
      setImportPath("");
      setImportName("");
      setImportId("");
      setImportOpen(false);
      notify.success("Model linked", `${model.name} is ready to use from its original folder`);
    },
    onError: (err: Error) => notify.error("Could not import model", err.message),
  });

  const selectMutation = useMutation({
    mutationFn: (model: ModelInfoResponse) => {
      if (model.engine === "correction") {
        return patchSettings({ corrections: { model_id: model.id, provider: "auto" } }, backendUrl);
      }
      return patchSettings(
        { llm: { provider: "llama_cpp", active_model_id: model.path } },
        backendUrl,
      );
    },
    onSuccess: () => {
      invalidateModels();
      void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] });
      void queryClient.invalidateQueries({ queryKey: ["correction-status", backendUrl] });
      notify.success("Model selected", "Ground Control will use it for the next request");
    },
    onError: (err: Error) => notify.error("Could not select model", err.message),
  });

  const engineBusy =
    speechStatus?.is_loading === true || loadMutation.isPending || unloadMutation.isPending;

  const handleWsMessage = useCallback(
    (msg: WebSocketMessage) => {
      if (msg.type === "speech_model_loading") {
        setLoadingModelId((msg.payload as { model_id?: string }).model_id ?? null);
      } else if (msg.type === "speech_model_loaded") {
        setLoadingModelId(null);
        void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
        if (!(msg.payload as Partial<SpeechModelLoadedPayload>).fallback_from) {
          notify.success("Model loaded", "Speech engine is ready");
        }
      } else if (msg.type === "speech_model_error") {
        setLoadingModelId(null);
        void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
        notify.error("Model load failed", (msg.payload as { error?: string }).error ?? "Unknown error");
      } else if (msg.type === "speech_model_unloaded") {
        void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
        notify.info("Model unloaded");
      } else if (msg.type === "download_complete") {
        void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
        invalidateModels();
      } else if (msg.type === "download_error") {
        void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
        notify.error("Download failed", (msg.payload as { error?: string }).error ?? "Unknown error");
      }
    },
    [queryClient, backendUrl, invalidateModels],
  );
  useWebSocketMessages("*", handleWsMessage);

  const isLoading = modelsLoading || statusLoading;

  const renderModelRow = (model: ModelInfoResponse): React.JSX.Element => {
    const isActive = speechStatus?.is_loaded === true && speechStatus.model_id === model.id;
    const isThisLoading =
      loadingModelId === model.id || (loadMutation.isPending && loadMutation.variables === model.id);
    const isThisUnloading = isActive && unloadMutation.isPending;
    const isSpeechModel = SPEECH_ENGINES.includes(model.engine);
    const isCorrectionModel = CORRECTION_ENGINES.includes(model.engine);
    const isCorrectionInUse =
      isCorrectionModel &&
      model.is_installed &&
      correctionStatus?.enabled &&
      correctionStatus.installed &&
      correctionStatus.model_id === model.id;
    const compatibility = model.compatibility;
    const isUnsupported = compatibility?.level === "unsupported";
    const isLimited = compatibility?.level === "limited";
    const downloadSummary = summarizeModelDownloads(downloads, model.id, model.size_bytes);
    const isThisDownloading =
      downloadSummary.active ||
      (downloadMutation.isPending && downloadMutation.variables === model.id);
    const isThisDeleting = deleteMutation.isPending && deleteMutation.variables === model.id;
    const isThisSelecting = selectMutation.isPending && selectMutation.variables.id === model.id;
    const isThisDeleteDisabled = isActive || isThisLoading || isThisUnloading || isThisDeleting;
    const CategoryIcon =
      model.engine === "llama_cpp"
        ? Cpu
        : isCorrectionModel
          ? Sparkles
          : speechModels.includes(model)
            ? Mic
            : Volume2;

    return (
      <div
        key={model.id}
        className={cn("settings-row !items-start", isActive && "bg-[#0A84FF]/[0.045]")}
        data-active={isActive ? "true" : "false"}
      >
        {(() => {
          const logo = MODEL_LOGOS[model.engine];
          return logo ? (
            <span
              className="settings-icon mt-0.5 overflow-hidden p-1"
              data-tone={isActive ? "accent" : undefined}
              style={logo.tileStyle}
              aria-hidden="true"
            >
              <img
                src={logo.src}
                alt=""
                data-model-logo={logo.provider}
                className={cn(logo.imageClass, "object-contain")}
                draggable={false}
              />
            </span>
          ) : (
            <span
              className="settings-icon mt-0.5"
              data-tone={isActive ? "accent" : undefined}
              aria-hidden="true"
            >
              <CategoryIcon className="h-[15px] w-[15px]" strokeWidth={1.8} />
            </span>
          );
        })()}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <h3 className="settings-title">{model.name}</h3>
            {model.is_default && <BadgePill>Default</BadgePill>}
            {model.tags.includes("imported") && <BadgePill tone="blue">Imported</BadgePill>}
            {model.tags.includes("recommended") && !model.is_default && !isActive && !isThisLoading && (
              <BadgePill tone="blue">Recommended</BadgePill>
            )}
            {isActive && !isThisUnloading && <BadgePill tone="green">Active</BadgePill>}
            {isCorrectionInUse && <BadgePill tone="green">In use</BadgePill>}
            {isThisLoading && (
              <BadgePill tone="blue">
                <Spinner size={9} aria-hidden />
                Loading…
              </BadgePill>
            )}
            {isThisUnloading && <BadgePill>Unloading…</BadgePill>}
            {isEnglishOnly(model) && <BadgePill>English only</BadgePill>}
            {model.is_installed && !isActive && !isCorrectionInUse && !isThisLoading && (
              <BadgePill>Downloaded</BadgePill>
            )}
            {isLimited && (
              <BadgePill tone="amber">
                <AlertTriangle className="h-2.5 w-2.5" aria-hidden />
                Limited
              </BadgePill>
            )}
            {isUnsupported && (
              <BadgePill tone="red">
                <XCircle className="h-2.5 w-2.5" aria-hidden />
                Not compatible
              </BadgePill>
            )}
          </div>
          <p className="settings-description">{model.description}</p>

          {compatibility && (isUnsupported || isLimited) && (
            <div
              role="note"
              className={cn(
                "mt-2 text-[11px] leading-[1.45]",
                isUnsupported ? "text-[#ff6961]" : "text-[#FFD60A]",
              )}
            >
              <p className="font-medium">{compatibility.summary}</p>
              {compatibility.reasons.length > 0 && (
                <p className="text-zinc-500">{compatibility.reasons.join(" ")}</p>
              )}
            </div>
          )}
          {isActive && <LanguageSupportWarning status={speechStatus} className="mt-1.5" />}

          {isThisDownloading && (
            <div className="mt-2.5 max-w-md">
              <Progress
                value={downloadSummary.progress}
                aria-label={`${model.name} download progress`}
                className="h-1.5"
              />
              <div className="mt-1 flex items-center justify-between text-[10px] text-zinc-500">
                <span className="flex items-center gap-1.5">
                  <Spinner size={10} aria-hidden />
                  Downloading… {Math.round(downloadSummary.progress)}%
                </span>
                <span>
                  {formatBytes(downloadSummary.downloadedBytes)} / {formatBytes(downloadSummary.totalBytes)}
                </span>
              </div>
            </div>
          )}
          {!isThisDownloading && downloadSummary.error && !model.is_installed && (
            <p className="mt-2 text-[10.5px] text-[#ff6961]">Download failed: {downloadSummary.error}</p>
          )}
        </div>

        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <span className="inline-flex items-center gap-1 text-[10px] tabular-nums text-zinc-500">
            <HardDrive className="h-3 w-3" aria-hidden />
            {formatBytes(model.size_bytes)}
          </span>
          <div className="flex items-center gap-1">
            {model.is_installed ? (
              <>
                {isSpeechModel &&
                  (isActive ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => unloadMutation.mutate()}
                      disabled={engineBusy}
                      aria-label={`Unload ${model.name}`}
                      className="h-7 rounded-md px-2.5 text-[11px]"
                    >
                      {isThisUnloading ? <Spinner size={11} aria-hidden /> : <Square className="h-3 w-3" aria-hidden />}
                      {isThisUnloading ? "Unloading…" : "Unload"}
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      onClick={() => loadMutation.mutate(model.id)}
                      disabled={engineBusy}
                      aria-label={`Load ${model.name}`}
                      className="h-7 rounded-md px-2.5 text-[11px]"
                    >
                      {isThisLoading ? <Spinner size={11} aria-hidden /> : <Play className="h-3 w-3" aria-hidden />}
                      {isThisLoading ? "Loading…" : "Load"}
                    </Button>
                  ))}
                {!isSpeechModel && (isCorrectionModel || model.engine === "llama_cpp") && (
                  <Button
                    size="sm"
                    variant={isCorrectionInUse ? "outline" : "default"}
                    onClick={() => selectMutation.mutate(model)}
                    disabled={isThisSelecting || isCorrectionInUse}
                    aria-label={`Use ${model.name}`}
                    className="h-7 rounded-md px-2.5 text-[11px]"
                  >
                    {isThisSelecting ? <Spinner size={11} aria-hidden /> : isCorrectionInUse ? <CheckCircle className="h-3 w-3" aria-hidden /> : <Play className="h-3 w-3" aria-hidden />}
                    {isThisSelecting ? "Selecting..." : isCorrectionInUse ? "In use" : "Use"}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-7 rounded-md px-2 text-[11px] text-zinc-500 hover:text-[#ff6961]"
                  onClick={() => deleteMutation.mutate(model.id)}
                  disabled={isThisDeleteDisabled}
                  aria-label={`Delete ${model.name}`}
                >
                  {isThisDeleting ? <Spinner size={11} aria-hidden /> : <Trash2 className="h-3 w-3" aria-hidden />}
                  {isThisDeleting ? "Deleting…" : "Delete"}
                </Button>
              </>
            ) : (
              <Button
                size="sm"
                onClick={() => downloadMutation.mutate(model.id)}
                disabled={isUnsupported || isThisDownloading}
                aria-label={`Download ${model.name}`}
                className="h-7 rounded-md px-2.5 text-[11px]"
              >
                {isThisDownloading ? <Spinner size={11} aria-hidden /> : <Download className="h-3 w-3" aria-hidden />}
                {isThisDownloading ? "Downloading…" : downloadSummary.error ? "Retry download" : "Download"}
              </Button>
            )}
          </div>
        </div>
      </div>
    );
  };

  const renderSection = (
    id: string,
    title: string,
    description: string | null,
    items: ModelInfoResponse[],
    leading?: React.ReactNode,
  ): React.JSX.Element | null =>
    items.length === 0 && !leading ? null : (
      <section aria-labelledby={id}>
        <div className="mb-1.5 flex items-baseline gap-2 px-1">
          <h2 id={id} className="section-label !mb-0">{title}</h2>
          {description && <p className="text-[10.5px] text-zinc-500">{description}</p>}
        </div>
        <div className="settings-group">{leading}{items.map(renderModelRow)}</div>
      </section>
    );

  const appleAvailable = appleStatus?.model_available === true;
  const engineModelInstalled = (engineId: string): boolean => {
    if (engineId === "correction") {
      return correctionStatus?.installed === true || appleAvailable;
    }
    return models.some((model) => model.is_installed && model.engine === engineId);
  };
  return (
    <PageShell>
      <PageHeader
        title="Models"
        description="Download only what you use. Nothing ships inside the app."
        actions={
          <>
          {diskUsage && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.045] px-2.5 py-1 text-[11px] tabular-nums text-zinc-400">
              <HardDrive className="h-3 w-3" aria-hidden />
              {formatBytes(diskUsage.used_bytes)}
            </span>
          )}
          {speechStatus?.is_loaded && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#30D158]/[0.1] px-2.5 py-1 text-[11px] font-medium text-[#30D158]">
              <CheckCircle className="h-3 w-3" aria-hidden />
              {speechStatus.display_name ?? speechStatus.model_id ?? "Model"} loaded
            </span>
          )}
          <Button
            size="sm"
            variant={importOpen ? "outline" : "default"}
            onClick={() => setImportOpen((open) => !open)}
            aria-expanded={importOpen}
            className="h-8 rounded-lg px-3 text-xs"
          >
            <Upload className="h-3.5 w-3.5" aria-hidden />
            Import model
          </Button>
          </>
        }
      />

      {engines.length > 0 && (
        <section aria-labelledby="engines-heading" aria-label="Model engines">
          <div className="mb-2 flex flex-wrap items-baseline gap-x-2 gap-y-1 px-1">
            <h2 id="engines-heading" className="section-label !mb-0">MODEL ENGINES</h2>
            <p className="text-[10.5px] text-zinc-500">
              Installed means a usable model is ready. Supported means the runtime is present.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {engines.map((engine) => {
              const installed = engine.available && engineModelInstalled(engine.id);
              const state = !engine.available ? "unavailable" : installed ? "installed" : "supported";
              return (
                <span
                  key={engine.id}
                  title={`${engine.runtime}. ${engine.formats[0]}`}
                  className={cn(
                    "inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11px]",
                    state === "installed"
                      ? "border-[#30D158]/20 bg-[#30D158]/[0.07] text-zinc-100"
                      : "border-white/[0.065] bg-white/[0.025] text-zinc-400",
                  )}
                >
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      state === "installed"
                        ? "bg-[#30D158]"
                        : state === "unavailable"
                          ? "bg-amber-400"
                          : "bg-zinc-600",
                    )}
                    aria-hidden
                  />
                  <span className="font-medium text-zinc-200">{engine.name}</span>
                  <span className="text-[10px] text-zinc-500">
                    {state === "installed" ? "Installed" : state === "supported" ? "Supported" : "Unavailable"}
                  </span>
                </span>
              );
            })}
          </div>
        </section>
      )}

      {importOpen && (
        <section className="settings-group" aria-labelledby="import-model-heading">
          <div className="flex items-start gap-3 px-4 py-3.5">
            <span className="settings-icon" data-tone="accent" aria-hidden><FolderOpen className="h-[15px] w-[15px]" /></span>
            <div className="min-w-0 flex-1">
              <h2 id="import-model-heading" className="settings-title">Import a local model</h2>
              <p className="settings-description">Ground Control validates the folder and links it in place. Your files are not copied or modified.</p>
            </div>
          </div>
          <div className="grid gap-3 border-t border-white/[0.065] bg-black/[0.04] px-4 py-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300">
              Engine
              <select
                value={importEngine}
                onChange={(event) => setImportEngine(event.currentTarget.value)}
                aria-label="Import engine"
                className="h-9 rounded-lg border border-white/[0.075] bg-[#17171b] px-2.5 text-xs text-zinc-200 outline-none focus:ring-2 focus:ring-accent"
              >
                {(engines.length > 0 ? engines : [{ id: "phonon", name: "Phonon" }, { id: "whisper", name: "Whisper" }, { id: "correction", name: "Local Polish" }, { id: "llama_cpp", name: "llama.cpp" }]).map((engine) => (
                  <option key={engine.id} value={engine.id}>{engine.name}</option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300">
              {selectedImportEngine?.source_kind === "file" ? "GGUF file path" : "Model folder path"}
              <Input
                value={importPath}
                onChange={(event) => setImportPath(event.currentTarget.value)}
                placeholder={selectedImportEngine?.source_kind === "file" ? "/Users/you/Models/model.gguf" : "/Users/you/Models/my-model"}
                aria-label="Model source path"
                className="h-9 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300">
              Display name <span className="font-normal text-zinc-500">(optional)</span>
              <Input value={importName} onChange={(event) => setImportName(event.currentTarget.value)} placeholder="My local model" aria-label="Imported model name" className="h-9 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs" />
            </label>
            <label className="flex flex-col gap-1.5 text-[11px] font-medium text-zinc-300">
              Model ID <span className="font-normal text-zinc-500">(optional)</span>
              <Input value={importId} onChange={(event) => setImportId(event.currentTarget.value)} placeholder="my-local-model" aria-label="Imported model ID" className="h-9 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs" />
            </label>
            <div className="sm:col-span-2 flex flex-wrap items-center gap-2">
              <Button onClick={() => importMutation.mutate()} disabled={!importPath.trim() || importMutation.isPending} className="h-8 rounded-lg px-3 text-xs">
                {importMutation.isPending ? <Spinner size={12} aria-hidden /> : <Upload className="h-3.5 w-3.5" aria-hidden />}
                {importMutation.isPending ? "Validating..." : "Link model"}
              </Button>
              <span className="text-[10px] text-zinc-500">{selectedImportEngine?.formats[0] ?? "Select an engine to see accepted files"}</span>
            </div>
          </div>
        </section>
      )}

      {engineBusy && (
        <div className="flex items-center gap-2.5 rounded-[12px] bg-white/[0.04] px-3.5 py-2.5 text-xs text-zinc-300" role="status">
          <Spinner size={14} />
          {loadingModelId
            ? `Loading ${loadingModelId}…`
            : speechStatus?.is_loading
              ? "Loading speech model…"
              : "Updating model…"}
        </div>
      )}

      {isLoading ? (
        <div className="flex items-center gap-3 py-12 text-sm text-muted-foreground">
          <Spinner size={18} />
          Loading models…
        </div>
      ) : speechModels.length === 0 && voiceModels.length === 0 && llmModels.length === 0 ? (
        <div className="flex flex-col items-center gap-3 py-16 text-center">
          <Cpu className="h-9 w-9 text-zinc-600" />
          <p className="text-sm text-muted-foreground">No speech models found</p>
        </div>
      ) : (
        <div className="flex flex-col gap-5">
          {renderSection("speech-recognition-heading", "SPEECH RECOGNITION", null, speechModels)}
          {renderSection("local-language-heading", "LOCAL LANGUAGE", "Imported GGUF models for llama.cpp", llmModels)}
          {renderSection("voice-models-heading", "Voice", "Reads Voice Agent answers aloud", voiceModels)}
        </div>
      )}
    </PageShell>
  );
}
