/**
 * Application version from a single source: the Tauri shell, falling back to
 * the backend `/api/health` version when not running inside Tauri (web, tests).
 */

import { useQuery } from "@tanstack/react-query";
import { getVersion } from "@tauri-apps/api/app";
import { isTauri } from "@tauri-apps/api/core";

import { fetchHealth } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";

/** Result of {@link useAppVersion}. */
export interface AppVersion {
  /** Semantic version string without a leading "v", or `null` while unresolved. */
  version: string | null;
  /** True until the version has resolved or failed (includes waiting for a backend connection). */
  isLoading: boolean;
}

/**
 * Resolve the application version.
 *
 * @returns The version (or `null` while loading / unavailable) and a loading flag.
 */
export function useAppVersion(): AppVersion {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const status = useConnectionStore((s) => s.status);
  const inTauri = isTauri();

  const { data, isPending } = useQuery<string>({
    queryKey: ["app-version", inTauri ? "tauri" : backendUrl],
    queryFn: async () => (inTauri ? getVersion() : (await fetchHealth(backendUrl)).version),
    enabled: inTauri || status === "connected",
    staleTime: Infinity,
  });

  return { version: data ?? null, isLoading: isPending };
}
