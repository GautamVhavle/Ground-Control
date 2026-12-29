/** Background update checks and automatic download of verified releases. */

import { useEffect } from "react";

import type { UpdaterService } from "@/services/updater";
import { useUpdatesStore } from "@/stores/updates";

/** Delay after launch so startup is never competing with a network check. */
export const UPDATE_STARTUP_DELAY_MS = 4_000;
/** Recheck interval while the app remains open. */
export const UPDATE_CHECK_INTERVAL_MS = 6 * 60 * 60 * 1_000;

/** Check, then start the verified background download when an update exists. */
export async function runUpdateCheck(
  service: UpdaterService,
  options: { silent?: boolean } = {},
): Promise<void> {
  const store = useUpdatesStore.getState();
  await store.check({ service }, { silent: options.silent });
  if (useUpdatesStore.getState().status === "available") {
    await useUpdatesStore.getState().download(service);
  }
}

/** Schedule quiet checks after launch and every six hours. */
export function useBackgroundUpdates(enabled: boolean, service: UpdaterService): void {
  useEffect(() => {
    if (!enabled || !service.isAvailable()) return;
    let disposed = false;

    const run = () => {
      if (disposed) return;
      void runUpdateCheck(service, { silent: true });
    };

    const startup = window.setTimeout(run, UPDATE_STARTUP_DELAY_MS);
    const interval = window.setInterval(run, UPDATE_CHECK_INTERVAL_MS);
    return () => {
      disposed = true;
      window.clearTimeout(startup);
      window.clearInterval(interval);
    };
  }, [enabled, service]);
}
