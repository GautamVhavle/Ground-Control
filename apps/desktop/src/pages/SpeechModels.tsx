/** Download, load and manage speech, polish, local AI and voice models. */

import { useCallback, useDeferredValue, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle, HardDrive, Search, Upload } from "lucide-react";

import { EngineOverview } from "@/components/models/EngineOverview";
import { ImportModelDialog } from "@/components/models/ImportModelDialog";
import { ModelCard } from "@/components/models/ModelCard";
import { ModelsToolbar } from "@/components/models/ModelsToolbar";
import { TinyAsrPackGrid } from "@/components/models/TinyAsrPackGrid";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { useSpeechStatus } from "@/hooks/useSpeechStatus";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { summarizeModelDownloads } from "@/lib/modelDownloads";
import {
  PROVIDER_ORDER,
  TASK_LABELS,
  featuredTinyAsrPacks,
  filterAndSortModels,
  groupModelsByProvider,
  languageFamiliesForModels,
  modelProvider,
  taskCounts,
  taskForModel,
} from "@/lib/modelCatalog";
import type { ModelFilters, ModelTask } from "@/lib/modelCatalog";
import {
  deleteModel,
  downloadModel,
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
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import type { ModelInfoResponse, SpeechModelLoadedPayload, WebSocketMessage } from "@/types/api";

const DOWNLOAD_POLL_MS = 1200;
const TINYASR_PREVIEW_COUNT = 6;

function defaultFilters(task: ModelTask = "speech"): ModelFilters {
  return {
    task,
    search: "",
    engine: "all",
    provider: "all",
    language: "all",
    hardware: "all",
    status: "all",
    sort: "recommended",
  };
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB"];
  const index = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, index)).toFixed(1))} ${sizes[index]}`;
}

function sectionId(provider: string): string {
  return `provider-${provider.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
}

