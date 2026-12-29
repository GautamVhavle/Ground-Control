/** Settings card for update checks, verified downloads, release notes, and restart. */

import { CheckCircle2, Download, RefreshCw, Rocket } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { runUpdateCheck } from "@/hooks/useBackgroundUpdates";
import { useUpdater } from "@/hooks/useUpdateCheck";
import { useUpdatesStore } from "@/stores/updates";

interface UpdateCardProps {
  installedVersion: string | null;
  versionLoading: boolean;
  autoCheck: boolean;
  onAutoCheckChange: (enabled: boolean) => void;
}

function formatBytes(value: number): string {
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function formatCheckedAt(timestamp: number | null): string {
  if (timestamp === null) return "Not checked yet";
  return `Last checked ${new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(timestamp)}`;
}

/** Production update controls used inside Settings. */
export function UpdateCard({
  installedVersion,
  versionLoading,
  autoCheck,
  onAutoCheckChange,
}: UpdateCardProps): React.JSX.Element {
  const service = useUpdater();
  const { status, info, progress, errorMessage, failedAction, upToDate, lastCheckedAt, download, install, reset } =
    useUpdatesStore();

  const busy = status === "checking" || status === "downloading" || status === "installing";
  const progressPercent =
    progress?.total && progress.total > 0
      ? Math.min(100, Math.round((progress.downloaded / progress.total) * 100))
      : null;

  const statusLabel = (() => {
    if (status === "checking") return "Checking GitHub Releases";
    if (status === "downloading") return progressPercent === null ? "Downloading verified update" : `Downloading ${progressPercent}%`;
    if (status === "ready") return `Version ${info?.version ?? ""} is downloaded and verified`;
    if (status === "installing") return "Installing and restarting Ground Control";
    if (status === "error") return errorMessage ?? "The update could not be completed.";
    if (upToDate) return "Ground Control is up to date";
    return "Automatic checks run shortly after launch and every six hours";
  })();

  const primaryAction = async () => {
    if (status === "ready") {
      await install(service);
      return;
    }
    if (status === "error" && failedAction === "download") {
      await download(service);
      return;
    }
    if (status === "error" && failedAction === "install") {
      await install(service);
      return;
    }
    if (status === "error") reset();
    await runUpdateCheck(service);
  };

  return (
    <section aria-labelledby="settings-updates-heading" className="space-y-2">
      <div className="flex items-end justify-between gap-4 px-1">
        <div>
          <h2 id="settings-updates-heading" className="text-[13px] font-semibold text-foreground">
            Software update
          </h2>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            Signed macOS releases from GitHub, verified before installation.
          </p>
        </div>
        <span className="text-[10px] text-muted-foreground/75">{formatCheckedAt(lastCheckedAt)}</span>
      </div>

      <Card>
        <CardContent className="divide-y divide-border px-4 py-0">
          <div className="flex items-center justify-between gap-4 py-3">
            <div>
              <p className="text-sm font-medium text-foreground">Installed version</p>
              <p className="text-xs text-muted-foreground">Current application on this Mac</p>
            </div>
            <span className="font-mono text-sm text-foreground" aria-live="polite">
              {versionLoading ? "Loading..." : installedVersion ? `v${installedVersion}` : "Unavailable"}
            </span>
          </div>

          <div className="flex items-center justify-between gap-4 py-3">
            <div>
              <p className="text-sm font-medium text-foreground">Check automatically</p>
              <p className="text-xs text-muted-foreground">Download verified updates in the background and wait for Restart</p>
            </div>
            <Switch
              checked={autoCheck}
              onCheckedChange={onAutoCheckChange}
              aria-label="Check for updates automatically"
            />
          </div>

          <div className="py-3.5">
            <div className="flex items-center justify-between gap-4">
              <div className="flex min-w-0 items-start gap-2.5">
                <span className="mt-0.5 text-muted-foreground" aria-hidden>
                  {status === "ready" || upToDate ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  ) : status === "downloading" ? (
                    <Download className="h-4 w-4 text-[#64b5ff]" />
                  ) : busy ? (
                    <Spinner size={15} />
                  ) : (
                    <RefreshCw className="h-4 w-4" />
                  )}
                </span>
                <div className="min-w-0">
                  <p className="text-sm font-medium text-foreground">{statusLabel}</p>
                  {info && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      Version {info.current_version} to {info.version}
                    </p>
                  )}
                  {status === "downloading" && (
                    <div className="mt-2 h-1.5 w-64 max-w-full overflow-hidden rounded-full bg-white/[0.07]">
                      <div
                        className="h-full rounded-full bg-[#0a84ff] transition-[width] duration-200"
                        style={{ width: progressPercent === null ? "35%" : `${progressPercent}%` }}
                      />
                    </div>
                  )}
                  {status === "downloading" && progress?.total && (
                    <p className="mt-1 text-[10px] text-muted-foreground/75">
                      {formatBytes(progress.downloaded)} of {formatBytes(progress.total)}
                    </p>
                  )}
                </div>
              </div>

              {status === "ready" ? (
                <Button size="sm" className="min-h-9 shrink-0 gap-1.5" onClick={() => void primaryAction()}>
                  <Rocket className="h-3.5 w-3.5" aria-hidden />
                  Restart to update
                </Button>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  className="min-h-9 shrink-0"
                  disabled={busy}
                  onClick={() => void primaryAction()}
                >
                  {status === "error" ? "Try again" : status === "checking" ? "Checking..." : "Check for updates"}
                </Button>
              )}
            </div>

            {info?.notes && status !== "idle" && (
              <div className="mt-3 rounded-[10px] border border-white/[0.065] bg-black/[0.13] px-3 py-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-[0.11em] text-muted-foreground">
                  What is new in {info.version}
                </p>
                <p className="mt-1.5 whitespace-pre-line text-[11.5px] leading-5 text-zinc-300">
                  {info.notes}
                </p>
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
