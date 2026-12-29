/** Opens the browser-managed release page through the injected updater service. */

import { createContext, useContext, useMemo } from "react";

import { createUpdaterService, UpdaterError, type UpdaterService } from "@/services/updater";
import { notify } from "@/stores/notifications";

/** Provides the updater service; defaults to the Tauri-backed implementation. */
export const UpdaterContext = createContext<UpdaterService>(createUpdaterService());

/** Returns the updater service from context. */
export function useUpdater(): UpdaterService {
  return useContext(UpdaterContext);
}

/** Browser release-page action exposed to Settings. */
export interface UpdateActions {
  /** Opens the releases page in the default browser. */
  openReleasePage: () => Promise<void>;
}

/**
 * Builds the browser action for the user-managed release flow.
 *
 * @returns A stable-per-service release-page action.
 */
export function useUpdateActions(): UpdateActions {
  const service = useUpdater();

  return useMemo(() => {
    return {
      openReleasePage: async () => {
        try {
          await service.openReleasePage(null);
        } catch (reason) {
          notify.error(
            "Could not open the release page",
            reason instanceof UpdaterError ? reason.message : undefined,
          );
        }
      },
    };
  }, [service]);
}