export function SpeechModels(): React.JSX.Element {
  const backendUrl = useConnectionStore((state) => state.backendUrl);
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<ModelFilters>(() => defaultFilters());
  const [showAllTiny, setShowAllTiny] = useState(false);
  const [loadingModelId, setLoadingModelId] = useState<string | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [importEngine, setImportEngine] = useState("phonon");
  const [importPath, setImportPath] = useState("");
  const [importName, setImportName] = useState("");
  const [importId, setImportId] = useState("");
  const deferredSearch = useDeferredValue(filters.search);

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
  const { data: diskUsage } = useQuery({
    queryKey: ["disk-usage", backendUrl],
    queryFn: () => fetchDiskUsage(backendUrl),
    refetchInterval: 30_000,
  });
  const { data: downloads = [] } = useQuery({
    queryKey: ["downloads", backendUrl],
    queryFn: () => fetchDownloads(backendUrl),
    refetchInterval: DOWNLOAD_POLL_MS,
  });

  const invalidateModels = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["models", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["disk-usage", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["correction-status", backendUrl] });
  }, [queryClient, backendUrl]);

  const loadMutation = useMutation({
    mutationFn: (modelId: string) => postSpeechLoad({ model_id: modelId }, backendUrl),
    onMutate: (modelId) => setLoadingModelId(modelId),
    onSuccess: (status) => {
      setLoadingModelId(null);
      queryClient.setQueryData(["speech-status", backendUrl], status);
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

  const languageMutation = useMutation({
    mutationFn: (language: string) => patchSettings({ speech: { language } }, backendUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["speech-status", backendUrl] });
      void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] });
    },
    onError: (err: Error) => notify.error("Could not change language", err.message),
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
        notify.error(
          "Model load failed",
          (msg.payload as { error?: string }).error ?? "Unknown error",
        );
      } else if (msg.type === "speech_model_unloaded") {
        void queryClient.invalidateQueries({ queryKey: ["speech-status"] });
        notify.info("Model unloaded");
      } else if (msg.type === "download_complete") {
        void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
        invalidateModels();
      } else if (msg.type === "download_error") {
        void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
        notify.error(
          "Download failed",
          (msg.payload as { error?: string }).error ?? "Unknown error",
        );
      }
    },
    [queryClient, backendUrl, invalidateModels],
  );
  useWebSocketMessages("*", handleWsMessage);

  useEffect(() => {
    setShowAllTiny(false);
  }, [
    filters.task,
    filters.search,
    filters.engine,
    filters.provider,
    filters.language,
    filters.hardware,
    filters.status,
  ]);

  const taskModels = useMemo(
    () => models.filter((model) => taskForModel(model) === filters.task),
    [models, filters.task],
  );
  const counts = useMemo(() => taskCounts(models), [models]);
  const providers = useMemo(() => {
    const set = new Set(taskModels.map(modelProvider));
    return [...set].sort((a, b) => {
      const ai = PROVIDER_ORDER.indexOf(a);
      const bi = PROVIDER_ORDER.indexOf(b);
      return (
        (ai === -1 ? PROVIDER_ORDER.length : ai) - (bi === -1 ? PROVIDER_ORDER.length : bi) ||
        a.localeCompare(b)
      );
    });
  }, [taskModels]);
  const languages = useMemo(() => languageFamiliesForModels(taskModels), [taskModels]);
  const effectiveFilters = useMemo(
    () => ({ ...filters, search: deferredSearch }),
    [filters, deferredSearch],
  );
  const filteredModels = useMemo(
    () => filterAndSortModels(models, engines, effectiveFilters),
    [models, engines, effectiveFilters],
  );
  const groups = useMemo(() => groupModelsByProvider(filteredModels), [filteredModels]);
  const hasActiveFilters =
    filters.search.trim().length > 0 ||
    filters.engine !== "all" ||
    filters.provider !== "all" ||
    filters.language !== "all" ||
    filters.hardware !== "all" ||
    filters.status !== "all" ||
    filters.sort !== "recommended";

  const updateFilters = useCallback((patch: Partial<ModelFilters>) => {
    setFilters((previous) => {
      if (patch.task && patch.task !== previous.task) {
        return { ...defaultFilters(patch.task), sort: previous.sort };
      }
      return { ...previous, ...patch };
    });
  }, []);
  const resetFilters = useCallback(() => {
    setFilters((previous) => defaultFilters(previous.task));
  }, []);
  const selectEngine = useCallback((engineId: string) => {
    const task: ModelTask =
      engineId === "correction"
        ? "polish"
        : engineId === "llama_cpp"
          ? "ai"
          : engineId === "voice"
            ? "voice"
            : "speech";
    setFilters((previous) => ({
      ...defaultFilters(task),
      engine: previous.task === task && previous.engine === engineId ? "all" : engineId,
    }));
  }, []);

  const renderModelCard = (model: ModelInfoResponse, compact = false): React.JSX.Element => {
    const active = speechStatus?.is_loaded === true && speechStatus.model_id === model.id;
    const loading =
      loadingModelId === model.id ||
      (loadMutation.isPending && loadMutation.variables === model.id);
    const unloading = active && unloadMutation.isPending;
    const selectedForUse =
      model.engine === "correction" &&
      model.is_installed &&
      correctionStatus?.enabled === true &&
      correctionStatus.installed &&
      correctionStatus.model_id === model.id;
    const downloadSummary = summarizeModelDownloads(downloads, model.id, model.size_bytes);
    const downloading =
      downloadSummary.active ||
      (downloadMutation.isPending && downloadMutation.variables === model.id);
    const deleting = deleteMutation.isPending && deleteMutation.variables === model.id;
    const selecting = selectMutation.isPending && selectMutation.variables.id === model.id;
    return (
      <ModelCard
        key={model.id}
        model={model}
        engine={engines.find((item) => item.id === model.engine)}
        active={active}
        loading={loading}
        unloading={unloading}
        deleting={deleting}
        selecting={selecting}
        selectedForUse={selectedForUse}
        downloading={downloading}
        download={downloadSummary}
        busy={engineBusy}
        compact={compact}
        speechStatus={speechStatus}
        onLoad={() => loadMutation.mutate(model.id)}
        onUnload={() => unloadMutation.mutate()}
        onDownload={() => downloadMutation.mutate(model.id)}
        onDelete={() => deleteMutation.mutate(model.id)}
        onUse={() => selectMutation.mutate(model)}
        onLanguageChange={active ? (language) => languageMutation.mutate(language) : undefined}
      />
    );
  };

  const isLoading = modelsLoading || statusLoading;
  const emptyCatalogLabel =
    filters.task === "speech"
      ? "No speech models found"
      : `No ${TASK_LABELS[filters.task].toLowerCase()} models found`;

  return (
    <PageShell width="wide">
      <PageHeader
        title="Models"
        description="Choose an engine, then download only the models you use."
        actions={
          <>
            {diskUsage && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.045] px-2.5 py-1 text-[11px] tabular-nums text-zinc-400">
                <HardDrive className="h-3 w-3" aria-hidden="true" />
                {formatBytes(diskUsage.used_bytes)}
              </span>
            )}
            {speechStatus?.is_loaded && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#30D158]/[0.1] px-2.5 py-1 text-[11px] font-medium text-[#30D158]">
                <CheckCircle className="h-3 w-3" aria-hidden="true" />
                {speechStatus.display_name ?? speechStatus.model_id ?? "Model"} loaded
              </span>
            )}
            <Button
              size="sm"
              variant={importOpen ? "outline" : "default"}
              onClick={() => setImportOpen(true)}
              aria-expanded={importOpen}
              aria-haspopup="dialog"
              className="h-8 rounded-lg px-3 text-xs"
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              Import model
            </Button>
          </>
        }
      />

      <EngineOverview
        engines={engines}
        models={models}
        selectedEngine={filters.engine}
        activeEngine={speechStatus?.engine}
        onSelect={selectEngine}
      />

      {isLoading ? (
        <div className="flex items-center gap-3 py-12 text-sm text-muted-foreground">
          <Spinner size={18} />
          Loading models…
        </div>
      ) : (
        <>
          <ModelsToolbar
            filters={filters}
            counts={counts}
            providers={providers}
            languages={languages}
            resultCount={filteredModels.length}
            totalCount={taskModels.length}
            hasActiveFilters={hasActiveFilters}
            onChange={updateFilters}
            onReset={resetFilters}
          />

          {engineBusy && (
            <div
              className="flex items-center gap-2.5 rounded-[12px] bg-white/[0.04] px-3.5 py-2.5 text-xs text-zinc-300"
              role="status"
            >
              <Spinner size={14} />
              {loadingModelId
                ? `Loading ${loadingModelId}…`
                : speechStatus?.is_loading
                  ? "Loading speech model…"
                  : "Updating model…"}
            </div>
          )}

          {models.length === 0 ? (
            <div className="flex flex-col items-center gap-3 py-16 text-center">
              <Search className="h-9 w-9 text-zinc-600" aria-hidden="true" />
              <p className="text-sm text-muted-foreground">{emptyCatalogLabel}</p>
            </div>
          ) : filteredModels.length === 0 ? (
            <div className="flex flex-col items-center gap-3 py-16 text-center">
              <Search className="h-9 w-9 text-zinc-600" aria-hidden="true" />
              <p className="text-sm text-muted-foreground">No models match these filters</p>
              <Button
                variant="outline"
                size="sm"
                onClick={resetFilters}
                className="h-8 rounded-lg text-xs"
              >
                Clear filters
              </Button>
            </div>
          ) : (
            <div className="flex flex-col gap-5">
              {groups.map((group) => {
                const id = sectionId(group.provider);
                const groupEngines = [...new Set(group.models.map((model) => model.engine))]
                  .map((engineId) => engines.find((engine) => engine.id === engineId))
                  .filter((engine): engine is NonNullable<typeof engine> => Boolean(engine));
                const singleEngine = groupEngines.length === 1 ? groupEngines[0] : undefined;
                const engineSummary = singleEngine
                  ? `${singleEngine.name} · ${singleEngine.hardware || singleEngine.runtime}`
                  : group.provider === "Imported"
                    ? "Linked from this Mac"
                    : "Multiple runtimes";
                const isTelegram = group.provider === "Telegram";
                const ordered =
                  isTelegram && !hasActiveFilters
                    ? featuredTinyAsrPacks(group.models)
                    : group.models;
                const visible =
                  isTelegram && !showAllTiny && !hasActiveFilters
                    ? ordered.slice(0, TINYASR_PREVIEW_COUNT)
                    : ordered;
                return (
                  <section key={group.provider} aria-labelledby={id}>
                    <div className="mb-2 flex items-center justify-between gap-3 px-1">
                      <div className="flex min-w-0 items-baseline gap-2">
                        <h2 id={id} className="text-[12.5px] font-semibold text-zinc-100">
                          {group.provider}
                        </h2>
                        <span className="truncate text-[10px] text-zinc-500">{engineSummary}</span>
                      </div>
                      <span className="shrink-0 text-[10px] text-zinc-500">
                        {group.models.length} {group.models.length === 1 ? "model" : "models"}
                      </span>
                    </div>
                    {isTelegram ? (
                      <TinyAsrPackGrid
                        visibleModels={visible}
                        totalCount={group.models.length}
                        showAll={showAllTiny}
                        onToggleShowAll={() => setShowAllTiny((value) => !value)}
                        renderModel={(model) => renderModelCard(model, true)}
                      />
                    ) : (
                      <div className="grid gap-2.5 lg:grid-cols-2">
                        {visible.map((model) => renderModelCard(model))}
                      </div>
                    )}
                  </section>
                );
              })}
            </div>
          )}
        </>
      )}

      <ImportModelDialog
        open={importOpen}
        onOpenChange={setImportOpen}
        engines={engines}
        engine={importEngine}
        path={importPath}
        name={importName}
        modelId={importId}
        pending={importMutation.isPending}
        onEngineChange={setImportEngine}
        onPathChange={setImportPath}
        onNameChange={setImportName}
        onModelIdChange={setImportId}
        onSubmit={() => importMutation.mutate()}
      />
    </PageShell>
  );
}
