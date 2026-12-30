/** Compact floating update status that never changes the page layout. */

import { Download, RefreshCw, Rocket, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useUpdater } from "@/hooks/useUpdateCheck";
import { useUpdatesStore } from "@/stores/updates";

interface UpdateBannerProps {
  dismissedVersion?: string | null;
  onDismiss: (version: string) => void;
  onOpenSettings: () => void;
}

function percent(downloaded: number, total: number | null): number | null {
  if (!total || total <= 0) return null;
  return Math.min(100, Math.max(0, Math.round((downloaded / total) * 100)));
}

/** Shows available, downloading, ready, and failed automatic updates without shifting content. */
export function UpdateBanner({
  dismissedVersion,
  onDismiss,
  onOpenSettings,
}: UpdateBannerProps): React.JSX.Element | null {
  const service = useUpdater();
  const { status, info, progress, errorMessage, failedAction, download, install, reset } =
    useUpdatesStore();

  if (!info || dismissedVersion === info.version) return null;
  if (!["available", "downloading", "ready", "installing", "error"].includes(status)) {
    return null;
  }
  if (status === "error" && failedAction === "check") return null;

  const progressPercent = progress
    ? percent(progress.downloaded, progress.total)
    : null;

  return (
    <aside
      role="status"
      aria-live="polite"
      aria-label={`Ground Control ${info.version} update`}
      className="fixed right-4 top-11 z-[70] w-[320px] overflow-hidden rounded-[14px] border border-white/[0.11] bg-[#191a20]/95 text-foreground shadow-[0_18px_60px_rgba(0,0,0,0.42)] backdrop-blur-2xl"
    >
      <div className="flex items-start gap-3 px-4 pb-3 pt-3.5">
        <span className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-[9px] bg-[#0a84ff]/18 text-[#64b5ff]">
          {status === "ready" ? (
            <Rocket className="h-3.5 w-3.5" aria-hidden />
          ) : status === "downloading" ? (
            <Download className="h-3.5 w-3.5" aria-hidden />
          ) : (
            <RefreshCw
              className={`h-3.5 w-3.5 ${status === "installing" ? "motion-safe:animate-spin" : ""}`}
              aria-hidden
            />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[13px] font-semibold tracking-[-0.01em]">
            {status === "ready"
              ? `Ground Control ${info.version} is ready`
              : status === "downloading"
                ? `Downloading Ground Control ${info.version}`
                : status === "installing"
                  ? "Installing and restarting"
                  : status === "error"
                    ? "Update needs attention"
                    : `Ground Control ${info.version} is available`}
          </p>
          <p className="mt-0.5 text-[11.5px] leading-4 text-zinc-400">
            {status === "ready"
              ? "Settings, history, and downloaded models stay in place."
              : status === "downloading"
                ? progressPercent === null
                  ? "Verifying download size"
                  : `${progressPercent}% downloaded`
                : status === "installing"
                  ? "Ground Control will reopen automatically."
                  : status === "error"
                    ? errorMessage ?? "The update could not be completed."
                    : "The verified update will download in the background."}
          </p>
        </div>
        {status !== "installing" && status !== "downloading" && (
          <button
            type="button"
            aria-label="Remind me later"
            onClick={() => onDismiss(info.version)}
            className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-zinc-500 transition-colors hover:bg-white/[0.07] hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <X className="h-3.5 w-3.5" aria-hidden />
          </button>
        )}
      </div>

      {(status === "downloading" || status === "installing") && (
        <div className="h-[2px] w-full bg-white/[0.06]" aria-hidden>
          <div
            className={`h-full bg-[#0a84ff] transition-[width] duration-200 ${
              progressPercent === null ? "w-1/3 motion-safe:animate-pulse" : ""
            }`}
            style={progressPercent === null ? undefined : { width: `${progressPercent}%` }}
          />
        </div>
      )}

      <div className="flex items-center justify-end gap-2 border-t border-white/[0.065] px-3 py-2.5">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-7 rounded-lg px-2.5 text-[11px] text-zinc-400"
          onClick={onOpenSettings}
        >
          Details
        </Button>
        {status === "ready" && (
          <Button
            type="button"
            size="sm"
            className="h-7 rounded-lg px-3 text-[11px]"
            onClick={() => void install(service)}
          >
            Restart to update
          </Button>
        )}
        {status === "error" && failedAction === "download" && (
          <Button
            type="button"
            size="sm"
            className="h-7 rounded-lg px-3 text-[11px]"
            onClick={() => void download(service)}
          >
            Retry download
          </Button>
        )}
        {status === "error" && failedAction === "install" && (
          <Button
            type="button"
            size="sm"
            className="h-7 rounded-lg px-3 text-[11px]"
            onClick={() => void install(service)}
          >
            Try restart again
          </Button>
        )}
        {status === "error" && failedAction === "check" && (
          <Button type="button" size="sm" className="h-7 rounded-lg" onClick={reset}>
            Dismiss
          </Button>
        )}
      </div>
    </aside>
  );
}
