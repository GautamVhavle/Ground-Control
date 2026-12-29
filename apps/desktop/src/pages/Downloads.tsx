/**
 * Downloads page - manage active and completed model downloads.
 */

import { useCallback, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import { Download, Pause, Play, X, HardDrive } from "lucide-react";

import {
  fetchDownloads,
  fetchDiskUsage,
  pauseDownload,
  resumeDownload,
  cancelDownload,
  fetchModels,
} from "@/services/http";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import type { DownloadJobResponse, DownloadJobState, WebSocketMessage } from "@/types/api";

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

const STATE_LABELS: Record<DownloadJobState, string> = {
  pending: "Pending",
  downloading: "Downloading",
  paused: "Paused",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

const STATE_VARIANTS: Record<
  DownloadJobState,
  "default" | "secondary" | "success" | "destructive" | "warning"
> = {
  pending: "secondary",
  downloading: "default",
  paused: "warning",
  completed: "success",
  failed: "destructive",
  cancelled: "secondary",
};

/** Downloads page - active download queue with progress bars. */
export function Downloads() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();
  const notifiedModelsRef = useRef<Set<string>>(new Set());

  const { data: downloads = [], isLoading } = useQuery({
    queryKey: ["downloads", backendUrl],
    queryFn: () => fetchDownloads(backendUrl),
    // WS events drive instant updates; this is a fallback for missed events.
    refetchInterval: 5000,
  });

  const { data: diskUsage } = useQuery({
    queryKey: ["disk-usage", backendUrl],
    queryFn: () => fetchDiskUsage(backendUrl),
    refetchInterval: 30000,
  });

  // Real-time download progress via WebSocket
  const handleWsMessage = useCallback(
    (msg: WebSocketMessage) => {
      if (
        msg.type === "download_progress" ||
        msg.type === "download_complete" ||
        msg.type === "download_error"
      ) {
        void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] });
        if (msg.type === "download_complete") {
          void queryClient.invalidateQueries({ queryKey: ["disk-usage", backendUrl] });
          const payload = msg.payload as { model_id?: string | null; filename?: string };
          void fetchModels(backendUrl)
            .then((models) => {
              void queryClient.invalidateQueries({ queryKey: ["models", backendUrl] });
              const model = models.find((entry) => entry.id === payload.model_id);
              if (model?.is_installed) {
                // One toast per model even when it has several pinned files.
                if (!notifiedModelsRef.current.has(model.id)) {
                  notifiedModelsRef.current.add(model.id);
                  notify.success("Model downloaded", `${model.name} is ready to use`);
                }
              } else {
                notify.success("Download complete", payload.filename);
              }
            })
            .catch(() => {
              void queryClient.invalidateQueries({ queryKey: ["models", backendUrl] });
            });
        }
        if (msg.type === "download_error") {
          const payload = msg.payload as { error?: string };
          void queryClient.invalidateQueries({ queryKey: ["models", backendUrl] });
          notify.error("Download failed", payload.error);
        }
      }
    },
    [queryClient, backendUrl],
  );

  useWebSocketMessages("*", handleWsMessage);

  const pauseMutation = useMutation({
    mutationFn: (id: string) => pauseDownload(id, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["downloads"] }),
    onError: (err: Error) => notify.error("Failed to pause", err.message),
  });

  const resumeMutation = useMutation({
    mutationFn: (id: string) => resumeDownload(id, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["downloads"] }),
    onError: (err: Error) => notify.error("Failed to resume", err.message),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => cancelDownload(id, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["downloads"] }),
    onError: (err: Error) => notify.error("Failed to cancel", err.message),
  });

  const active = downloads.filter((d) =>
    (["pending", "downloading", "paused"] as DownloadJobState[]).includes(d.state),
  );
  const completed = downloads.filter((d) =>
    (["completed", "failed", "cancelled"] as DownloadJobState[]).includes(d.state),
  );

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-foreground">Downloads</h1>
          <p className="mt-1 text-sm text-muted-foreground">Model download queue and history</p>
        </div>
        {diskUsage && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <HardDrive className="h-4 w-4" />
            <span>{formatBytes(diskUsage.used_bytes)} used</span>
          </div>
        )}
      </div>

      {isLoading ? (
        <div className="flex items-center gap-3 py-8">
          <Spinner size={20} />
          <p className="text-sm text-muted-foreground">Loading downloads…</p>
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          {/* Active downloads */}
          <section>
            <h2 className="mb-3 text-sm font-medium text-muted-foreground uppercase tracking-wide">
              Active ({active.length})
            </h2>
            {active.length === 0 ? (
              <Card>
                <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
                  <Download className="h-8 w-8 text-muted-foreground/40" />
                  <p className="text-sm text-muted-foreground">No active downloads</p>
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-3">
                {active.map((job) => (
                  <DownloadJobCard
                    key={job.id}
                    job={job}
                    onPause={() => pauseMutation.mutate(job.id)}
                    onResume={() => resumeMutation.mutate(job.id)}
                    onCancel={() => cancelMutation.mutate(job.id)}
                    isPausingId={pauseMutation.isPending ? pauseMutation.variables : null}
                    isResumingId={resumeMutation.isPending ? resumeMutation.variables : null}
                    isCancellingId={cancelMutation.isPending ? cancelMutation.variables : null}
                  />
                ))}
              </div>
            )}
          </section>

          {/* Completed downloads */}
          {completed.length > 0 && (
            <section>
              <h2 className="mb-3 text-sm font-medium text-muted-foreground uppercase tracking-wide">
                History ({completed.length})
              </h2>
              <div className="grid gap-2">
                {completed.map((job) => (
                  <DownloadJobCard key={job.id} job={job} />
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

interface DownloadJobCardProps {
  job: DownloadJobResponse;
  onPause?: () => void;
  onResume?: () => void;
  onCancel?: () => void;
  isPausingId?: string | null;
  isResumingId?: string | null;
  isCancellingId?: string | null;
}

function DownloadJobCard({
  job,
  onPause,
  onResume,
  onCancel,
  isPausingId,
  isResumingId,
  isCancellingId,
}: DownloadJobCardProps) {
  const isActive = ["pending", "downloading", "paused"].includes(job.state);

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="truncate text-sm font-medium">{job.filename}</CardTitle>
          <Badge variant={STATE_VARIANTS[job.state]}>{STATE_LABELS[job.state]}</Badge>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {isActive && (
          <div className="flex flex-col gap-1.5">
            <Progress value={job.progress * 100} />
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>{Math.round(job.progress * 100)}%</span>
              <span>
                {formatBytes(job.downloaded_bytes)} / {formatBytes(job.total_bytes)}
              </span>
            </div>
          </div>
        )}

        {job.error_message && <p className="text-xs text-destructive">{job.error_message}</p>}

        {isActive && (
          <div className="flex gap-2">
            {job.state === "downloading" && onPause && (
              <Button
                size="sm"
                variant="outline"
                onClick={onPause}
                disabled={isPausingId === job.id}
              >
                {isPausingId === job.id ? <Spinner size={12} /> : <Pause className="h-3.5 w-3.5" />}
                <span className="ml-1.5">Pause</span>
              </Button>
            )}
            {job.state === "paused" && onResume && (
              <Button
                size="sm"
                variant="outline"
                onClick={onResume}
                disabled={isResumingId === job.id}
              >
                {isResumingId === job.id ? <Spinner size={12} /> : <Play className="h-3.5 w-3.5" />}
                <span className="ml-1.5">Resume</span>
              </Button>
            )}
            {onCancel && (
              <Button
                size="sm"
                variant="ghost"
                className="text-destructive hover:text-destructive"
                onClick={onCancel}
                disabled={isCancellingId === job.id}
              >
                {isCancellingId === job.id ? <Spinner size={12} /> : <X className="h-3.5 w-3.5" />}
                <span className="ml-1.5">Cancel</span>
              </Button>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

