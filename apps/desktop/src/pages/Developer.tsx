/**
 * Developer page - system information, debug toggle, and log level controls.
 */

import { useEffect, useMemo, useRef, useState } from "react";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Terminal, Info, ScrollText, RefreshCw, Copy, Search } from "lucide-react";

import { fetchHealth, fetchLogs, fetchSettings, patchSettings } from "@/services/http";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { useConnectionStore } from "@/stores/connection";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { notify } from "@/stores/notifications";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";

const LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] as const;

/** Developer page - diagnostics and debug controls. */
export function Developer() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const status = useConnectionStore((s) => s.status);
  const queryClient = useQueryClient();
  const [logFilter, setLogFilter] = useState("");
  const [logLevel, setLogLevel] = useState("ALL");

  const { isUp, state: backendState } = useBackendHealth();

  // Version/uptime details: fetched on mount and on manual refresh only.
  // Up/down state comes from the connection store, not polling.
  const {
    data: health,
    isLoading: healthLoading,
    isFetching: healthFetching,
    refetch: refetchHealth,
  } = useQuery({
    queryKey: ["health", backendUrl],
    queryFn: () => fetchHealth(backendUrl),
    staleTime: 0,
    enabled: status === "connected",
  });

  const { data: settings, isLoading: settingsLoading } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
    enabled: status === "connected",
  });

  const mutation = useMutation({
    mutationFn: (patch: Parameters<typeof patchSettings>[0]) => patchSettings(patch, backendUrl),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings", backendUrl], updated);
    },
    onError: (err: Error) => notify.error("Failed to save setting", err.message),
  });

  const {
    data: logData,
    isLoading: logsLoading,
    refetch: refetchLogs,
  } = useQuery({
    queryKey: ["logs", backendUrl],
    queryFn: () => fetchLogs(3000, backendUrl, 24),
    refetchInterval: 10_000,
    enabled: status === "connected",
  });

  /** Ref used to auto-scroll the log panel to the bottom on new entries. */
  const logEndRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logData?.lines.length]);

  const visibleLogs = useMemo(() => {
    const needle = logFilter.trim().toLowerCase();
    return (logData?.lines ?? []).filter((line) => {
      const levelMatches =
        logLevel === "ALL" ||
        (logLevel === "ERROR" && (line.includes("| ERROR") || line.includes("| CRITICAL"))) ||
        line.includes(`| ${logLevel}`);
      return levelMatches && (!needle || line.toLowerCase().includes(needle));
    });
  }, [logData?.lines, logFilter, logLevel]);

  const copyVisibleLogs = () => {
    if (visibleLogs.length === 0) return;
    void navigator.clipboard
      .writeText(visibleLogs.join("\n"))
      .then(() => notify.success("Copied logs", `${visibleLogs.length} recent entries copied`))
      .catch(() => notify.error("Could not copy logs"));
  };

  const isLoading = healthLoading || settingsLoading;

  return (
    <PageShell spacing="relaxed">
      <PageHeader title="Developer" description="Diagnostics, system info, and debug tools" />

      {isLoading ? (
        <div className="flex items-center gap-3 py-8">
          <Spinner size={20} />
          <p className="text-sm text-muted-foreground">Loading…</p>
        </div>
      ) : (
        <div className="grid gap-4">
          {/* System info */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Info className="h-4 w-4 text-accent" />
                  System Information
                </CardTitle>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label="Refresh system information"
                  onClick={() => void refetchHealth()}
                  disabled={healthFetching || status !== "connected"}
                  className="h-7 w-7 p-0"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${healthFetching ? "animate-spin" : ""}`} />
                </Button>
              </div>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Backend URL</span>
                <span className="font-mono text-xs text-foreground">{backendUrl}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Connection</span>
                <Badge
                  variant={
                    status === "connected"
                      ? "success"
                      : status === "connecting"
                        ? "warning"
                        : "destructive"
                  }
                >
                  {status}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Backend</span>
                <Badge variant={isUp ? "success" : "destructive"}>
                  {isUp ? "up" : backendState === "unknown" ? "down" : backendState}
                </Badge>
              </div>
              {health && (
                <>
                  <Separator />
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Backend version</span>
                    <span className="text-foreground">{health.version}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Uptime</span>
                    <span className="text-foreground">{Math.round(health.uptime_seconds)}s</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Health</span>
                    <Badge
                      variant={
                        health.status === "ok"
                          ? "success"
                          : health.status === "degraded"
                            ? "warning"
                            : "destructive"
                      }
                    >
                      {health.status}
                    </Badge>
                  </div>
                  <div className="flex items-start justify-between gap-4">
                    <span className="text-muted-foreground">Loaded modules</span>
                    <div className="flex flex-wrap justify-end gap-1">
                      {health.modules.map((m) => (
                        <Badge key={m} variant="secondary" className="text-xs">
                          {m}
                        </Badge>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </CardContent>
          </Card>

          {/* Debug controls */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <Terminal className="h-4 w-4 text-accent" />
                Debug Controls
              </CardTitle>
              <CardDescription>Adjust logging verbosity</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <div>
                  <Label className="text-sm font-medium text-foreground">Debug mode</Label>
                  <p className="text-xs text-muted-foreground">
                    Enable DEBUG log level (verbose output)
                  </p>
                </div>
                <Switch
                  checked={settings?.advanced.log_level === "DEBUG"}
                  onCheckedChange={(checked) =>
                    mutation.mutate({
                      advanced: { log_level: checked ? "DEBUG" : "INFO" },
                    })
                  }
                  disabled={mutation.isPending}
                  aria-label="Debug mode"
                />
              </div>
              <Separator />
              <div className="flex items-center justify-between">
                <div>
                  <Label className="text-sm font-medium text-foreground">Log level</Label>
                  <p className="text-xs text-muted-foreground">Minimum log level persisted</p>
                </div>
                <Select
                  value={settings?.advanced.log_level ?? "INFO"}
                  onValueChange={(v) => mutation.mutate({ advanced: { log_level: v } })}
                  disabled={mutation.isPending}
                >
                  <SelectTrigger className="w-28" aria-label="Log level">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {LOG_LEVELS.map((level) => (
                      <SelectItem key={level} value={level}>
                        {level}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </CardContent>
          </Card>

          {/* Live log viewer */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2 text-base">
                  <ScrollText className="h-4 w-4 text-accent" />
                  Backend Logs
                </CardTitle>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label="Refresh logs"
                  onClick={() => void refetchLogs()}
                  disabled={logsLoading}
                  className="h-7 w-7 p-0"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${logsLoading ? "animate-spin" : ""}`} />
                </Button>
              </div>
              <CardDescription>
                {logData
                  ? `Past 24 hours: ${visibleLogs.length} shown of ${logData.total_lines} entries across ${logData.files?.length ?? 1} log file(s)`
                  : "Past 24 hours across rotating daily log files. Refreshes every 10 seconds."}
              </CardDescription>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <div className="relative min-w-[180px] flex-1">
                  <Search
                    className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground"
                    aria-hidden
                  />
                  <Input
                    value={logFilter}
                    onChange={(event) => setLogFilter(event.currentTarget.value)}
                    placeholder="Search the last 24 hours"
                    aria-label="Search recent logs"
                    className="h-8 rounded-lg pl-8 text-xs"
                  />
                </div>
                <Select value={logLevel} onValueChange={setLogLevel}>
                  <SelectTrigger className="h-8 w-28 text-xs" aria-label="Filter log level">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {["ALL", ...LOG_LEVELS].map((level) => (
                      <SelectItem key={level} value={level}>
                        {level}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-8 gap-1.5 rounded-lg"
                  disabled={visibleLogs.length === 0}
                  onClick={copyVisibleLogs}
                >
                  <Copy className="h-3.5 w-3.5" aria-hidden />
                  Copy logs
                </Button>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <div
                className="h-96 overflow-y-auto rounded-b-lg bg-black/40 px-3 py-2 font-mono text-[11px] leading-5 text-green-400"
                role="log"
                aria-label="Backend log output"
                aria-live="polite"
              >
                {logsLoading ? (
                  <span className="text-muted-foreground">Loading logs…</span>
                ) : !logData || visibleLogs.length === 0 ? (
                  <span className="text-muted-foreground">No log entries found.</span>
                ) : (
                  visibleLogs.map((line, i) => (
                    <div
                      key={i}
                      className={
                        line.includes("| ERROR") || line.includes("| CRITICAL")
                          ? "text-red-400"
                          : line.includes("| WARNING")
                            ? "text-yellow-400"
                            : line.includes("| DEBUG")
                              ? "text-slate-400"
                              : "text-green-400"
                      }
                    >
                      {line}
                    </div>
                  ))
                )}
                <div ref={logEndRef} />
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </PageShell>
  );
}

