import {
  ArrowUpRight,
  Check,
  Mic,
  Monitor,
  RefreshCw,
  RotateCcw,
  Accessibility,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { useMacPermissions } from "@/hooks/useMacPermissions";

const permissions = [
  { pane: "microphone", label: "Microphone", icon: Mic, description: "Record your voice" },
  {
    pane: "accessibility",
    label: "Accessibility",
    icon: Accessibility,
    description: "Use shortcuts and paste into apps",
  },
  {
    pane: "screen_recording",
    label: "Screen Recording",
    icon: Monitor,
    description: "Optional for screenshot context",
  },
] as const;

export function MacPermissionsCard({ compact = false }: { compact?: boolean }) {
  const {
    isMac,
    status,
    isLoading,
    isChecking,
    failed,
    pending,
    canRequest,
    restartRequired,
    nativeHotkeys,
    pasteAvailable,
    refresh,
    requestPermission,
    openSettings,
    restartApp,
  } = useMacPermissions();
  if (!isMac) return null;

  const rows = permissions;
  const granted = rows.filter(({ pane }) => status !== null && status[pane] === true).length;
  const needsAccess =
    status !== null && (status.microphone !== true || status.accessibility !== true);
  return (
    <section
      className="settings-group"
      aria-label="macOS permissions"
    >
      <div className="flex items-center justify-between gap-3 border-b border-white/[0.065] px-4 py-3">
        <h3 className="text-[13px] font-semibold">
          {compact ? "macOS permissions" : "macOS Permissions"}
        </h3>
        <span className="text-xs tabular-nums text-muted-foreground">
          {status ? `${granted} of ${rows.length} granted` : "Access status"}
        </span>
      </div>
      <div className="divide-y divide-white/[0.065]">
        {rows.map(({ pane, label, description, icon: Icon }) => {
          const value = status?.[pane];
          const unrequested = pane === "microphone" && value === null && canRequest;
          const prompt = canRequest && (unrequested || (pane !== "microphone" && value === false));

          return (
            <div
              key={pane}
              className={compact ? "flex items-center gap-3 px-4 py-2" : "flex items-center gap-3 px-4 py-3"}
            >
              <span className="settings-icon" aria-hidden>
                <Icon className="h-4 w-4" strokeWidth={1.8} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-x-2 text-[13px] font-medium">
                  {label}
                  <span
                    className={
                      value
                        ? "text-[11px] font-normal text-[#30D158]"
                        : "text-[11px] font-normal text-zinc-500"
                    }
                  >
                    {isLoading
                      ? "Checking…"
                      : value
                        ? "Granted"
                        : value === false
                          ? "Not granted"
                          : unrequested
                            ? "Not requested yet"
                            : "Unknown"}
                  </span>
                </p>
                <p className="text-[11px] leading-[1.4] text-zinc-500">
                  {nativeHotkeys && pane === "accessibility"
                    ? "Hold Option to dictate and paste into other apps"
                    : description}
                </p>
              </div>
              {value && <Check className="h-4 w-4 shrink-0 text-[#30D158]" aria-hidden />}
              {canRequest && (
                <Button
                  size="sm"
                  variant={prompt ? "outline" : "ghost"}
                  disabled={isLoading || pending != null}
                  onClick={() => {
                    if (prompt) void requestPermission(pane);
                    else openSettings(pane);
                  }}
                  aria-label={
                    prompt
                      ? `Request ${label} permission`
                      : `Open ${label} settings in System Settings`
                  }
                  className="h-7 rounded-md px-2.5 text-[11px]"
                >
                  {pending === pane ? "Waiting…" : prompt ? "Grant…" : "Settings"}
                  {!prompt && <ArrowUpRight className="ml-1 h-3.5 w-3.5" aria-hidden />}
                </Button>
              )}
            </div>
          );
        })}
      </div>
      <div className="flex items-center justify-between gap-3 border-t border-white/[0.065] px-4 py-2.5">
        <p className="text-[11px] leading-5 text-zinc-500" role="status">
          {failed
            ? "Could not verify access. Recheck to try again."
            : !status
              ? "Checking permissions…"
              : restartRequired
                ? "Restart Ground Control to apply the new permissions."
                : status.accessibility === false && pasteAvailable === false
                  ? "Already enabled? Click Grant to refresh this build’s permission, then Restart."
                : needsAccess
                  ? "Allow microphone and accessibility access for dictation."
                  : granted === rows.length
                    ? "All permissions granted."
                    : "Dictation access granted. Screen Recording is optional."}
        </p>
        <div className="flex shrink-0 items-center gap-1">
          {(restartRequired || (status?.accessibility === false && pasteAvailable === false)) && (
            <Button size="sm" className="h-7 rounded-md" onClick={restartApp} aria-label="Restart Ground Control">
              <RotateCcw className="mr-1.5 h-3.5 w-3.5" aria-hidden />
              Restart
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void refresh()}
            disabled={isChecking}
            aria-label="Recheck macOS permissions"
            className="h-7 rounded-md text-[11px]"
          >
            <RefreshCw
              className={`mr-1.5 h-3.5 w-3.5 ${isChecking ? "motion-safe:animate-spin" : ""}`}
              aria-hidden
            />
            Recheck
          </Button>
        </div>
      </div>
    </section>
  );
}
