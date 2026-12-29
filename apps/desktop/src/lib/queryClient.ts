/**
 * Application-wide TanStack Query client factory.
 */

import { QueryClient } from "@tanstack/react-query";

/** How long fetched data counts as fresh. Mutations and WS events invalidate explicitly. */
export const QUERY_STALE_TIME_MS = 30_000;

/** How long unused query data stays cached. */
export const QUERY_GC_TIME_MS = 5 * 60_000;

/**
 * Create the query client used by the app.
 *
 * @returns A `QueryClient` with the app's cache defaults.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: 1,
        refetchOnWindowFocus: false,
        staleTime: QUERY_STALE_TIME_MS,
        gcTime: QUERY_GC_TIME_MS,
      },
    },
  });
}
