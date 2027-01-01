import {
  AlertTriangle,
  CheckCircle,
  Cpu,
  Download,
  HardDrive,
  Languages,
  Play,
  Square,
  Trash2,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";

import { LanguagePicker } from "@/components/LanguagePicker";
import { LanguageSupportWarning } from "@/components/speech/LanguageSupportWarning";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import type { ModelDownloadSummary } from "@/lib/modelDownloads";
import { formatLanguageSummary, isSpeechModel, languageNamesForModel } from "@/lib/modelCatalog";
import type { EngineInfoResponse, ModelInfoResponse, SpeechEngineStatus } from "@/types/api";
import { cn } from "@/lib/utils";

import { ModelMark } from "./ModelMark";

type BadgeTone = "neutral" | "green" | "blue" | "amber" | "red";

function BadgePill({ children, tone = "neutral" }: { children: ReactNode; tone?: BadgeTone }) {
  const tones: Record<BadgeTone, string> = {
    neutral: "bg-white/[0.055] text-zinc-400",
    green: "bg-[#30D158]/[0.11] text-[#30D158]",
    blue: "bg-[#0A84FF]/[0.12] text-[#64b5ff]",
    amber: "bg-[#FFD60A]/[0.1] text-[#FFD60A]",
    red: "bg-[#FF453A]/[0.11] text-[#ff6961]",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9.5px] font-medium leading-4",
        tones[tone],
      )}
    >
      {children}
    </span>
  );
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB"];
  const index = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, index)).toFixed(1))} ${sizes[index]}`;
}

function hardwareLabel(engine: EngineInfoResponse | undefined): string | null {
  const accelerators = engine?.accelerators ?? [];
  if (accelerators.length === 0) return null;
  if (accelerators.length === 1 && accelerators[0] === "CPU") return "CPU only";
  return accelerators.join(" + ");
}

export interface ModelCardProps {
  model: ModelInfoResponse;
  engine?: EngineInfoResponse;
  active: boolean;
  loading: boolean;
  unloading: boolean;
  deleting: boolean;
  selecting: boolean;
  selectedForUse: boolean;
  downloading: boolean;
  download: ModelDownloadSummary;
  busy: boolean;
  compact?: boolean;
  speechStatus?: SpeechEngineStatus;
  onLoad: () => void;
  onUnload: () => void;
  onDownload: () => void;
  onDelete: () => void;
  onUse: () => void;
  onLanguageChange?: (language: string) => void;
}

export function ModelCard({
  model,
  engine,
  active,
  loading,
  unloading,
  deleting,
  selecting,
  selectedForUse,
  downloading,
  download,
  busy,
  compact = false,
  speechStatus,
  onLoad,
  onUnload,
  onDownload,
  onDelete,
  onUse,
  onLanguageChange,
}: ModelCardProps): React.JSX.Element {
  const speech = isSpeechModel(model);
  const correctionOrAi = model.engine === "correction" || model.engine === "llama_cpp";
  const compatibility = model.compatibility;
  const limited = compatibility?.level === "limited";
  const unsupported = compatibility?.level === "unsupported";
  const downloadActive = downloading || download.active;
  const deleteDisabled = active || selectedForUse || loading || unloading || deleting;
  const languageSummary = formatLanguageSummary(model);
  const languageTitle = languageNamesForModel(model).join(", ");
  const activeLanguageOptions = speechStatus?.languages ?? model.languages ?? [];
  const currentLanguage = speechStatus?.selected_language ?? model.languages?.[0] ?? "auto";
  const showLanguageControl =
    active &&
    speech &&
    activeLanguageOptions.length > 0 &&
    (activeLanguageOptions.length > 1 || speechStatus?.language_supported === false);
  const hardware = hardwareLabel(engine);

  return (
    <article
      data-model-id={model.id}
      data-active={active ? "true" : "false"}
      className={cn(
        "flex min-w-0 flex-col rounded-[15px] border p-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)] transition-colors",
        active
          ? "border-[#0A84FF]/35 bg-[#0A84FF]/[0.065]"
          : "border-white/[0.075] bg-white/[0.035] hover:border-white/[0.12]",
      )}
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <ModelMark engine={model.engine} size={compact ? "sm" : "md"} active={active} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h3
                className={cn(
                  "truncate font-semibold leading-5 tracking-[-0.012em] text-[#f5f5f7]",
                  compact ? "text-[12.5px]" : "text-[13px]",
                )}
                title={model.name}
              >
                {model.name}
              </h3>
              <div className="mt-1 flex flex-wrap items-center gap-1">
                {model.is_default && <BadgePill>Default</BadgePill>}
                {active && (
                  <BadgePill tone={unloading ? "neutral" : "green"}>
                    {unloading ? <Spinner size={9} aria-hidden="true" /> : null}
                    {unloading ? "Unloading" : "Active"}
                  </BadgePill>
                )}
                {selectedForUse && <BadgePill tone="green">In use</BadgePill>}
                {model.tags.includes("imported") && <BadgePill tone="blue">Imported</BadgePill>}
                {model.tags.includes("recommended") && !model.is_default && !active && (
                  <BadgePill tone="blue">Recommended</BadgePill>
                )}
                {model.is_installed && !active && !selectedForUse && !loading && !deleting && (
                  <BadgePill>Downloaded</BadgePill>
                )}
                {loading && (
                  <BadgePill tone="blue">
                    <Spinner size={9} aria-hidden="true" />
                    Loading
                  </BadgePill>
                )}
                {deleting && <BadgePill>Removing</BadgePill>}
                {limited && (
                  <BadgePill tone="amber">
                    <AlertTriangle className="h-2.5 w-2.5" aria-hidden="true" />
                    Limited
                  </BadgePill>
                )}
                {unsupported && (
                  <BadgePill tone="red">
                    <XCircle className="h-2.5 w-2.5" aria-hidden="true" />
                    Not compatible
                  </BadgePill>
                )}
              </div>
            </div>
            <span className="inline-flex shrink-0 items-center gap-1 text-[10px] tabular-nums text-zinc-500">
              <HardDrive className="h-3 w-3" aria-hidden="true" />
              {formatBytes(model.size_bytes)}
            </span>
          </div>
        </div>
      </div>

      {!compact && (
        <p className="mt-2.5 line-clamp-2 text-[11.5px] leading-[1.5] text-zinc-500">
          {model.description}
        </p>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-zinc-500">
        {engine?.name && <span>{engine.name}</span>}
        {hardware && (
          <span className="inline-flex items-center gap-1">
            <Cpu className="h-3 w-3" aria-hidden="true" />
            {hardware}
          </span>
        )}
        {languageSummary && (
          <span className="inline-flex min-w-0 items-center gap-1" title={languageTitle}>
            <Languages className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span className="truncate">{languageSummary}</span>
          </span>
        )}
      </div>

      {compatibility && (limited || unsupported) && (
        <div
          role="note"
          className={cn(
            "mt-2 text-[10.5px] leading-[1.45]",
            unsupported ? "text-[#ff6961]" : "text-[#FFD60A]",
          )}
        >
          <p className="font-medium">{compatibility.summary}</p>
          {compatibility.reasons.length > 0 && (
            <p className="text-zinc-500">{compatibility.reasons.join(" ")}</p>
          )}
        </div>
      )}

      {active && speechStatus?.language_supported === false && (
        <LanguageSupportWarning status={speechStatus} className="mt-1.5" />
      )}

      {showLanguageControl && onLanguageChange && (
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <span className="text-[10px] text-zinc-500">Dictation language</span>
          <LanguagePicker
            compact
            value={currentLanguage}
            languages={activeLanguageOptions}
            allowAuto={model.engine === "whisper" || model.engine === "tinyasr"}
            ariaLabel={`Language for ${model.name}`}
            onSelect={onLanguageChange}
          />
        </div>
      )}

      {downloadActive && (
        <div className="mt-2.5 max-w-md">
          <Progress
            value={download.progress}
            aria-label={`${model.name} download progress`}
            className="h-1.5"
          />
          <div className="mt-1 flex items-center justify-between text-[10px] text-zinc-500">
            <span className="flex items-center gap-1.5">
              <Spinner size={10} aria-hidden="true" />
              Downloading {Math.round(download.progress)}%
            </span>
            <span>
              {formatBytes(download.downloadedBytes)} / {formatBytes(download.totalBytes)}
            </span>
          </div>
        </div>
      )}
      {!downloadActive && download.error && !model.is_installed && (
        <p className="mt-2 text-[10.5px] text-[#ff6961]">Download failed: {download.error}</p>
      )}

      <div className="mt-3 flex items-end justify-between gap-2 pt-0.5">
        <span className="text-[9.5px] text-zinc-600">
          {model.is_installed ? "Stored on this Mac" : "Downloads on demand"}
        </span>
        <div className="flex items-center gap-1">
          {model.is_installed ? (
            <>
              {speech &&
                (active ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={onUnload}
                    disabled={busy}
                    aria-label={`Unload ${model.name}`}
                    className="h-7 rounded-md px-2.5 text-[11px]"
                  >
                    {unloading ? (
                      <Spinner size={11} aria-hidden="true" />
                    ) : (
                      <Square className="h-3 w-3" aria-hidden="true" />
                    )}
                    {unloading ? "Unloading" : "Unload"}
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    onClick={onLoad}
                    disabled={busy}
                    aria-label={`Load ${model.name}`}
                    className="h-7 rounded-md px-2.5 text-[11px]"
                  >
                    {loading ? (
                      <Spinner size={11} aria-hidden="true" />
                    ) : (
                      <Play className="h-3 w-3" aria-hidden="true" />
                    )}
                    {loading ? "Loading" : "Load"}
                  </Button>
                ))}
              {!speech && correctionOrAi && (
                <Button
                  size="sm"
                  variant={selectedForUse ? "outline" : "default"}
                  onClick={onUse}
                  disabled={selecting || selectedForUse}
                  aria-label={`Use ${model.name}`}
                  className="h-7 rounded-md px-2.5 text-[11px]"
                >
                  {selecting ? (
                    <Spinner size={11} aria-hidden="true" />
                  ) : selectedForUse ? (
                    <CheckCircle className="h-3 w-3" aria-hidden="true" />
                  ) : (
                    <Play className="h-3 w-3" aria-hidden="true" />
                  )}
                  {selecting ? "Selecting" : selectedForUse ? "In use" : "Use"}
                </Button>
              )}
              <Button
                size="icon"
                variant="ghost"
                onClick={onDelete}
                disabled={deleteDisabled}
                aria-label={`Delete ${model.name}`}
                title="Remove model from this Mac"
                className="h-7 w-7 rounded-md text-zinc-500 hover:text-[#ff6961]"
              >
                {deleting ? (
                  <Spinner size={11} aria-hidden="true" />
                ) : (
                  <Trash2 className="h-3 w-3" aria-hidden="true" />
                )}
              </Button>
            </>
          ) : (
            <Button
              size="sm"
              onClick={onDownload}
              disabled={unsupported || downloadActive}
              aria-label={`Download ${model.name}`}
              className="h-7 rounded-md px-2.5 text-[11px]"
            >
              {downloadActive ? (
                <Spinner size={11} aria-hidden="true" />
              ) : (
                <Download className="h-3 w-3" aria-hidden="true" />
              )}
              {downloadActive ? "Downloading" : download.error ? "Retry download" : "Download"}
            </Button>
          )}
        </div>
      </div>
    </article>
  );
}
