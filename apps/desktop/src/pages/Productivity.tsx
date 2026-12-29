/**
 * Productivity page - detailed productivity insights and metrics.
 */

import { ProductivityStats } from "@/components/ProductivityStats";
import { useHistoryStats } from "@/hooks/useHistoryStats";
import { useConnectionStore } from "@/stores/connection";

export function Productivity() {
  const status = useConnectionStore((s) => s.status);
  const isConnected = status === "connected";

  const { data: stats, isLoading, isError, refetch } = useHistoryStats();

  return (
    <div className="flex flex-col gap-6">
      {!isConnected && (
        <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 px-4 py-3">
          <p className="text-sm text-amber-200/80">
            {status === "connecting" ? "Connecting to backend…" : "Waiting for connection to load your history"}
          </p>
        </div>
      )}

      <ProductivityStats
        stats={stats}
        isLoading={isLoading}
        isError={isError}
        onRetry={() => void refetch()}
      />
    </div>
  );
}