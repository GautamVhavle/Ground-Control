/**
 * Updates store - state machine for the manual in-app update flow.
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
  | "installing"
  | "error";

/** Which action produced the current error, so "Retry" repeats the right one. */
export type UpdateFailedAction = "check" | "install";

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
  /** Checks for an update after an explicit user request. */
  check: (deps: UpdateDeps) => Promise<void>;
  /** Downloads and installs the available update. */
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
  upToDate: false,
};

function messageOf(reason: unknown): string {
  return reason instanceof UpdaterError ? reason.message : GENERIC_ERROR;
}

/** Zustand store for the update flow. */
export const useUpdatesStore = create<UpdatesState>((set, get) => ({
  ...INITIAL_STATE,

  async check(deps) {
    const { status } = get();
    if (status === "checking" || status === "downloading" || status === "installing") return;
    set({
      status: "checking",
      info: null,
      progress: null,
      errorMessage: null,
      failedAction: null,
      upToDate: false,
    });

    let info: UpdateInfo | null;
    try {
      info = await deps.service.checkForUpdate();
    } catch (reason) {
      set({ status: "error", errorMessage: messageOf(reason), failedAction: "check" });
      return;
    }

    const current = get().status;
    if (current === "downloading" || current === "installing") return;

    if (info === null) {
      set({
        status: "idle",
        info: null,
        progress: null,
        errorMessage: null,
        failedAction: null,
        upToDate: true,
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
    });
  },

  async install(service) {
    const { status, info } = get();
    if (info === null || (status !== "available" && status !== "error")) return;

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
      unsubscribers.push(await service.onInstalling(() => set({ status: "installing" })));
      await service.installUpdate();
      if (get().status === "downloading") set({ status: "installing" });
    } catch (reason) {
      set({
        status: "error",
        errorMessage: messageOf(reason),
        failedAction: "install",
        progress: null,
      });
    } finally {
      for (const unsubscribe of unsubscribers) unsubscribe();
    }
  },

  reset() {
    set({ ...INITIAL_STATE });
  },
}));
