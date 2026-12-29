/**
 * ProductivityStats - shows aggregate transcription metrics and lets user set hourly rate.
 * Hourly rate is persisted in backend settings (general.hourly_rate).
 */

import { useState, useMemo, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { m } from "framer-motion";
import { Clock, DollarSign, Mic, Keyboard, TrendingUp } from "lucide-react";
import {
  useProductivityStore,
  calculateProductivityMetrics,
} from "@/stores/productivity";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { patchSettings, fetchSettings } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import type { HistoryStats } from "@/types/api";

/** Props for {@link ProductivityStats}. */
interface ProductivityStatsProps {
  /** Aggregate transcript stats from the backend; `undefined` until first loaded. */
  stats: HistoryStats | undefined;
  /** True while the first stats request is in flight. */
  isLoading: boolean;
  /** True when the stats request failed. */
  isError: boolean;
  /** Re-run the stats request after a failure. */
  onRetry: () => void;
}

/** Aggregate transcription metrics, time/value savings, and the hourly-rate editor. */
export function ProductivityStats({
  stats,
  isLoading,
  isError,
  onRetry,
}: ProductivityStatsProps) {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();
  const hourlyRate = useProductivityStore((s) => s.hourlyRate);
  const setHourlyRate = useProductivityStore((s) => s.setHourlyRate);

  const [rateInput, setRateInput] = useState(hourlyRate.toString());

  // Fetch settings to get persisted hourly rate on mount
  // Always try to fetch and use cached data while offline
  const { data: settings } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
    enabled: !!backendUrl,
    gcTime: 1000 * 60 * 60, // Cache for 1 hour
  });

  // Sync persisted hourly rate from settings on load
  useEffect(() => {
    if (settings?.general.hourly_rate) {
      setHourlyRate(settings.general.hourly_rate);
      setRateInput(settings.general.hourly_rate.toString());
    }
  }, [settings?.general.hourly_rate, setHourlyRate]);

  // Mutation to save hourly rate to backend settings
  const saveRateMutation = useMutation({
    mutationFn: (rate: number) =>
      patchSettings({ general: { hourly_rate: rate } }, backendUrl),
    onSuccess: (_, rate) => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      notify.success("Hourly Rate Updated", `Your rate is now $${rate}/hour`);
    },
    onError: () => {
      notify.error("Failed to Save Rate", "Could not update your hourly rate. Please try again.");
    },
  });

  const totalWords = stats?.total_word_count ?? 0;

  const metrics = useMemo(() => {
    return calculateProductivityMetrics(totalWords, hourlyRate);
  }, [totalWords, hourlyRate]);

  const handleRateSave = () => {
    const rate = parseFloat(rateInput);
    if (!isNaN(rate) && rate >= 1 && rate <= 10000) {
      setHourlyRate(rate);
      // Save to backend settings
      saveRateMutation.mutate(rate);
    } else {
      setRateInput(hourlyRate.toString());
    }
  };

  const totalTranscriptions = stats?.total_count ?? 0;
  const showSkeleton = isLoading && !stats;

  return (
    <m.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
    >
      <Card className="relative overflow-hidden border-accent/20 bg-gradient-to-br from-accent/5 via-surface to-surface backdrop-blur-sm">
        <CardHeader className="pb-4">
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <TrendingUp className="h-5 w-5 text-accent" />
                Your Productivity Impact
              </CardTitle>
              <p className="mt-1 text-xs text-muted-foreground">
                See the time and value you've created through transcription
              </p>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-6">
          {isError && (
            <div
              role="alert"
              className="flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3"
            >
              <p className="text-sm text-destructive">Could not load your productivity data.</p>
              <button
                type="button"
                onClick={onRetry}
                className="rounded-lg bg-destructive/20 px-3 py-2 text-xs font-medium text-destructive transition-colors hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                Retry
              </button>
            </div>
          )}

          {/* Quick stats grid */}
          <div
            className="grid grid-cols-2 gap-3 sm:grid-cols-4"
            aria-busy={showSkeleton}
          >
            {/* Total transcriptions */}
            <StatBox
              icon={<Mic className="h-4 w-4" />}
              value={totalTranscriptions.toLocaleString()}
              label="Transcriptions"
              color="text-blue-400"
              loading={showSkeleton}
            />

            {/* Total words */}
            <StatBox
              icon={<Keyboard className="h-4 w-4" />}
              value={totalWords.toLocaleString()}
              label="Words spoken"
              color="text-purple-400"
              loading={showSkeleton}
            />

            {/* Time saved */}
            <StatBox
              icon={<Clock className="h-4 w-4" />}
              value={`${metrics.timeSavedHours}h`}
              label="Time saved"
              color="text-green-400"
              loading={showSkeleton}
            />

            {/* Money saved */}
            <StatBox
              icon={<DollarSign className="h-4 w-4" />}
              value={`$${metrics.valueSaved.toLocaleString()}`}
              label="Value created"
              color="text-emerald-400"
              highlight
              loading={showSkeleton}
            />
          </div>

          {/* Time comparison visualization */}
          {showSkeleton ? (
            <div className="h-40 rounded-lg border border-white/[0.05] bg-muted/40 motion-safe:animate-pulse" />
          ) : totalWords > 0 ? (
            <div className="space-y-4 rounded-lg bg-white/[0.02] border border-white/[0.05] p-4">
              <p className="text-xs font-mono text-muted-foreground/60 uppercase tracking-wider">
                If you had typed all {totalWords.toLocaleString()} words instead
              </p>

              {/* Typing time bar */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="flex items-center gap-2 text-muted-foreground">
                    <Keyboard className="h-3 w-3" />
                    Typing would take
                  </span>
                  <span className="font-mono font-semibold text-foreground">
                    {metrics.typingTimeHours}h
                  </span>
                </div>
                <div className="h-3 rounded-full bg-white/[0.04] overflow-hidden">
                  <m.div
                    className="h-full bg-white/[0.12]"
                    initial={{ width: 0 }}
                    animate={{ width: "100%" }}
                    transition={{ duration: 0.6, ease: "easeOut" }}
                  />
                </div>
              </div>

              {/* Speaking time bar */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="flex items-center gap-2 text-accent/80">
                    <Mic className="h-3 w-3" />
                    With Ground Control
                  </span>
                  <span className="font-mono font-semibold text-accent">
                    {metrics.speakingTimeHours}h
                  </span>
                </div>
                <div className="h-3 rounded-full bg-white/[0.04] overflow-hidden">
                  <m.div
                    className="h-full bg-gradient-to-r from-accent to-emerald-400"
                    initial={{ width: 0 }}
                    animate={{ width: `${(metrics.speakingTimeMinutes / metrics.typingTimeMinutes) * 100}%` }}
                    transition={{ duration: 0.6, ease: "easeOut" }}
                  />
                </div>
              </div>

              {/* Savings highlight */}
              <div className="flex items-start gap-2 pt-2 border-t border-white/[0.05]">
                <span className="w-2 h-2 rounded-full bg-emerald-400 mt-1 shrink-0" />
                <div className="text-xs text-muted-foreground/80">
                  You've saved{" "}
                  <span className="font-semibold text-emerald-400">
                    {metrics.timeSavedHours} hours
                  </span>
                  {" "}by using speech-to-text - that's worth{" "}
                  <span className="font-semibold text-emerald-400">
                    ${metrics.valueSaved.toLocaleString()}
                  </span>
                  {" "}at your current rate.
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-lg bg-white/[0.02] border border-dashed border-white/[0.05] p-6 text-center">
              <p className="text-sm text-muted-foreground/60">
                Start recording to see your time and productivity savings
              </p>
            </div>
          )}

          {/* Hourly rate input */}
          <div className="space-y-2 rounded-lg bg-white/[0.02] border border-white/[0.05] p-4">
            <label className="text-xs font-medium text-muted-foreground flex items-center gap-2">
              <DollarSign className="h-3 w-3" />
              My hourly rate
            </label>
            <div className="flex gap-2">
              <div className="relative flex-1 max-w-xs">
                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground/50 font-mono">
                  $
                </span>
                <input
                  type="number"
                  min="1"
                  max="10000"
                  value={rateInput}
                  onChange={(e) => setRateInput(e.currentTarget.value)}
                  onBlur={handleRateSave}
                  onKeyDown={(e) => e.key === "Enter" && handleRateSave()}
                  className="w-full pl-7 pr-12 py-2 rounded-lg bg-white/[0.04] border border-white/[0.08] text-foreground text-sm font-mono focus:outline-none focus:ring-2 focus:ring-accent/40 focus:border-accent/40 transition-all"
                  placeholder="50"
                  aria-label="Hourly rate"
                />
                <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground/50 font-mono">
                  /hr
                </span>
              </div>
              <button
                onClick={handleRateSave}
                className="px-3 py-2 text-xs font-medium rounded-lg bg-accent/20 text-accent hover:bg-accent/30 transition-colors"
              >
                Set
              </button>
            </div>
            <p className="text-[10px] text-muted-foreground/40">
              Update this to see accurate value calculations based on your time's worth
            </p>
          </div>
        </CardContent>
      </Card>
    </m.div>
  );
}

interface StatBoxProps {
  icon: React.ReactNode;
  value: string;
  label: string;
  color: string;
  highlight?: boolean;
  loading?: boolean;
}

function StatBox({ icon, value, label, color, highlight, loading }: StatBoxProps) {
  return (
    <div
      className={[
        "rounded-lg border p-3 transition-all",
        highlight
          ? "bg-emerald-500/10 border-emerald-500/30"
          : "bg-white/[0.03] border-white/[0.08]",
      ].join(" ")}
    >
      <div className={`${color} mb-1.5`}>{icon}</div>
      {loading ? (
        <div
          role="status"
          aria-label={`Loading ${label}`}
          className="h-5 w-12 rounded bg-muted/60 motion-safe:animate-pulse"
        />
      ) : (
        <p className={`text-sm font-semibold ${highlight ? "text-emerald-400" : "text-foreground"}`}>
          {value}
        </p>
      )}
      <p className="text-[10px] text-muted-foreground mt-0.5">{label}</p>
    </div>
  );
}

