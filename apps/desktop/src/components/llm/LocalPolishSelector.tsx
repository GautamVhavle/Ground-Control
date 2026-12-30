/** Local LLM engines used for private polish, moved into AI Providers. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle, Download, Sparkles, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { summarizeModelDownloads } from "@/lib/modelDownloads";
import {
  deleteModel,
  downloadModel,
  fetchAppleFoundationStatus,
  fetchCorrectionStatus,
  fetchDownloads,
  fetchModels,
  patchSettings,
} from "@/services/http";
import { notify } from "@/stores/notifications";

interface LocalPolishSelectorProps {
  backendUrl: string;
}

const APPLE_ID = "apple-foundation-models";

/** Selects Apple Foundation Models or an installed Qwen polish model for Local Polish. */
export function LocalPolishSelector({ backendUrl }: LocalPolishSelectorProps): React.JSX.Element {
  const queryClient = useQueryClient();
  const { data: models = [] } = useQuery({
    queryKey: ["models", backendUrl],
    queryFn: () => fetchModels(backendUrl),
  });
  const { data: status } = useQuery({
    queryKey: ["correction-status", backendUrl],
    queryFn: () => fetchCorrectionStatus(backendUrl),
    refetchInterval: (query) => {
      const current = query.state.data;
      return current?.enabled && current.provider === "apple" && current.state === "warming"
        ? 1_500
        : false;
    },
    refetchIntervalInBackground: true,
  });
  const { data: apple } = useQuery({
    queryKey: ["apple-foundation-status", backendUrl],
    queryFn: () => fetchAppleFoundationStatus(false, backendUrl),
  });
  const { data: downloads = [] } = useQuery({
    queryKey: ["downloads", backendUrl],
    queryFn: () => fetchDownloads(backendUrl),
    refetchInterval: 1_200,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["models", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["correction-status", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["apple-foundation-status", backendUrl] });
    void queryClient.invalidateQueries({ queryKey: ["settings", backendUrl] });
  };

  const chooseMutation = useMutation({
    mutationFn: (selection: { provider: "apple" | "mlx"; modelId?: string }) =>
      patchSettings(
        {
          corrections: {
            provider: selection.provider,
            ...(selection.modelId ? { model_id: selection.modelId } : {}),
          },
        },
        backendUrl,
      ),
    onSuccess: (_data, selection) => {
      invalidate();
      notify.success(
        selection.provider === "apple" ? "Apple Foundation Models selected" : "Local polish model selected",
        selection.provider === "apple"
          ? "Ground Control is warming it on this Mac. Qwen stays ready as fallback."
          : "Ground Control will use this engine for the next rewrite",
      );
    },
    onError: (error: Error) => notify.error("Could not select the polish engine", error.message),
  });

  const downloadMutation = useMutation({
    mutationFn: (modelId: string) => downloadModel(modelId, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["downloads", backendUrl] }),
    onError: (error: Error) => notify.error("Could not download the model", error.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (modelId: string) => deleteModel(modelId, backendUrl),
    onSuccess: invalidate,
    onError: (error: Error) => notify.error("Could not remove the model", error.message),
  });

  const correctionModels = models.filter((model) => model.engine === "correction");
  const appleInUse = status?.provider === "apple" && status.model_id === APPLE_ID;
  const appleState = status?.state ?? (status?.ready ? "ready" : "warming");

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Local Polish engines</CardTitle>
        <p className="text-xs leading-5 text-muted-foreground">
          Default uses instant deterministic cleanup for fillers, punctuation and spoken corrections. Choose an
          on-device LLM for Professional, Friendly, Casual and Technical tone rewrites. Apple Foundation Models
          needs no download on eligible Macs.
        </p>
      </CardHeader>
      <CardContent className="divide-y divide-border px-4 py-0">
        <div className="flex items-start gap-3 py-3.5">
          <span className="settings-icon mt-0.5" data-tone={appleInUse ? "accent" : undefined} aria-hidden>
            <Sparkles className="h-4 w-4" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-medium text-foreground">Apple Foundation Models</p>
              {apple?.model_available ? (
                <Badge variant="success">Eligible on this Mac</Badge>
              ) : (
                <Badge variant="secondary">Unavailable</Badge>
              )}
              {appleInUse && <Badge variant="default">In use</Badge>}
              {appleInUse && appleState === "ready" && (
                <Badge variant="success">Loaded and ready</Badge>
              )}
              {appleInUse && appleState === "warming" && (
                <Badge variant="outline">Warming up</Badge>
              )}
              {appleInUse && appleState === "fallback" && (
                <Badge variant="secondary">Qwen fallback active</Badge>
              )}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {apple?.model_available
                ? appleInUse
                  ? appleState === "ready"
                    ? "Loaded and ready on this Mac. Apple Foundation Models will handle your next tone rewrite locally."
                    : appleState === "fallback"
                      ? "Apple was too slow to stay on the fast path. Qwen handles tone rewrites while Apple retries automatically."
                      : "Warming on this Mac. Qwen handles tone rewrites while Apple gets ready."
                  : "Uses Apple Intelligence through the official Foundation Models framework. No API key and no model download."
                : "Update to macOS 26 on an Apple Intelligence capable Mac, then enable Apple Intelligence in Settings."}
            </p>
          </div>
          {apple?.model_available && (
            <Button
              size="sm"
              variant={appleInUse ? "outline" : "default"}
              disabled={appleInUse || chooseMutation.isPending}
              onClick={() => chooseMutation.mutate({ provider: "apple" })}
            >
              {appleInUse ? "In use" : "Use Apple model"}
            </Button>
          )}
        </div>

        {correctionModels.map((model) => {
          const inUse = status?.provider !== "apple" && status?.installed === true && status.model_id === model.id;
          const summary = summarizeModelDownloads(downloads, model.id, model.size_bytes);
          const downloading = summary.active || (downloadMutation.isPending && downloadMutation.variables === model.id);
          return (
            <div key={model.id} className="flex items-start gap-3 py-3.5">
              <span className="settings-icon mt-0.5" data-tone={inUse ? "accent" : undefined} aria-hidden>
                {inUse ? <CheckCircle className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-medium text-foreground">{model.name}</p>
                  {model.is_default && <Badge variant="secondary">Recommended</Badge>}
                  {inUse && <Badge variant="default">In use</Badge>}
                  {inUse && (
                    <Badge variant={status.ready ? "success" : "outline"}>
                      {status.ready ? "Loaded and ready" : "Warming up"}
                    </Badge>
                  )}
                  {!model.is_installed && <Badge variant="outline">Not downloaded</Badge>}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {model.description} Runs locally through MLX or llama.cpp.
                </p>
                {downloading && (
                  <div className="mt-2 max-w-md">
                    <Progress value={summary.progress} className="h-1.5" />
                    <p className="mt-1 text-[10px] text-muted-foreground">
                      Downloading {Math.round(summary.progress)}%
                    </p>
                  </div>
                )}
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {model.is_installed ? (
                  <>
                    <Button
                      size="sm"
                      variant={inUse ? "outline" : "default"}
                      disabled={inUse || chooseMutation.isPending}
                      onClick={() => chooseMutation.mutate({ provider: "mlx", modelId: model.id })}
                    >
                      {inUse ? "In use" : "Use"}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={inUse || deleteMutation.isPending}
                      onClick={() => deleteMutation.mutate(model.id)}
                      aria-label={`Delete ${model.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </>
                ) : (
                  <Button
                    size="sm"
                    disabled={downloading}
                    onClick={() => downloadMutation.mutate(model.id)}
                  >
                    {downloading ? <Spinner size={12} /> : <Download className="h-3.5 w-3.5" />}
                    {downloading ? "Downloading" : summary.error ? "Retry" : "Download"}
                  </Button>
                )}
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
