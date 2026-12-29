/**
 * Productivity page - detailed productivity insights and metrics.
 */

import { ProductivityStats } from "@/components/ProductivityStats";
import { useHistoryStats } from "@/hooks/useHistoryStats";
import { useConnectionStore } from "@/stores/connection";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";

export function Productivity() {
  const status = useConnectionStore((s) => s.status);
  const isConnected = status === "connected";

  const { data: stats, isLoading, isError, refetch } = useHistoryStats();

  return (
    <PageShell spacing="relaxed">
      <PageHeader title="Productivity" description="Your dictation history at a glance." />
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
    </PageShell>
  );
}
