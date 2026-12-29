/**
 * Query hook for aggregate transcript statistics. Shares the `["history", ...]` key prefix, so
 * `transcription_result` events and History page mutations invalidate it.
 */

import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import { fetchHistoryStats } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import type { HistoryStats } from "@/types/api";

/** Query key prefix for history statistics. */
export const HISTORY_STATS_QUERY_KEY = ["history", "stats"] as const;

/** Fetch transcript statistics from the backend. */
export function useHistoryStats(): UseQueryResult<HistoryStats> {
  const backendUrl = useConnectionStore((s) => s.backendUrl);

  return useQuery<HistoryStats>({
    queryKey: [...HISTORY_STATS_QUERY_KEY, backendUrl],
    queryFn: () => fetchHistoryStats(backendUrl),
    enabled: !!backendUrl,
    staleTime: 30000,
    gcTime: 1000 * 60 * 60,
  });
}
