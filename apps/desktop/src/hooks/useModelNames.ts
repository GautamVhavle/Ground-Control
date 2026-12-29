/**
 * Model registry lookup (id -> display name) and latency formatting shared by History and Dashboard.
 */

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";

import { fetchModels } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import type { ModelInfoResponse } from "@/types/api";

/** `speech_model` value legacy rows store when no model was reported; shown without a chip. */
export const UNKNOWN_MODEL_ID = "unknown";

/** Milliseconds per second; latencies at or above this are shown in seconds. */
const MS_PER_SECOND = 1000;

/**
 * Map model ids to display names. Shares the `["models", backendUrl]` cache with the model pages;
 * while loading (or on error) the map is empty so callers fall back to the raw id.
 *
 * @returns A read-only id -> name map.
 */
export function useModelNames(): ReadonlyMap<string, string> {
  const backendUrl = useConnectionStore((s) => s.backendUrl);

  const { data } = useQuery<ModelInfoResponse[]>({
    queryKey: ["models", backendUrl],
    queryFn: () => fetchModels(backendUrl),
    enabled: !!backendUrl,
    staleTime: 30_000,
  });

  return useMemo(() => new Map((data ?? []).map((model) => [model.id, model.name])), [data]);
}

/**
 * Format a latency for display: `118 ms` below one second, otherwise `1.2 s`.
 *
 * @param ms - Latency in milliseconds.
 * @returns The formatted latency.
 */
export function formatLatencyMs(ms: number): string {
  const rounded = Math.round(ms);
  if (rounded < MS_PER_SECOND) return `${rounded} ms`;
  return `${(rounded / MS_PER_SECOND).toFixed(1)} s`;
}
