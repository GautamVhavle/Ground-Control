/**
 * Test double for the updater service, with helpers to emit Tauri-style events.
 */

import { vi, type Mock } from "vitest";

import type { UpdateInfo, UpdateProgress, UpdaterService } from "@/services/updater";

/** A representative available update. */
export const UPDATE_INFO: UpdateInfo = {
  version: "1.4.0",
  current_version: "1.3.0",
  notes: "Faster startup\nFixed a crash",
  pub_date: "2026-05-01T00:00:00Z",
  release_url: "https://example.invalid/releases/1.4.0",
};

/** Updater service whose methods are mocks. */
export interface FakeUpdater {
  service: UpdaterService;
  isAvailable: Mock<() => boolean>;
  checkForUpdate: Mock<() => Promise<UpdateInfo | null>>;
  downloadUpdate: Mock<() => Promise<void>>;
  installUpdate: Mock<() => Promise<void>>;
  openReleasePage: Mock<(version: string | null) => Promise<void>>;
  /** Delivers a progress event to every subscriber. */
  emitProgress: (progress: UpdateProgress) => void;
  /** Delivers the "installing" event to every subscriber. */
  emitInstalling: () => void;
  /** Delivers the "restarting" event to every subscriber. */
  emitRestarting: () => void;
  /** Number of listeners that have been unsubscribed. */
  readonly unsubscribed: () => number;
}

/**
 * Creates a fake updater.
 *
 * @param available - Value returned by `isAvailable()`.
 */
export function createFakeUpdater(available = true): FakeUpdater {
  const progressHandlers = new Set<(progress: UpdateProgress) => void>();
  const installingHandlers = new Set<() => void>();
  const restartingHandlers = new Set<() => void>();
  let unsubscribedCount = 0;

  const isAvailable = vi.fn<() => boolean>(() => available);
  const checkForUpdate = vi.fn<() => Promise<UpdateInfo | null>>().mockResolvedValue(null);
  const downloadUpdate = vi.fn<() => Promise<void>>().mockResolvedValue(undefined);
  const installUpdate = vi.fn<() => Promise<void>>().mockResolvedValue(undefined);
  const openReleasePage = vi
    .fn<(version: string | null) => Promise<void>>()
    .mockResolvedValue(undefined);

  const service: UpdaterService = {
    isAvailable,
    checkForUpdate,
    downloadUpdate,
    installUpdate,
    openReleasePage,
    onProgress: (handler) => {
      progressHandlers.add(handler);
      return Promise.resolve(() => {
        progressHandlers.delete(handler);
        unsubscribedCount += 1;
      });
    },
    onInstalling: (handler) => {
      installingHandlers.add(handler);
      return Promise.resolve(() => {
        installingHandlers.delete(handler);
        unsubscribedCount += 1;
      });
    },
    onRestarting: (handler) => {
      restartingHandlers.add(handler);
      return Promise.resolve(() => {
        restartingHandlers.delete(handler);
        unsubscribedCount += 1;
      });
    },
  };

  return {
    service,
    isAvailable,
    checkForUpdate,
    downloadUpdate,
    installUpdate,
    openReleasePage,
    emitProgress: (progress) => {
      for (const handler of progressHandlers) handler(progress);
    },
    emitInstalling: () => {
      for (const handler of installingHandlers) handler();
    },
    emitRestarting: () => {
      for (const handler of restartingHandlers) handler();
    },
    unsubscribed: () => unsubscribedCount,
  };
}
