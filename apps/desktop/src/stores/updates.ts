/**
 * Updates store - state machine for background checks, staged downloads and restart.
 *
 * @module stores/updates
 */

import { create } from "zustand";

import {
  UpdaterError,
  type UpdateInfo,
  type UpdateProgress,
  type UpdaterService,
  type Unsubscribe,
} from "@/services/updater";

/** Phase of the update flow. */
export type UpdateStatus =
  | "idle"
  | "checking"
  | "available"
  | "downloading"
  | "ready"
  | "installing"
  | "error";

/** Which action produced the current error, so "Retry" repeats the right one. */
export type UpdateFailedAction = "check" | "download" | "install";

/** Dependencies of the update check action. */
export interface UpdateDeps {
  /** Tauri updater service. */
  service: UpdaterService;
}

/** Update state and actions. */
export interface UpdatesState {
  status: UpdateStatus;
  /** The available update, kept while it is downloading, installing or failed. */
  info: UpdateInfo | null;
  /** Latest download progress, or `null` before the first event. */
  progress: UpdateProgress | null;
  /** User-safe message for the current error. */
  errorMessage: string | null;
  failedAction: UpdateFailedAction | null;
  /** True after a manual check found nothing new. */
  upToDate: boolean;
  /** Epoch milliseconds of the last completed check, when known. */
  lastCheckedAt: number | null;
  /** Checks for an update after an explicit user request. */
  check: (deps: UpdateDeps, options?: { silent?: boolean }) => Promise<void>;
  /** Downloads and verifies the available update. */
  download: (service: UpdaterService) => Promise<void>;
  /** Installs the verified update and restarts. */
  install: (service: UpdaterService) => Promise<void>;
  /** Restores the initial state. */
  reset: () => void;
}

const GENERIC_ERROR = "Something went wrong with the update. Please try again.";

const INITIAL_STATE = {
  status: "idle" as UpdateStatus,
  info: null,
  progress: null,
  errorMessage: null,
  failedAction: null,
  lastCheckedAt: null,
  upToDate: false,
};

function messageOf(reason: unknown): string {
  return reason instanceof UpdaterError ? reason.message : GENERIC_ERROR;
}

/** Zustand store for the update flow. */
export const useUpdatesStore = create<UpdatesState>((set, get) => ({
  ...INITIAL_STATE,

  async check(deps, options) {
    const { status } = get();
    if (
      status === "checking" ||
      status === "downloading" ||
      status === "ready" ||
      status === "installing"
    ) {
      return;
    }
    const silent = options?.silent === true;
    if (!silent) {
      set({
        status: "checking",
        info: null,
        progress: null,
        errorMessage: null,
        failedAction: null,
        upToDate: false,
      });
    }

    let info: UpdateInfo | null;
    try {
      info = await deps.service.checkForUpdate();
    } catch (reason) {
      if (!silent) {
        set({ status: "error", errorMessage: messageOf(reason), failedAction: "check" });
      }
      return;
    }

    const current = get().status;
    if (current === "downloading" || current === "ready" || current === "installing") return;

    if (info === null) {
      set({
        status: "idle",
        info: null,
        progress: null,
        errorMessage: null,
        failedAction: null,
        upToDate: true,
        lastCheckedAt: Date.now(),
      });
      return;
    }

    set({
      status: "available",
      info,
      progress: null,
      errorMessage: null,
      failedAction: null,
      upToDate: false,
      lastCheckedAt: Date.now(),
    });
  },

  async download(service) {
    const { status, info, failedAction } = get();
    const retryDownload = status === "error" && failedAction === "download";
    if (info === null || (status !== "available" && !retryDownload)) return;

    set({
      status: "downloading",
      progress: null,
      errorMessage: null,
      failedAction: null,
      upToDate: false,
    });

    const unsubscribers: Unsubscribe[] = [];
    try {
      unsubscribers.push(
        await service.onProgress((progress) => {
          if (get().status === "downloading") set({ progress });
        }),
      );
      await service.downloadUpdate();
      if (get().status === "downloading") {
        set({ status: "ready", errorMessage: null, failedAction: null });
      }
    } catch (reason) {
      set({
        status: "error",
        errorMessage: messageOf(reason),
        failedAction: "download",
        progress: null,
      });
    } finally {
      for (const unsubscribe of unsubscribers) unsubscribe();
    }
  },

  async install(service) {
    const { status, info, failedAction } = get();
    const retryInstall = status === "error" && failedAction === "install";
    if (info === null || (status !== "ready" && !retryInstall)) return;

    set({ status: "installing", errorMessage: null, failedAction: null });
    const unsubscribers: Unsubscribe[] = [];
    try {
      unsubscribers.push(await service.onInstalling(() => set({ status: "installing" })));
      unsubscribers.push(await service.onRestarting(() => set({ status: "installing" })));
      await service.installUpdate();
    } catch (reason) {
      set({ status: "error", errorMessage: messageOf(reason), failedAction: "install" });
    } finally {
      for (const unsubscribe of unsubscribers) unsubscribe();
    }
  },

  reset() {
    set({ ...INITIAL_STATE });
  },
}));
